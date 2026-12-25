"""Put saved answers to checklist items before a panel of judge models.

``persian-eval run`` leaves the answers to ``rubric`` items unscored. ``judge_results`` sends
each of them, with its checklist, to every judge of a panel and stores the verdicts next to
the answer, so the score can be recomputed (``persian-eval rescore``) without paying again.
A verdict is only asked for once: it stays valid while the question, the checklist, the reply,
and the instructions to the judge all read the same.

``calibrate`` does the same for the reference and the deliberately flawed answer that every
item carries. That tests the checklists themselves, before any model is run on them.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .backends import BaseBackend, GenerationConfig, create_backend, prompt_hash
from .dataset import DatasetRecord, load_records
from .results import load_result, utc_now, write_result
from .rubric import (
    calibration_problems,
    judge_accuracy,
    judge_prompt,
    judgement_hash,
    parse_judgement,
)
from .runner import BatchPending, load_dataset, rescore_result, run_records

CALIBRATED = ("reference", "wrong")
# Instead of a panel file: two made-up judges that fail every check, for smoke tests.
MOCK_PANEL = "mock"
RAW_CHARS = 4000


@dataclass(frozen=True)
class Judge:
    """One judge model and how it is called."""

    label: str
    backend: str
    model: str
    reasoning_effort: str | None = None
    max_new_tokens: int = 3000
    batch: bool = False
    concurrency: int = 4
    provider: str | None = None
    data_collection: str | None = None

    def spec(self) -> dict[str, Any]:
        """What a result records about this judge."""

        return {
            "backend": self.backend,
            "model": self.model,
            "reasoning_effort": self.reasoning_effort,
        }


@dataclass
class Sheet:
    """Answers to judge together: those of one result file, or one kind of worked answer."""

    name: str
    samples: list[dict[str, Any]]


def load_panel(path: str | Path) -> list[Judge]:
    """The enabled judges of a panel file such as configs/judges.json."""

    if str(path) == MOCK_PANEL:
        return [Judge(f"mock-{number}", "mock", "mock") for number in (1, 2)]
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    defaults = config.get("defaults") or {}
    judges = []
    for entry in config.get("judges") or []:
        merged = {**defaults, **entry}
        if not merged.pop("enabled", True):
            continue
        merged.pop("note", None)
        try:
            judges.append(Judge(**merged))
        except TypeError as exc:
            raise ValueError(f"{path}: {exc}") from exc
    labels = [judge.label for judge in judges]
    if not judges or len(set(labels)) != len(labels):
        raise ValueError(f"{path}: a panel needs at least one judge, each with its own label")
    return judges


def ask(
    judge: Judge,
    prompts: dict[str, str],
    *,
    checkpoint: Path,
    wait: bool = True,
    backend: BaseBackend | None = None,
) -> dict[str, tuple[str, dict[str, Any]]]:
    """Send ``prompts`` to ``judge``; its reply and call metadata by the same keys.

    The calls go through the benchmark's own runner, so they are checkpointed, can run in
    parallel or as one Message Batch, and report their cost. The caller removes the
    checkpoint once the replies are stored.
    """

    records = [
        DatasetRecord(
            id=key,
            track="judge",
            prompt=prompt,
            choices=None,
            answer={},
            # Sent as it is: no closing instruction and no system prompt.
            metadata={"scoring": "instruction", "system_prompt": None},
            source="judge",
            split="judge",
        )
        for key, prompt in prompts.items()
    ]
    if backend is None:
        providers = [item.strip() for item in (judge.provider or "").split(",") if item.strip()]
        config = GenerationConfig(
            max_new_tokens=judge.max_new_tokens,
            reasoning_effort=judge.reasoning_effort,
            provider_order=providers or None,
            data_collection=judge.data_collection,
        )
        backend = create_backend(judge.backend, judge.model, revision=None, config=config)
    result = run_records(
        records,
        backend=backend,
        model_id=judge.model,
        model_type="api",
        revision=None,
        run_config={"judge": asdict(judge)},
        concurrency=1 if judge.batch else judge.concurrency,
        checkpoint_path=checkpoint,
        resume=True,
        # One answer a judge cannot be asked about must not lose the rest; a wrong model
        # name or an empty account still stops the run early.
        max_item_errors=max(3, len(records) // 10),
        batch=judge.batch,
        wait_for_batch=wait,
    )
    return {
        sample["id"]: (sample["prediction"], sample.get("meta") or {})
        for sample in result["samples"]
    }


def collect_judgements(
    sheets: list[Sheet],
    panel: list[Judge],
    records: dict[str, DatasetRecord],
    *,
    checkpoint_dir: Path,
    save: Callable[[], None],
    wait: bool = True,
    retry_unreadable: bool = False,
    dry_run: bool = False,
    backends: dict[str, BaseBackend] | None = None,
) -> dict[str, dict[str, Any]]:
    """Ask every judge about each answer it has not judged yet, and store what it says.

    Verdicts go into ``sample["judgements"][label]``. ``save`` is called after each judge,
    before its checkpoint is removed, so a later failure never loses verdicts already paid
    for. An answer the judge could not be asked about (an API error) is asked again next
    time; a reply that could not be read is kept as an abstention unless ``retry_unreadable``.

    A judge that answers in a Message Batch is sent its batch first, so that it runs while
    the others are asked; with ``wait=False`` a batch that has not ended is left for the next
    call. Returns, per judge, how many answers it was asked about and what that cost;
    ``dry_run`` only counts them.
    """

    todo = {judge.label: _pending(judge, sheets, records, retry_unreadable) for judge in panel}
    report: dict[str, dict[str, Any]] = {
        label: {"asked": len(pending), "unreadable": 0, "failed": 0}
        for label, pending in todo.items()
    }
    if dry_run:
        return report

    def checkpoint_of(judge: Judge) -> Path:
        return checkpoint_dir / f"judge-{judge.label}.partial.jsonl"

    def ask_judge(judge: Judge, wait: bool) -> dict[str, tuple[str, dict[str, Any]]]:
        prompts = {
            key: judge_prompt(record, sample["prediction"])
            for key, (sample, record, _) in todo[judge.label].items()
        }
        backend = (backends or {}).get(judge.label)
        return ask(judge, prompts, checkpoint=checkpoint_of(judge), wait=wait, backend=backend)

    for judge in panel:
        if judge.batch and todo[judge.label]:
            with contextlib.suppress(BatchPending):
                ask_judge(judge, wait=False)
    for judge in panel:
        pending, summary = todo[judge.label], report[judge.label]
        if not pending:
            continue
        try:
            replies = ask_judge(judge, wait)
        except BatchPending as running:
            summary["batch"] = running.batch_id
            continue
        cost = 0.0
        for key, (sample, record, current) in pending.items():
            reply, meta = replies.get(key, ("", {"error": "no reply"}))
            if meta.get("error"):
                summary["failed"] += 1
                continue
            entry: dict[str, Any] = {"hash": current}
            parsed = parse_judgement(reply, record)
            if parsed is None:
                summary["unreadable"] += 1
                # Kept whole enough to see why: a judge's reply is rarely longer.
                entry.update({"error": "unreadable verdict", "raw": reply[:RAW_CHARS]})
            else:
                entry.update(parsed)
            if isinstance(meta.get("cost_usd"), (int, float)):
                entry["cost_usd"] = meta["cost_usd"]
                cost += meta["cost_usd"]
            sample.setdefault("judgements", {})[judge.label] = entry
        summary["cost_usd"] = round(cost, 6)
        save()
        checkpoint_of(judge).unlink(missing_ok=True)
    return report


def _pending(
    judge: Judge,
    sheets: list[Sheet],
    records: dict[str, DatasetRecord],
    retry_unreadable: bool,
) -> dict[str, tuple[dict[str, Any], DatasetRecord, str]]:
    """The answers ``judge`` still has to see, with their record and the hash to store."""

    pending: dict[str, tuple[dict[str, Any], DatasetRecord, str]] = {}
    for sheet in sheets:
        for sample in sheet.samples:
            record = records.get(sample["id"])
            current = _judgeable(sample, record)
            if record is None or current is None:
                continue
            saved = (sample.get("judgements") or {}).get(judge.label) or {}
            if saved.get("hash") == current and ("verdicts" in saved or not retry_unreadable):
                continue
            pending[f"{sheet.name}::{sample['id']}"] = (sample, record, current)
    return pending


def _judgeable(sample: dict[str, Any], record: DatasetRecord | None) -> str | None:
    """The hash a verdict on ``sample`` must carry, or None if there is nothing to judge."""

    prediction = sample.get("prediction") or ""
    if record is None or record.metadata.get("scoring") != "rubric" or not prediction.strip():
        return None
    if sample.get("prompt_hash", prompt_hash(record)) != prompt_hash(record):
        return None  # An answer to an older wording of the question.
    return judgement_hash(record, prediction)


def judge_results(
    paths: Iterable[str | Path],
    panel: list[Judge],
    *,
    data_paths: list[str | Path] | None = None,
    wait: bool = True,
    retry_unreadable: bool = False,
    dry_run: bool = False,
    backends: dict[str, BaseBackend] | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Judge the checklist answers of result files and write their scores into them.

    Returns the judges' report (see ``collect_judgements``) and the scored results by path.
    ``dry_run`` asks nobody and writes nothing.
    """

    records = load_dataset(data_paths)
    results = {str(path): load_result(path) for path in paths}
    specs = {judge.label: judge.spec() for judge in panel}
    sheets = [Sheet(path, result.get("samples") or []) for path, result in results.items()]
    scored: dict[str, dict[str, Any]] = {}

    def save() -> None:
        for path, result in results.items():
            judged = {**result, "judges": specs, "judged_at": utc_now()}
            cost = sum(
                entry.get("cost_usd", 0.0)
                for sample in result.get("samples") or []
                for entry in (sample.get("judgements") or {}).values()
            )
            if cost:
                judged["judging_cost_usd"] = round(cost, 6)
            scored[path] = rescore_result(judged, data_paths=data_paths)
            write_result(path, scored[path])

    checkpoint_dir = Path(next(iter(results))).parent if results else Path(".")
    report = collect_judgements(
        sheets,
        panel,
        records,
        checkpoint_dir=checkpoint_dir,
        save=save,
        wait=wait,
        retry_unreadable=retry_unreadable,
        dry_run=dry_run,
        backends=backends,
    )
    if not dry_run:
        save()
    return report, scored


