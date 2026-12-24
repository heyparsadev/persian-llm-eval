"""Evaluation runner."""

from __future__ import annotations

import json
import re
import sys
import threading
import time
from collections import Counter
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

from .backends import AnthropicBackend, APIError, BaseBackend, prompt_hash
from .dataset import DATASET_VERSION, DatasetRecord, load_records
from .results import summarize_scores, utc_now
from .scoring import SCORING_VERSION, score_record

BATCH_POLL_SECONDS = 60
BATCH_CUSTOM_ID = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


class BatchPending(Exception):
    """A submitted Message Batch has not ended yet; resume the run to collect it."""

    def __init__(self, batch_id: str, counts: dict[str, Any]):
        super().__init__(f"batch {batch_id} has not ended yet")
        self.batch_id = batch_id
        self.counts = counts


def run_records(
    records: list[DatasetRecord],
    *,
    backend: BaseBackend,
    model_id: str,
    model_type: str,
    revision: str | None,
    run_config: dict[str, Any],
    include_samples: bool = True,
    concurrency: int = 1,
    checkpoint_path: str | Path | None = None,
    resume: bool = False,
    max_item_errors: int = 0,
    batch: bool = False,
    wait_for_batch: bool = True,
) -> dict[str, Any]:
    """Generate, score, and aggregate predictions for ``records``.

    With ``checkpoint_path`` every finished generation is appended to a JSONL
    checkpoint as soon as it returns, so an interrupted API run can continue
    with ``resume=True`` instead of paying for the same calls again. The
    caller deletes the checkpoint once the final result is written.

    ``max_item_errors`` lets up to that many items whose API call failed
    (for example a provider refusing one prompt) score 0 with the error kept
    in the sample's ``meta``, instead of aborting the run. Authentication and
    credit errors always abort. Failed items are retried on ``resume``.

    ``batch`` sends the pending items as one Anthropic Message Batch (half
    price) and records its id in the checkpoint, so a resumed run collects the
    same batch rather than submitting another. With ``wait_for_batch=False`` a
    batch that has not ended raises ``BatchPending`` instead of polling.
    """

    if concurrency < 1:
        raise ValueError("concurrency must be at least 1")
    if batch and checkpoint_path is None:
        raise ValueError("batch runs need a checkpoint to hold the batch id")
    done: dict[str, dict[str, Any]] = {}
    checkpoint = Path(checkpoint_path) if checkpoint_path else None
    if checkpoint is not None:
        # The header ties a checkpoint to one model and configuration, so a
        # resumed run can never mix predictions from two different setups.
        fingerprint = json.loads(
            json.dumps(
                {"model_id": model_id, "backend": backend.name, "run_config": run_config},
                ensure_ascii=False,
            )
        )
        wanted = {record.id: prompt_hash(record) for record in records}
        done = _open_checkpoint(checkpoint, fingerprint, wanted, resume)

    pending = [record for record in records if record.id not in done]
    if batch and checkpoint is not None:
        _generate_batch(
            pending,
            backend,
            done,
            checkpoint,
            wait=wait_for_batch,
            max_item_errors=max_item_errors,
        )
    else:
        _generate_pending(
            pending,
            backend,
            done,
            checkpoint,
            concurrency,
            total=len(records),
            max_item_errors=max_item_errors,
        )

    samples = [_score_sample(record, done[record.id]) for record in records]
    task_scores, overall_score = summarize_scores(samples)
    result: dict[str, Any] = {
        "model_id": model_id,
        "model_type": model_type,
        "revision": revision,
        "backend": backend.name,
        "task_scores": task_scores,
        "overall_score": overall_score,
        "scoring_version": SCORING_VERSION,
        "dataset_version": DATASET_VERSION,
        "run_config": run_config,
        "timestamp": utc_now(),
    }
    usage = summarize_usage(
        [sample.get("meta") or {} for sample in samples],
        [sample["prediction"] for sample in samples],
    )
    if usage:
        result["usage"] = usage
    if include_samples:
        result["samples"] = samples
    return result


def _score_sample(record: DatasetRecord, saved: dict[str, Any]) -> dict[str, Any]:
    prediction = saved.get("prediction") or ""
    score, details = score_record(record, prediction)
    sample = {
        "id": record.id,
        "track": record.track,
        "prompt_hash": prompt_hash(record),
        "prediction": prediction,
        "score": score,
        "details": details,
    }
    if saved.get("meta"):
        sample["meta"] = saved["meta"]
    return sample


