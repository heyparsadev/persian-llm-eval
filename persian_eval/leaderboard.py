"""Leaderboard artifact generation."""

from __future__ import annotations

import csv
import json
import math
import random
import re
from collections import defaultdict
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from .results import load_result, summarize_scores, utc_now

# Bootstrap defaults. Iterations are intentionally modest so leaderboard
# generation stays sub-second for typical run counts.
DEFAULT_BOOTSTRAP_ITERATIONS = 1000
DEFAULT_BOOTSTRAP_CONFIDENCE = 0.95
DEFAULT_BOOTSTRAP_SEED = 1729


def build_leaderboard(
    result_paths: list[str | Path],
    *,
    bootstrap_iterations: int = DEFAULT_BOOTSTRAP_ITERATIONS,
    bootstrap_confidence: float = DEFAULT_BOOTSTRAP_CONFIDENCE,
    bootstrap_seed: int = DEFAULT_BOOTSTRAP_SEED,
    include_mock: bool = False,
) -> dict[str, Any]:
    """Rank result files, which must all carry scores of the same versions.

    Runs of one split are scored on the same questions (see ``comparable_results``). Smoke
    tests of the mock backend are left out unless asked for. A run whose checklist answers
    still wait for their judges cannot be ranked.
    """

    loaded = {str(path): load_result(path) for path in result_paths}
    listed = {
        path: result for path, result in loaded.items() if include_mock or not is_mock(result)
    }
    waiting = [path for path, result in listed.items() if result.get("unjudged")]
    if waiting:
        raise ValueError(
            f"{len(waiting)} result(s) have answers that the judges have not seen yet "
            f"(first: {waiting[0]}); run `persian-eval judge` on them"
        )
    rows: list[dict[str, Any]] = []
    for path, result in zip(listed, comparable_results(list(listed.values())), strict=True):
        row = {
            "run": Path(path).stem,
            "split": result_split(result),
            "model_id": result["model_id"],
            "model_type": result["model_type"],
            "backend": result["backend"],
            "revision": result["revision"],
            "overall_score": round(float(result["overall_score"]), 6),
            "items": sum(int(track["n"]) for track in result["task_scores"].values()),
            "scoring_version": result.get("scoring_version", 1),
            "dataset_version": result.get("dataset_version", "1.1"),
            "timestamp": result["timestamp"],
            "artifact": path,
        }
        if result.get("judges"):
            row["judges"] = ", ".join(result["judges"])
        for track, score_data in result["task_scores"].items():
            row[f"{track}_score"] = round(float(score_data["score"]), 6)
            row[f"{track}_n"] = int(score_data["n"])
        usage = result.get("usage")
        if isinstance(usage, dict) and isinstance(usage.get("cost_usd"), (int, float)):
            row["cost_usd"] = round(float(usage["cost_usd"]), 6)
        ci = compute_bootstrap_ci(
            result,
            iterations=bootstrap_iterations,
            confidence=bootstrap_confidence,
            seed=bootstrap_seed,
        )
        if ci is not None:
            row["overall_score_ci_low"] = round(ci["low"], 6)
            row["overall_score_ci_high"] = round(ci["high"], 6)
            row["overall_score_ci_method"] = ci["method"]
            row["overall_score_ci_confidence"] = ci["confidence"]
            row["overall_score_ci_iterations"] = ci["iterations"]
        rows.append(row)

    _require_same_versions(rows)
    _require_same_judges(rows)
    rows.sort(key=lambda item: item["overall_score"], reverse=True)
    main = [
        row for row in rows if row["model_type"] != "api" and row["backend"] != "openai-compatible"
    ]
    reference = [
        row for row in rows if row["model_type"] == "api" or row["backend"] == "openai-compatible"
    ]
    return {"generated_at": utc_now(), "main": main, "reference": reference}


def is_mock(result: dict[str, Any]) -> bool:
    """A smoke test: made-up answers, or real answers scored by the made-up judge."""

    judges = (result.get("judges") or {}).values()
    return result["backend"] == "mock" or any(judge.get("backend") == "mock" for judge in judges)