def calibrate(
    dataset_paths: Iterable[str | Path],
    panel: list[Judge],
    output: str | Path,
    *,
    wait: bool = True,
    retry_unreadable: bool = False,
    dry_run: bool = False,
    backends: dict[str, BaseBackend] | None = None,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Have the panel judge each item's reference answer and its deliberately flawed answer.

    The verdicts are written to ``output``. Returns the judges' report and what is wrong:
    a reference answer has to meet every check, and the flawed one has to fail the checks its
    item names (``metadata.wrong_checks``). An item listed there has an unclear check, or a
    worked answer that does not show what it should.

    The report also says how each judge did on its own (see ``judge_accuracy``), which is
    how to tell whether a judge is good enough for the panel.
    """

    records = {
        record.id: record
        for record in load_records(dataset_paths)
        if record.metadata.get("scoring") == "rubric"
    }
    target = Path(output)
    saved = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    saved_items = saved.get("items") or {}
    sheets = []
    for kind in CALIBRATED:
        samples = []
        for record in records.values():
            text = record.metadata.get(f"{kind}_response")
            if text:
                previous = (saved_items.get(record.id) or {}).get(kind) or {}
                samples.append(
                    {
                        "id": record.id,
                        "prediction": str(text),
                        "judgements": dict(previous.get("judgements") or {}),
                    }
                )
        sheets.append(Sheet(kind, samples))
    specs = {judge.label: judge.spec() for judge in panel}

    def current() -> dict[str, Any]:
        items: dict[str, dict[str, Any]] = {}
        for sheet in sheets:
            for sample in sheet.samples:
                items.setdefault(sample["id"], {})[sheet.name] = {
                    "judgements": sample["judgements"]
                }
        return {"judges": specs, "items": items}

    def save() -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(current(), handle, ensure_ascii=False, indent=1, sort_keys=True)
            handle.write("\n")

    report = collect_judgements(
        sheets,
        panel,
        records,
        checkpoint_dir=target.parent,
        save=save,
        wait=wait,
        retry_unreadable=retry_unreadable,
        dry_run=dry_run,
        backends=backends,
    )
    if dry_run:
        return report, []
    save()
    for label, counts in judge_accuracy(records.values(), current()).items():
        report[label].update(counts)
    return report, calibration_problems(records.values(), current())