def _open_checkpoint(
    checkpoint: Path, fingerprint: dict[str, Any], wanted: dict[str, str], resume: bool
) -> dict[str, dict[str, Any]]:
    """Saved predictions to resume from, or an empty dict after starting a fresh checkpoint.

    ``wanted`` maps record ids to prompt hashes: an answer to an older wording of a question
    is not resumed.
    """

    if resume and checkpoint.exists():
        header, saved = read_checkpoint(checkpoint)
        if header is not None and header != fingerprint:
            raise ValueError(
                f"{checkpoint} was written by a different model or configuration; "
                "delete it or run without --resume"
            )
        done = {
            key: value
            for key, value in saved.items()
            if key in wanted and value.pop("prompt_hash", None) in {None, wanted[key]}
        }
        if done:
            print(f"resuming: {len(done)} saved predictions", file=sys.stderr)
        return done
    in_flight = pending_batch(checkpoint) if checkpoint.exists() else None
    if in_flight is not None:
        raise ValueError(
            f"{checkpoint} records batch {in_flight.get('id')}, which was never "
            "collected; rerun with --resume, or delete the file to start over"
        )
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    header_line = json.dumps({"checkpoint": fingerprint}, ensure_ascii=False)
    checkpoint.write_text(header_line + "\n", encoding="utf-8")
    return {}


def _generate_pending(
    pending: list[DatasetRecord],
    backend: BaseBackend,
    done: dict[str, dict[str, Any]],
    checkpoint: Path | None,
    concurrency: int,
    *,
    total: int,
    max_item_errors: int = 0,
) -> None:
    lock = threading.Lock()
    finished = len(done)
    item_errors = 0

    def generate(record: DatasetRecord) -> tuple[str, dict[str, Any]]:
        nonlocal item_errors
        try:
            return backend.generate_with_meta(record)
        except APIError as exc:
            if exc.status in {401, 402}:
                raise
            with lock:
                item_errors += 1
                if item_errors > max_item_errors:
                    raise
            print(f"item error {record.id}: {exc}", file=sys.stderr, flush=True)
            return "", {"error": str(exc)[:500]}

    def progress(position: int, record: DatasetRecord) -> None:
        print(f"[{position}/{total}] {record.id} ({record.track})", file=sys.stderr, flush=True)

    def record_result(record: DatasetRecord, prediction: str, meta: dict[str, Any]) -> None:
        nonlocal finished
        entry = {"prediction": prediction, "meta": meta}
        with lock:
            done[record.id] = entry
            finished += 1
            if checkpoint is not None:
                _append_line(checkpoint, _checkpoint_row(record, entry))
            if concurrency > 1:
                progress(finished, record)

    if concurrency == 1:
        for record in pending:
            progress(finished + 1, record)
            prediction, meta = generate(record)
            record_result(record, prediction, meta)
        return

    def work(record: DatasetRecord) -> None:
        prediction, meta = generate(record)
        record_result(record, prediction, meta)

    executor = ThreadPoolExecutor(max_workers=concurrency)
    try:
        futures = [executor.submit(work, record) for record in pending]
        finished_futures, _ = wait(futures, return_when=FIRST_EXCEPTION)
        for future in finished_futures:
            future.result()
    finally:
        # On failure, drop queued work; in-flight calls still land in the checkpoint.
        executor.shutdown(wait=True, cancel_futures=True)


def _generate_batch(
    pending: list[DatasetRecord],
    backend: BaseBackend,
    done: dict[str, dict[str, Any]],
    checkpoint: Path,
    *,
    wait: bool,
    max_item_errors: int = 0,
) -> None:
    """Run ``pending`` as one Message Batch and checkpoint every result."""

    if not pending:
        return
    if not isinstance(backend, AnthropicBackend):
        raise ValueError("batch runs need the anthropic backend")
    state = pending_batch(checkpoint)
    if state is None:
        state, status = _submit_batch(pending, backend, checkpoint)
    else:
        status = backend.get_batch(state["id"])
    _wait_for_batch(backend, state["id"], status, wait=wait)

    outcomes: dict[str, dict[str, Any]] = {}
    for row in backend.batch_results(state["id"]):
        record_id = state["custom_ids"].get(row.get("custom_id"))
        if record_id is not None and isinstance(row.get("result"), dict):
            outcomes[record_id] = row["result"]
    failures: list[str] = []
    reworded = False
    for record in pending:
        outcome = outcomes.get(record.id, {})
        if state.get("prompt_hashes", {}).get(record.id) not in {None, prompt_hash(record)}:
            outcome = {"type": "outdated", "error": "the question was reworded after submission"}
            reworded = True
        if outcome.get("type") == "succeeded":
            message = outcome.get("message")
            prediction, meta = backend.parse_message(
                message if isinstance(message, dict) else {}, batch=True
            )
        else:
            reason = _batch_failure(outcome)
            failures.append(f"{record.id}: {reason}")
            prediction, meta = "", {"error": reason[:500]}
        done[record.id] = {"prediction": prediction, "meta": meta}
        _append_line(checkpoint, _checkpoint_row(record, done[record.id]))
    _append_line(checkpoint, {"batch_collected": state["id"]})
    if reworded or len(failures) > max_item_errors:  # A reworded question never scores 0.
        raise APIError(
            f"{len(failures)} batch item(s) failed (first: {failures[0]}); "
            "rerun with --resume to send them again"
        )
    for failure in failures:
        print(f"item error {failure}", file=sys.stderr)