def comparable_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same results, with the runs of each split scored on the same questions.

    A question that was reworded after some of the runs is left out for every run of that
    split: the older answers do not count any more, so nothing is left to compare the newer
    ones with. Results saved without samples keep the scores they have.
    """

    reworded: dict[str | None, set[str]] = defaultdict(set)
    for result in results:
        answers = result.get("outdated_samples") or []
        reworded[result_split(result)].update(sample["id"] for sample in answers)
    comparable = []
    for result in results:
        left_out = reworded[result_split(result)]
        samples = [s for s in result.get("samples") or [] if s.get("id") not in left_out]
        if left_out and samples:
            task_scores, overall = summarize_scores(samples)
            scores = {"samples": samples, "task_scores": task_scores, "overall_score": overall}
            comparable.append({**result, **scores})
        else:
            comparable.append(result)
    return comparable


def _require_same_versions(rows: list[dict[str, Any]]) -> None:
    def versions(row: dict[str, Any]) -> tuple[int, list[int]]:
        return row["scoring_version"], [int(part) for part in row["dataset_version"].split(".")]

    newest = max(rows, key=versions, default=None)
    outdated = [row["artifact"] for row in rows if newest and versions(row) != versions(newest)]
    if newest and outdated:
        raise ValueError(
            f"{len(outdated)} result(s) have scores older than scoring version "
            f"{newest['scoring_version']} and dataset version {newest['dataset_version']}, and "
            f"cannot be ranked with the rest (first: {outdated[0]}); update them with "
            "`persian-eval rescore <files> --in-place`"
        )


def _require_same_judges(rows: list[dict[str, Any]]) -> None:
    panels: dict[str | None, set[str]] = defaultdict(set)
    for row in rows:
        if row.get("judges"):
            panels[row["split"]].add(row["judges"])
    mixed = sorted(str(split) for split, seen in panels.items() if len(seen) > 1)
    if mixed:
        raise ValueError(
            f"runs of the {mixed[0]} split were scored by different judges and cannot be ranked "
            "together; run `persian-eval judge` on all of them with one panel"
        )


def result_split(result: dict[str, Any]) -> str | None:
    """The split a result was run on, read from its single dataset path, if any."""

    data = result.get("run_config", {}).get("data")
    if not isinstance(data, list) or len(data) != 1:
        return None
    # Windows treats a POSIX path like //data/file.jsonl as a UNC share root.
    path = str(data[0])
    name = PureWindowsPath(path).name or PurePosixPath(path).name
    match = re.fullmatch(r"persian_eval_v1\.(\w+)\.jsonl", name)
    return match.group(1) if match else None


def compute_bootstrap_ci(
    result: dict[str, Any],
    *,
    iterations: int,
    confidence: float,
    seed: int,
) -> dict[str, Any] | None:
    """Return a non-parametric bootstrap CI on the macro-averaged overall score.

    Uses sample-level scores when present (preferred), and falls back to a
    track-level normal-approximation CI built from per-track means and
    sample counts. Returns None when neither path is available.
    """

    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence must lie in (0, 1)")
    if iterations <= 0:
        raise ValueError("iterations must be positive")

    samples = result.get("samples")
    track_scores: dict[str, list[float]] = defaultdict(list)
    if isinstance(samples, list) and samples:
        for sample in samples:
            if not isinstance(sample, dict):
                continue
            track = sample.get("track")
            score = sample.get("score")
            if isinstance(track, str) and isinstance(score, (int, float)):
                track_scores[track].append(float(score))

    alpha = (1.0 - confidence) / 2.0
    if track_scores and all(track_scores.values()):
        rng = random.Random(seed)
        track_arrays: dict[str, list[float]] = {
            track: list(scores) for track, scores in track_scores.items()
        }
        overalls: list[float] = []
        for _ in range(iterations):
            track_means: list[float] = []
            for scores in track_arrays.values():
                n = len(scores)
                resampled = (rng.choice(scores) for _ in range(n))
                total = 0.0
                for value in resampled:
                    total += value
                track_means.append(total / n)
            overalls.append(sum(track_means) / len(track_means))
        overalls.sort()
        low = overalls[max(0, math.floor(alpha * len(overalls)) - 1)]
        high = overalls[min(len(overalls) - 1, math.ceil((1 - alpha) * len(overalls)) - 1)]
        return {
            "low": low,
            "high": high,
            "method": "bootstrap_sample",
            "confidence": confidence,
            "iterations": iterations,
        }

    return _normal_approx_ci(result, alpha=alpha, confidence=confidence)


def _normal_approx_ci(
    result: dict[str, Any],
    *,
    alpha: float,
    confidence: float,
) -> dict[str, Any] | None:
    z = _z_for_alpha(alpha)
    task_scores = result.get("task_scores") or {}
    if not isinstance(task_scores, dict) or not task_scores:
        return None
    variances: list[float] = []
    for score_data in task_scores.values():
        if not isinstance(score_data, dict):
            return None
        score = score_data.get("score")
        n = score_data.get("n")
        if not isinstance(score, (int, float)) or not isinstance(n, int) or n <= 0:
            return None
        # Bernoulli-like variance for a per-track mean of 0/1 sample scores;
        # an upper bound for f1/instruction means in [0, 1].
        p = max(0.0, min(1.0, float(score)))
        variances.append(p * (1.0 - p) / n)
    if not variances:
        return None
    track_count = len(variances)
    overall_variance = sum(variances) / (track_count * track_count)
    if overall_variance <= 0:
        return None
    margin = z * math.sqrt(overall_variance)
    overall = float(result.get("overall_score", 0.0))
    return {
        "low": max(0.0, overall - margin),
        "high": min(1.0, overall + margin),
        "method": "normal_approx",
        "confidence": confidence,
        "iterations": 0,
    }


def _z_for_alpha(alpha: float) -> float:
    # Inverse standard normal CDF lookup for common confidence levels,
    # avoiding a SciPy dependency. Falls back to an Acklam-style
    # rational approximation for arbitrary alphas.
    table = {
        0.025: 1.959963984540054,  # 95%
        0.05: 1.6448536269514722,  # 90%
        0.005: 2.5758293035489,  # 99%
    }
    if alpha in table:
        return table[alpha]
    return _inverse_normal_cdf(1 - alpha)


def _inverse_normal_cdf(p: float) -> float:
    # Acklam's algorithm; accurate to ~1e-9 for p in (0, 1).
    if not 0.0 < p < 1.0:
        raise ValueError("p must lie in (0, 1)")
    a = [
        -3.969683028665376e1,
        2.209460984245205e2,
        -2.759285104469687e2,
        1.383577518672690e2,
        -3.066479806614716e1,
        2.506628277459239,
    ]
    b = [
        -5.447609879822406e1,
        1.615858368580409e2,
        -1.556989798598866e2,
        6.680131188771972e1,
        -1.328068155288572e1,
    ]
    c = [
        -7.784894002430293e-3,
        -3.223964580411365e-1,
        -2.400758277161838,
        -2.549732539343734,
        4.374664141464968,
        2.938163982698783,
    ]
    d = [
        7.784695709041462e-3,
        3.224671290700398e-1,
        2.445134137142996,
        3.754408661907416,
    ]
    plow = 0.02425
    phigh = 1 - plow
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1
        )
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return ((((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q) / (
            ((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1
        )
    q = math.sqrt(-2 * math.log(1 - p))
    return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
        (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1
    )


def write_leaderboard(path: str | Path, leaderboard: dict[str, Any]) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(leaderboard, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def write_csv(path: str | Path, leaderboard: dict[str, Any]) -> None:
    rows = []
    for table_name in ("main", "reference"):
        for row in leaderboard.get(table_name, []):
            rows.append({"table": table_name, **row})

    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = (
        sorted({key for row in rows for key in row})
        if rows
        else ["table", "model_id", "overall_score"]
    )
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
