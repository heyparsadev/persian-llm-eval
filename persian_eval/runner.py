"""Evaluation runner."""

from __future__ import annotations

import json
import re
import sys
import threading
import time
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any

from .backends import AnthropicBackend, APIError, BaseBackend, prompt_hash
from .dataset import DATASET_VERSION, DatasetRecord, load_records
from .results import count_unjudged, summarize_scores, utc_now
from .rubric import score_rubric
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

    Answers to checklist (``rubric``) items come back without a score: the result counts
    them in ``unjudged`` until ``persian-eval judge`` has put them to the judges.
    """

    if concurrency < 1:
        raise ValueError("concurrency must be at least 1")
    if not include_samples and any(r.metadata.get("scoring") == "rubric" for r in records):
        raise ValueError("checklist items are judged from their saved answers; keep the samples")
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

    samples = [score_sample(record, done[record.id]) for record in records]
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
    if count_unjudged(samples):
        result["unjudged"] = count_unjudged(samples)
    if include_samples:
        result["samples"] = samples
    return result


def score_sample(
    record: DatasetRecord, saved: dict[str, Any], panel: Sequence[str] = ()
) -> dict[str, Any]:
    """A result sample for ``record``, scored from a saved prediction.

    A checklist item is scored from the verdicts saved with the prediction, and its score is
    None while a judge of ``panel`` has not given one for this exact reply.
    """

    prediction = saved.get("prediction") or ""
    score: float | None
    if record.metadata.get("scoring") == "rubric":
        score, details = score_rubric(record, prediction, saved.get("judgements") or {}, panel)
    else:
        score, details = score_record(record, prediction)
    sample = {
        "id": record.id,
        "track": record.track,
        "prompt_hash": prompt_hash(record),
        "prediction": prediction,
        "score": score,
        "details": details,
    }
    for key in ("meta", "judgements"):
        if saved.get(key):
            sample[key] = saved[key]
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

    records = load_dataset(data_paths)
    position = {record_id: index for index, record_id in enumerate(records)}

    current: list[dict[str, Any]] = []
    outdated: list[dict[str, Any]] = []
    dropped: list[str] = list(result.get("dropped_samples") or [])
    panel = list(result.get("judges") or {})
    for sample in sorted(samples, key=lambda item: position.get(item["id"], len(position))):
        record = records.get(sample["id"])
        if record is None:
            # Item was removed from the dataset (e.g. rejected during review).
            # Drop it from the rescored result rather than aborting the pass.
            dropped.append(sample["id"])
        elif sample.get("prompt_hash", prompt_hash(record)) == prompt_hash(record):
            new_sample = score_sample(record, sample, panel)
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
    kept: list[tuple[str, Any]] = [
        ("outdated_samples", outdated),
        ("dropped_samples", dropped),
        ("unjudged", count_unjudged(current)),
    ]
    for key, value in kept:
        rescored.pop(key, None)
        if value:
            rescored[key] = value
    return rescored


def load_dataset(data_paths: list[str | Path] | None = None) -> dict[str, DatasetRecord]:
    """Records by id from ``data_paths``, or from every split in data/ that exists."""

    paths = data_paths or [
        str(default_dataset_path().parent / name)
        for name in (
            "persian_eval_v1.dev.jsonl",
            "persian_eval_v1.public_eval.jsonl",
            "persian_eval_v1.hard.jsonl",
            "persian_eval_v1.practical.jsonl",
            "persian_eval_v1.challenge.jsonl",
            "persian_eval_v1.kucheh.jsonl",
        )
    ]
    return {record.id: record for record in load_records(p for p in paths if Path(p).exists())}


def run_records_of(result: dict[str, Any]) -> list[DatasetRecord]:
    """The questions a saved run was given, as they read today."""

    config = result.get("run_config") or {}
    if config.get("max_items") is not None:
        raise ValueError("a pilot run covers a sample of the questions and is not topped up")
    if not result.get("samples"):
        raise ValueError("it was saved without its answers, so every question would be new")
    paths = []
    for name in config.get("data") or []:
        # Paths are saved relative to the repository; fall back to its data folder.
        path = Path(name)
        paths.append(path if path.exists() else default_dataset_path().parent / path.name)
    tasks = config.get("tasks")
    return load_records(
        paths, split=config.get("split"), tasks=None if tasks in (None, "all") else set(tasks)
    )


def missing_records(result: dict[str, Any], records: list[DatasetRecord]) -> list[DatasetRecord]:
    """Questions that ``result`` holds no usable answer to: new, reworded since, or failed."""

    answered = set()
    for sample in result.get("samples") or []:
        failed = bool((sample.get("meta") or {}).get("error"))
        answered.update([] if failed else [(sample["id"], sample.get("prompt_hash"))])
    return [
        record
        for record in records
        if not {(record.id, prompt_hash(record)), (record.id, None)} & answered
    ]


def top_up_result(
    result: dict[str, Any],
    records: list[DatasetRecord],
    *,
    backend: BaseBackend,
    concurrency: int = 1,
    checkpoint_path: str | Path | None = None,
    max_item_errors: int = 0,
    batch: bool = False,
    wait_for_batch: bool = True,
) -> dict[str, Any]:
    """Ask only the questions that ``result`` lacks an answer to, with the run's own settings.

    The answers it already holds are kept and scored again; an answer to an older wording
    gives way to the new one. ``top_ups`` records when questions were added, and how many.
    """

    missing = missing_records(result, records)
    if not missing:
        return result
    fresh = run_records(
        missing,
        backend=backend,
        model_id=result["model_id"],
        model_type=result["model_type"],
        revision=result["revision"],
        run_config=result["run_config"],
        concurrency=concurrency,
        checkpoint_path=checkpoint_path,
        resume=True,
        max_item_errors=max_item_errors,
        batch=batch,
        wait_for_batch=wait_for_batch,
    )
    panel = list(result.get("judges") or {})
    asked = {sample["id"]: sample for sample in fresh["samples"]}
    kept = {sample["id"]: sample for sample in result.get("samples") or []}
    samples = []
    for record in records:
        sample = asked.get(record.id)
        if sample is None:
            sample = score_sample(record, kept[record.id], panel)
            if "prompt_hash" not in kept[record.id]:  # As in a rescore: not known, not claimed.
                del sample["prompt_hash"]
        samples.append(sample)
    merged = dict(result)
    merged["samples"] = samples
    merged["task_scores"], merged["overall_score"] = summarize_scores(samples)
    merged["scoring_version"] = SCORING_VERSION
    merged["dataset_version"] = DATASET_VERSION
    entry: dict[str, Any] = {"timestamp": fresh["timestamp"], "items": len(missing)}
    cost = (fresh.get("usage") or {}).get("cost_usd")
    if cost is not None:
        entry["cost_usd"] = cost
    merged["top_ups"] = [*(result.get("top_ups") or []), entry]
    metas = [sample.get("meta") or {} for sample in samples]
    if all(metas):  # Otherwise the totals would cover only the questions asked now.
        usage = summarize_usage(metas, [sample["prediction"] for sample in samples])
        if usage:
            merged["usage"] = usage
    outdated = [s for s in result.get("outdated_samples") or [] if s["id"] not in asked]
    known = {record.id for record in records}
    gone = [sample_id for sample_id in kept if sample_id not in known]
    kept_keys: list[tuple[str, Any]] = [
        ("outdated_samples", outdated),
        ("dropped_samples", [*(result.get("dropped_samples") or []), *gone]),
        ("unjudged", count_unjudged(samples)),
    ]
    for key, value in kept_keys:
        merged.pop(key, None)
        if value:
            merged[key] = value
    return merged


def default_dataset_path() -> Path:
    root = Path(__file__).resolve().parents[1]
    candidate = root / "data" / "persian_eval_v1.public_eval.jsonl"
    if candidate.exists():
        return candidate
    cwd_candidate = Path.cwd() / "data" / "persian_eval_v1.public_eval.jsonl"
    return cwd_candidate