def _submit_batch(
    pending: list[DatasetRecord], backend: AnthropicBackend, checkpoint: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    custom_ids = batch_custom_ids(pending)
    params = {record.id: backend.build_payload(record) for record in pending}
    requests = [
        {"custom_id": custom_id, "params": params[record_id]}
        for custom_id, record_id in custom_ids.items()
    ]
    created = backend.submit_batch(requests)
    hashes = {record.id: prompt_hash(record) for record in pending}
    state = {"id": str(created["id"]), "custom_ids": custom_ids, "prompt_hashes": hashes}
    # Saved before anything else can fail, so the batch is never paid for twice.
    _append_line(checkpoint, {"batch": state})
    print(f"submitted batch {state['id']} ({len(requests)} requests)", file=sys.stderr)
    return state, created


def _wait_for_batch(
    backend: AnthropicBackend, batch_id: str, status: dict[str, Any], *, wait: bool
) -> None:
    last_counts: dict[str, Any] | None = None
    while status.get("processing_status") != "ended":
        counts = status.get("request_counts") or {}
        if not wait:
            raise BatchPending(batch_id, counts)
        if counts != last_counts:
            summary = ", ".join(f"{value} {key}" for key, value in counts.items())
            print(f"batch {batch_id}: {summary}", file=sys.stderr, flush=True)
            last_counts = counts
        time.sleep(BATCH_POLL_SECONDS)
        status = backend.get_batch(batch_id)


def batch_custom_ids(records: list[DatasetRecord]) -> dict[str, str]:
    """Map batch ``custom_id`` to record id; positional ids if any id breaks the API's rule."""

    if all(BATCH_CUSTOM_ID.match(record.id) for record in records):
        return {record.id: record.id for record in records}
    return {f"item-{position:05d}": record.id for position, record in enumerate(records)}


def _batch_failure(outcome: dict[str, Any]) -> str:
    kind = outcome.get("type") or "result missing"
    error = outcome.get("error")
    if isinstance(error, dict) and isinstance(error.get("error"), dict):
        error = error["error"]
    if error:
        return f"batch {kind}: {json.dumps(error, ensure_ascii=False)}"
    return f"batch {kind}"


def _checkpoint_row(record: DatasetRecord, entry: dict[str, Any]) -> dict[str, Any]:
    return {"id": record.id, "prompt_hash": prompt_hash(record), **entry}


def _append_line(checkpoint: Path, row: dict[str, Any]) -> None:
    with checkpoint.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def pending_batch(path: Path) -> dict[str, Any] | None:
    """The batch recorded in a checkpoint whose results were not collected yet, if any."""

    state: dict[str, Any] | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line) if line.strip() else None
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict):
            continue
        if isinstance(row.get("batch"), dict):
            state = row["batch"]
        elif state is not None and row.get("batch_collected") == state.get("id"):
            state = None
    return state


def read_checkpoint(path: Path) -> tuple[dict[str, Any] | None, dict[str, dict[str, Any]]]:
    """Return the checkpoint's run fingerprint (if any) and its saved predictions."""

    header: dict[str, Any] | None = None
    entries: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return header, entries
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue  # A torn final line from a killed process.
        if isinstance(row, dict) and isinstance(row.get("checkpoint"), dict):
            header = row["checkpoint"]
            continue
        if isinstance(row, dict) and isinstance(row.get("id"), str):
            if (row.get("meta") or {}).get("error"):
                continue  # Failed calls are retried on resume.
            entries[row["id"]] = {
                "prediction": str(row.get("prediction") or ""),
                "meta": row.get("meta") or {},
                "prompt_hash": row.get("prompt_hash"),
            }
    return header, entries


