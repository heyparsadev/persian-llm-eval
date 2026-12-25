"""Command-line interface for Persian LLM Eval."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from .backends import BaseBackend, GenerationConfig, create_backend
from .dataset import DatasetError, duplicate_prompts, load_records
from .judge import calibrate, judge_results, load_panel
from .leaderboard import build_leaderboard, write_csv, write_leaderboard
from .results import ResultError, load_result, write_result
from .runner import (
    BatchPending,
    default_dataset_path,
    missing_records,
    rescore_result,
    run_records,
    run_records_of,
    spread_sample,
    top_up_result,
)

COMMANDS = {
    "run": "run_command",
    "validate": "validate_command",
    "leaderboard": "leaderboard_command",
    "leakage": "leakage_command",
    "rescore": "rescore_command",
    "judge": "judge_command",
    "top-up": "top_up_command",
}


def main(argv: list[str] | None = None) -> int:
    if argv is None:  # Run as a command, not called from other code or a test.
        load_env_file()
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = globals().get(COMMANDS.get(args.command, ""))
    if handler is None:
        return 0
    try:
        return handler(args)
    except (DatasetError, ResultError, RuntimeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def load_env_file(path: str | Path = ".env") -> list[str]:
    """Set environment variables from the ``KEY=value`` lines of a local ``.env`` file.

    This is where API keys can live instead of the shell profile. A variable that is already
    set keeps its value. Returns the names that were set; the values are never printed.
    """

    env_file = Path(path)
    if not env_file.is_file():
        return []
    loaded = []
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip().removeprefix("export ").strip()
        name, separator, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not separator or line.startswith("#") or not name.isidentifier():
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if not os.environ.get(name):
            os.environ[name] = value
            loaded.append(name)
    return loaded


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="persian-eval")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run a model on a Persian Eval JSONL dataset")
    run_parser.add_argument("--model", required=True, help="Model ID or API model name")
    run_parser.add_argument(
        "--backend",
        default="mock",
        choices=["mock", "hf", "openai-compatible", "openai-responses", "anthropic", "openrouter"],
    )
    run_parser.add_argument(
        "--model-type", default=None, choices=["open-weight", "open-source", "api", "mock", "other"]
    )
    run_parser.add_argument("--revision", default=None)
    run_parser.add_argument("--tasks", default="all", help="all or comma-separated track names")
    run_parser.add_argument("--split", default=None)
    run_parser.add_argument("--data", nargs="+", default=[str(default_dataset_path())])
    run_parser.add_argument("--output", required=True)
    run_parser.add_argument("--max-new-tokens", type=int, default=96)
    run_parser.add_argument("--temperature", type=float, default=0.0)
    run_parser.add_argument("--base-url", default=None, help="OpenAI-compatible base URL")
    run_parser.add_argument(
        "--reasoning-effort",
        default=None,
        choices=["none", "minimal", "low", "medium", "high", "xhigh", "max"],
        help="Optional reasoning/effort level for reasoning models",
    )
    run_parser.add_argument(
        "--thinking",
        default=None,
        choices=["adaptive", "enabled", "disabled"],
        help="Optional Anthropic thinking mode",
    )
    run_parser.add_argument(
        "--thinking-budget-tokens",
        type=int,
        default=None,
        help="Optional Anthropic manual thinking token budget",
    )
    run_parser.add_argument(
        "--dtype", default="bfloat16", choices=["auto", "bfloat16", "float16", "float32"]
    )
    run_parser.add_argument(
        "--quantization",
        default=None,
        choices=["4bit", "8bit"],
        help="Optional HF bitsandbytes quantization",
    )
    run_parser.add_argument(
        "--no-samples", action="store_true", help="Do not include sample-level predictions"
    )
    run_parser.add_argument(
        "--provider",
        default=None,
        help="OpenRouter: comma-separated provider order to pin, e.g. 'anthropic,google-vertex'",
    )
    run_parser.add_argument(
        "--no-fallbacks",
        action="store_true",
        help="OpenRouter: fail instead of routing outside --provider",
    )
    run_parser.add_argument(
        "--data-collection",
        default=None,
        choices=["allow", "deny"],
        help="OpenRouter: 'deny' only routes to providers that do not store/train on prompts",
    )
    run_parser.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help="Parallel API requests (API backends only; results keep dataset order)",
    )
    run_parser.add_argument(
        "--resume",
        action="store_true",
        help="Continue an interrupted run from <output>.partial.jsonl instead of starting over",
    )
    run_parser.add_argument(
        "--max-item-errors",
        type=int,
        default=0,
        help="Let up to N items whose API call keeps failing score 0 instead of aborting",
    )
    run_parser.add_argument(
        "--batch",
        action="store_true",
        help="anthropic: send the items as one Message Batch at half price "
        "(most finish within an hour, at most 24h); the batch id is kept in the checkpoint",
    )
    run_parser.add_argument(
        "--no-wait",
        action="store_true",
        help="With --batch: submit the batch, or check it, and exit if it has not ended; "
        "rerun with --resume to collect the results",
    )
    run_parser.add_argument(
        "--max-items",
        type=int,
        default=None,
        help="Pilot run: only N items, spread evenly over the selected data",
    )

    validate_parser = subparsers.add_parser(
        "validate", help="Validate result JSON or dataset JSONL"
    )
    validate_parser.add_argument("paths", nargs="+")
    validate_parser.add_argument("--dataset", action="store_true")

    leakage_parser = subparsers.add_parser(
        "leakage", help="Check duplicate prompts across JSONL datasets"
    )
    leakage_parser.add_argument("paths", nargs="+")

    rescore_parser = subparsers.add_parser(
        "rescore",
        help="Re-apply current scoring to the saved sample predictions of result files",
    )
    rescore_parser.add_argument("inputs", nargs="+", metavar="input", help="Existing result JSON")
    destination = rescore_parser.add_mutually_exclusive_group(required=True)
    destination.add_argument("--output", help="Path to write the rescored result (one input)")
    destination.add_argument(
        "--in-place", action="store_true", help="Update the input files whose scores changed"
    )
    rescore_parser.add_argument(
        "--data",
        nargs="+",
        default=None,
        help="Dataset JSONL files (defaults to every persian_eval_v1.*.jsonl split in data/)",
    )

    _add_judge_parsers(subparsers)

    leaderboard_parser = subparsers.add_parser("leaderboard", help="Leaderboard operations")
    leaderboard_subparsers = leaderboard_parser.add_subparsers(
        dest="leaderboard_command", required=True
    )
    build = leaderboard_subparsers.add_parser(
        "build", help="Build leaderboard artifacts from result JSON files"
    )
    build.add_argument("results", nargs="+")
    build.add_argument("--output", default="leaderboard/leaderboard.json")
    build.add_argument("--csv", default=None)
    build.add_argument(
        "--include-mock",
        action="store_true",
        help="Also list smoke tests of the mock backend (left out by default)",
    )

    return parser


def _add_judge_parsers(subparsers: Any) -> None:
    judge_parser = subparsers.add_parser(
        "judge",
        help="Put the saved answers to checklist items before a panel of judge models",
    )
    judge_parser.add_argument(
        "inputs",
        nargs="+",
        metavar="input",
        help="Result JSON files; with --calibrate, dataset JSONL files",
    )
    judge_parser.add_argument(
        "--panel",
        default="configs/judges.json",
        help="File that lists the judge models, or `mock` for a smoke test that calls no API",
    )
    judge_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show how many answers each judge would be asked about and exit",
    )
    judge_parser.add_argument(
        "--data",
        nargs="+",
        default=None,
        help="Dataset JSONL files (defaults to every persian_eval_v1.*.jsonl split in data/)",
    )
    judge_parser.add_argument(
        "--calibrate",
        action="store_true",
        help="Judge each item's reference answer and flawed answer, to test the checklists",
    )
    judge_parser.add_argument(
        "--output",
        default="data/kucheh_calibration.json",
        help="With --calibrate: where the verdicts are written",
    )
    judge_parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Do not wait for a judge's Message Batch; rerun the same command to collect it",
    )
    judge_parser.add_argument(
        "--retry-unreadable",
        action="store_true",
        help="Ask again where a judge's earlier reply could not be read",
    )

    top_up_parser = subparsers.add_parser(
        "top-up",
        help="Ask a saved run only the questions it has no answer to in their current wording",
    )
    top_up_parser.add_argument("inputs", nargs="+", metavar="input", help="Existing result JSON")
    top_up_parser.add_argument(
        "--dry-run", action="store_true", help="Show how many questions each run lacks and exit"
    )
    top_up_parser.add_argument("--concurrency", type=int, default=4, help="Parallel API requests")
    top_up_parser.add_argument(
        "--max-item-errors",
        type=int,
        default=0,
        help="Let up to N questions whose API call keeps failing score 0 instead of aborting",
    )
    top_up_parser.add_argument(
        "--batch",
        action="store_true",
        help="anthropic runs: send each run's questions as one Message Batch at half price",
    )
    top_up_parser.add_argument(
        "--no-wait",
        action="store_true",
        help="With --batch: submit every batch and exit; rerun the same command to collect them",
    )


def run_command(args: argparse.Namespace) -> int:
    tasks = parse_tasks(args.tasks)
    records = load_records(args.data, split=args.split, tasks=tasks)
    if not records:
        raise DatasetError("no records matched the requested split/tasks")
    if args.max_items is not None:
        if args.max_items < 1:
            raise ValueError("--max-items must be at least 1")
        records = spread_sample(records, args.max_items)

    if args.concurrency > 1 and args.backend == "hf":
        raise ValueError("--concurrency > 1 is only supported for API backends")
    if args.batch and args.backend != "anthropic":
        raise ValueError("--batch is only supported for the anthropic backend")
    if args.no_wait and not args.batch:
        raise ValueError("--no-wait only applies to --batch")
    model_type = args.model_type or infer_model_type(args.backend)
    provider_order = [item.strip() for item in (args.provider or "").split(",") if item.strip()]
    config = GenerationConfig(
        max_new_tokens=args.max_new_tokens,
        temperature=args.temperature,
        base_url=args.base_url,
        dtype=args.dtype,
        quantization=args.quantization,
        reasoning_effort=args.reasoning_effort,
        thinking_type=args.thinking,
        thinking_budget_tokens=args.thinking_budget_tokens,
        provider_order=provider_order or None,
        allow_fallbacks=not args.no_fallbacks,
        data_collection=args.data_collection,
    )
    backend = create_backend(args.backend, args.model, revision=args.revision, config=config)
    run_config = {
        "data": [str(Path(path)) for path in args.data],
        "tasks": "all" if tasks is None else sorted(tasks),
        "split": args.split,
        "max_new_tokens": args.max_new_tokens,
        "temperature": args.temperature,
        "dtype": args.dtype,
        "quantization": args.quantization,
        "reasoning_effort": args.reasoning_effort,
        "thinking": args.thinking,
        "thinking_budget_tokens": args.thinking_budget_tokens,
    }
    if args.backend == "openrouter":
        run_config["provider_order"] = provider_order or None
        run_config["allow_fallbacks"] = not args.no_fallbacks
        run_config["data_collection"] = args.data_collection
    if args.batch:
        run_config["batch"] = True
    if args.max_items is not None:
        run_config["max_items"] = args.max_items
    checkpoint = Path(f"{args.output}.partial.jsonl")
    try:
        result = run_records(
            records,
            backend=backend,
            model_id=args.model,
            model_type=model_type,
            revision=args.revision,
            run_config=run_config,
            include_samples=not args.no_samples,
            concurrency=args.concurrency,
            checkpoint_path=checkpoint,
            resume=args.resume,
            max_item_errors=args.max_item_errors,
            batch=args.batch,
            wait_for_batch=not args.no_wait,
        )
    except BatchPending as pending:
        counts = ", ".join(f"{value} {key}" for key, value in pending.counts.items())
        print(
            f"batch {pending.batch_id} is still running ({counts}); "
            "rerun the same command with --resume to collect it"
        )
        return 0
    write_result(args.output, result)
    checkpoint.unlink(missing_ok=True)
    print(f"wrote {args.output}{_run_summary(result, len(records))}")
    return 0


def _run_summary(result: dict[str, Any], count: int) -> str:
    summary = f" | overall={result['overall_score']:.4f}" if result["task_scores"] else ""
    summary += f" | records={count}"
    cost = result.get("usage", {}).get("cost_usd")
    if cost is not None:
        summary += f" | cost=${cost:.4f}"
    if result.get("unjudged"):
        summary += f" | {result['unjudged']} answer(s) wait for `persian-eval judge`"
    return summary


def validate_command(args: argparse.Namespace) -> int:
    if args.dataset:
        records = load_records(args.paths)
        duplicates = duplicate_prompts(records)
        print(f"dataset ok | records={len(records)} | duplicate_prompts={len(duplicates)}")
        return 0
    for path in args.paths:
        load_result(path)
        print(f"result ok | {path}")
    return 0


def leaderboard_command(args: argparse.Namespace) -> int:
    if args.leaderboard_command != "build":
        raise ValueError(f"unsupported leaderboard command: {args.leaderboard_command}")
    leaderboard = build_leaderboard(args.results, include_mock=args.include_mock)
    write_leaderboard(args.output, leaderboard)
    if args.csv:
        write_csv(args.csv, leaderboard)
    listed = len(leaderboard["main"]) + len(leaderboard["reference"])
    summary = (
        f"wrote {args.output} | main={len(leaderboard['main'])} | "
        f"reference={len(leaderboard['reference'])}"
    )
    if listed < len(args.results):
        summary += f" | skipped mock results={len(args.results) - listed}"
    print(summary)
    return 0


def rescore_command(args: argparse.Namespace) -> int:
    if args.output and len(args.inputs) > 1:
        raise ValueError("--output takes one input; use --in-place for several")
    # Everything is rescored before anything is written, so an error changes no file.
    pairs = []
    for path in args.inputs:
        original = load_result(path)
        pairs.append((path, original, rescore_result(original, data_paths=args.data)))
    for path, original, rescored in pairs:
        if args.in_place and _same_scores(original, rescored):
            print(f"unchanged {path} | overall {original['overall_score']:.4f}")
            continue
        output = path if args.in_place else args.output
        write_result(output, rescored)
        print(
            f"rescored {path} -> {output} | "
            f"overall {original['overall_score']:.4f} -> {rescored['overall_score']:.4f}"
        )
    return 0


def judge_command(args: argparse.Namespace) -> int:
    panel = load_panel(args.panel)
    options: dict[str, Any] = {
        "wait": not args.no_wait,
        "retry_unreadable": args.retry_unreadable,
        "dry_run": args.dry_run,
    }
    problems: list[str] = []
    scored: dict[str, dict[str, Any]] = {}
    if args.calibrate:
        report, problems = calibrate(args.inputs, panel, args.output, **options)
    else:
        report, scored = judge_results(args.inputs, panel, data_paths=args.data, **options)
    for label, summary in report.items():
        print(_judge_line(label, summary, dry_run=args.dry_run))
    if args.dry_run:
        return 0
    for path, result in scored.items():
        line = f"judged {path}"
        if result["task_scores"]:
            line += f" | overall={result['overall_score']:.4f}"
        if result.get("unjudged"):
            line += f" | {result['unjudged']} answer(s) still wait: run the same command again"
        print(line)
    if args.calibrate:
        for problem in problems:
            print(f"problem: {problem}")
        print(f"wrote {args.output} | problems={len(problems)}")
    return 1 if problems else 0


def _judge_line(label: str, summary: dict[str, Any], *, dry_run: bool) -> str:
    verb = "would be asked" if dry_run else "asked"
    line = f"judge {label} | {verb} about {summary['asked']} answer(s)"
    for key in ("unreadable", "failed"):
        if summary[key]:
            line += f" | {key}={summary[key]}"
    if summary.get("cost_usd"):
        line += f" | cost=${summary['cost_usd']:.4f}"
    if summary.get("batch"):
        line += f" | batch {summary['batch']} is running: rerun the same command to collect it"
    if "reference_checks" in summary:  # A calibration: how this judge did on its own.
        line += (
            f" | failed {summary['reference_failed']} of {summary['reference_checks']} checks "
            f"of the reference answers | missed {summary['flaws_missed']} of "
            f"{summary['flaws']} planted flaws"
        )
        if summary["decisions"]:
            line += (
                f" | alone against the other judges on {summary['alone']} of "
                f"{summary['decisions']} decisions ({summary['alone_passing']} by passing)"
            )
        if summary["unread"]:
            line += f" | {summary['unread']} worked answer(s) not judged"
    return line


def top_up_command(args: argparse.Namespace) -> int:
    plans = []
    for path in args.inputs:
        saved = load_result(path)
        try:
            records = run_records_of(saved)
        except ValueError as exc:
            print(f"skipped {path} | {exc}")
            continue
        missing = missing_records(saved, records)
        if missing:
            plans.append((path, saved, records, len(missing)))
        print(f"{path} | {len(missing)} of {len(records)} question(s) to ask")
    total = sum(count for *_, count in plans)
    if args.dry_run or not total:
        print(f"{total} question(s) to ask in {len(plans)} run(s)")
        return 0
    # Every batch is submitted before the first one is collected, so they all run at once.
    rounds = [False, True] if args.batch and not args.no_wait else [not args.no_wait]
    finished: set[str] = set()
    failed: set[str] = set()
    for wait in rounds:
        for path, saved, records, count in plans:
            if path in finished or path in failed:
                continue
            checkpoint = Path(f"{path}.partial.jsonl")
            try:
                merged = top_up_result(
                    saved,
                    records,
                    backend=saved_backend(saved),
                    concurrency=args.concurrency,
                    checkpoint_path=checkpoint,
                    max_item_errors=args.max_item_errors,
                    batch=args.batch and saved["backend"] == "anthropic",
                    wait_for_batch=wait,
                )
            except BatchPending as pending:
                if wait is rounds[-1]:
                    print(f"{path} | batch {pending.batch_id} is running; rerun to collect it")
                continue
            except (RuntimeError, ValueError) as exc:
                # One run that cannot be reached (no key for its backend, a retired model)
                # does not stop the others.
                failed.add(path)
                print(f"failed {path} | {exc}", file=sys.stderr)
                continue
            write_result(path, merged)
            checkpoint.unlink(missing_ok=True)
            finished.add(path)
            print(f"topped up {path} | asked {count}{_top_up_summary(saved, merged)}")
    if failed:
        print(f"{len(failed)} run(s) could not be topped up", file=sys.stderr)
    return 1 if failed else 0


def _top_up_summary(before: dict[str, Any], after: dict[str, Any]) -> str:
    summary = ""
    if after["task_scores"]:
        summary += f" | overall {before['overall_score']:.4f} -> {after['overall_score']:.4f}"
    cost = after["top_ups"][-1].get("cost_usd")
    return summary + (f" | cost=${cost:.4f}" if cost is not None else "")


def saved_backend(result: dict[str, Any]) -> BaseBackend:
    """The backend a saved run used, set up the way its ``run_config`` records."""

    config = result["run_config"]
    generation = GenerationConfig(
        max_new_tokens=int(config.get("max_new_tokens", 96)),
        temperature=float(config.get("temperature", 0.0)),
        dtype=config.get("dtype") or "bfloat16",
        quantization=config.get("quantization"),
        reasoning_effort=config.get("reasoning_effort"),
        thinking_type=config.get("thinking"),
        thinking_budget_tokens=config.get("thinking_budget_tokens"),
        provider_order=config.get("provider_order"),
        allow_fallbacks=config.get("allow_fallbacks", True),
        data_collection=config.get("data_collection"),
    )
    return create_backend(
        result["backend"], result["model_id"], revision=result["revision"], config=generation
    )


def _same_scores(first: dict[str, Any], second: dict[str, Any]) -> bool:
    """Whether two results differ in nothing but the time they were rescored."""

    return {**first, "rescored_at": None} == {**second, "rescored_at": None}


def leakage_command(args: argparse.Namespace) -> int:
    records = load_records(args.paths)
    duplicates = duplicate_prompts(records)
    if duplicates:
        for first, second in duplicates:
            print(f"duplicate_prompt: {first} == {second}")
        return 1
    print(f"leakage check ok | records={len(records)} | duplicate_prompts=0")
    return 0


def parse_tasks(value: str) -> set[str] | None:
    if value == "all":
        return None
    return {item.strip() for item in value.split(",") if item.strip()}


def infer_model_type(backend: str) -> str:
    if backend in {"openai-compatible", "openai-responses", "anthropic", "openrouter"}:
        return "api"
    if backend == "mock":
        return "mock"
    return "open-weight"


if __name__ == "__main__":
    raise SystemExit(main())