def spread_sample(records: list[DatasetRecord], count: int) -> list[DatasetRecord]:
    """``count`` records spread evenly over ``records``, so a pilot touches every track."""

    if count >= len(records):
        return list(records)
    step = len(records) / count
    return [records[int(index * step)] for index in range(count)]


def summarize_usage(metas: list[dict[str, Any]], predictions: list[str]) -> dict[str, Any] | None:
    """Aggregate per-call metadata (tokens, cost, provider) into a result-level block."""

    if not any(metas):
        return None
    usage: dict[str, Any] = {"calls": len(metas)}
    for key in ("prompt_tokens", "completion_tokens", "reasoning_tokens"):
        values = [meta[key] for meta in metas if isinstance(meta.get(key), (int, float))]
        if values:
            usage[key] = int(sum(values))
    costs = [meta["cost_usd"] for meta in metas if isinstance(meta.get("cost_usd"), (int, float))]
    if costs:
        usage["cost_usd"] = round(sum(costs), 6)
    latencies = [
        meta["latency_s"] for meta in metas if isinstance(meta.get("latency_s"), (int, float))
    ]
    if latencies:
        usage["mean_latency_s"] = round(sum(latencies) / len(latencies), 3)
    usage["empty_predictions"] = sum(1 for prediction in predictions if not prediction.strip())
    usage["truncated"] = sum(
        1 for meta in metas if meta.get("finish_reason") in {"length", "max_tokens"}
    )
    refusals = sum(1 for meta in metas if meta.get("finish_reason") == "refusal")
    if refusals:
        usage["refusals"] = refusals
    usage["item_errors"] = sum(1 for meta in metas if meta.get("error"))
    for key, label in (("provider", "providers"), ("served_model", "served_models")):
        counter = Counter(str(meta[key]) for meta in metas if meta.get(key))
        if counter:
            usage[label] = dict(counter.most_common())
    return usage


def rescore_result(
    result: dict[str, Any], *, data_paths: list[str | Path] | None = None
) -> dict[str, Any]:
    """Re-apply the current scoring rules and answer keys to a result's saved predictions.

    An answer to a question that has been reworded since the run does not count any more: it
    moves to ``outdated_samples``, and back if the old wording returns. ``timestamp`` stays
    the time of the run; ``rescored_at`` records this pass.
    """

    samples = [*(result.get("samples") or []), *(result.get("outdated_samples") or [])]
    if not samples:
        raise ValueError("result has no samples; cannot rescore")

    paths = data_paths or [
        str(default_dataset_path().parent / name)
        for name in (
            "persian_eval_v1.dev.jsonl",
            "persian_eval_v1.public_eval.jsonl",
            "persian_eval_v1.hard.jsonl",
            "persian_eval_v1.practical.jsonl",
            "persian_eval_v1.challenge.jsonl",
        )
    ]
    paths = [path for path in paths if Path(path).exists()]
    records = {record.id: record for record in load_records(paths)}
    position = {record_id: index for index, record_id in enumerate(records)}

    current: list[dict[str, Any]] = []
    outdated: list[dict[str, Any]] = []
    dropped: list[str] = list(result.get("dropped_samples") or [])
    for sample in sorted(samples, key=lambda item: position.get(item["id"], len(position))):
        record = records.get(sample["id"])
        if record is None:
            # Item was removed from the dataset (e.g. rejected during review).
            # Drop it from the rescored result rather than aborting the pass.
            dropped.append(sample["id"])
        elif sample.get("prompt_hash", prompt_hash(record)) == prompt_hash(record):
            new_sample = _score_sample(record, sample)
            if "prompt_hash" not in sample:  # Older results do not say which text was asked.
                del new_sample["prompt_hash"]
            current.append(new_sample)
        else:
            outdated.append({k: v for k, v in sample.items() if k not in {"score", "details"}})
    if not current:
        raise ValueError("every saved answer is to an older wording; run the model again")

    rescored = dict(result)
    rescored["task_scores"], rescored["overall_score"] = summarize_scores(current)
    rescored["scoring_version"] = SCORING_VERSION
    rescored["dataset_version"] = DATASET_VERSION
    rescored["rescored_at"] = utc_now()
    rescored["samples"] = current
    for key, value in (("outdated_samples", outdated), ("dropped_samples", dropped)):
        rescored.pop(key, None)
        if value:
            rescored[key] = value
    return rescored


def default_dataset_path() -> Path:
    root = Path(__file__).resolve().parents[1]
    candidate = root / "data" / "persian_eval_v1.public_eval.jsonl"
    if candidate.exists():
        return candidate
    cwd_candidate = Path.cwd() / "data" / "persian_eval_v1.public_eval.jsonl"
    return cwd_candidate
