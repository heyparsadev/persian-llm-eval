"""Result schema helpers."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ResultError(ValueError):
    """Raised when a result artifact does not match the v1 schema."""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def summarize_scores(
    samples: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], float]:
    """Mean score per track, and their unweighted mean as the overall score.

    An answer that still waits for its judges (score None) is left out.
    """

    by_track: dict[str, list[float]] = defaultdict(list)
    for sample in samples:
        if sample["score"] is not None:
            by_track[sample["track"]].append(sample["score"])
    task_scores = {
        track: {"score": sum(scores) / len(scores), "n": len(scores)}
        for track, scores in sorted(by_track.items())
    }
    if not task_scores:
        return {}, 0.0
    return task_scores, sum(item["score"] for item in task_scores.values()) / len(task_scores)


def count_unjudged(samples: list[dict[str, Any]]) -> int:
    """How many answers to checklist items have no score yet (see ``persian-eval judge``)."""

    return sum(1 for sample in samples if sample.get("score") is None)


def validate_result(data: dict[str, Any]) -> None:
    required = [
        "model_id",
        "model_type",
        "revision",
        "backend",
        "task_scores",
        "overall_score",
        "run_config",
        "timestamp",
    ]
    missing = [key for key in required if key not in data]
    if missing:
        raise ResultError(f"missing required field(s): {', '.join(missing)}")
    if not isinstance(data["model_id"], str) or not data["model_id"]:
        raise ResultError("model_id must be a non-empty string")
    if data["model_type"] not in {"open-weight", "open-source", "api", "mock", "other"}:
        raise ResultError("model_type must be open-weight, open-source, api, mock, or other")
    if not isinstance(data["backend"], str) or not data["backend"]:
        raise ResultError("backend must be a non-empty string")
    if not isinstance(data["task_scores"], dict):
        raise ResultError("task_scores must be a non-empty object")
    if not isinstance(data["overall_score"], (int, float)):
        raise ResultError("overall_score must be numeric")
    if not isinstance(data["run_config"], dict):
        raise ResultError("run_config must be an object")
    _validate_versions(data)
    _validate_task_scores(data)


def _validate_task_scores(data: dict[str, Any]) -> None:
    unjudged = data.get("unjudged", 0)
    if not isinstance(unjudged, int) or isinstance(unjudged, bool) or unjudged < 0:
        raise ResultError("unjudged must be a non-negative integer")
    # Only a run whose answers all wait for their judges has no track score yet.
    if not (data["task_scores"] or unjudged):
        raise ResultError("task_scores must be a non-empty object")
    for track, score_data in data["task_scores"].items():
        if not isinstance(score_data, dict):
            raise ResultError(f"task_scores.{track} must be an object")
        if "score" not in score_data or "n" not in score_data:
            raise ResultError(f"task_scores.{track} requires score and n")
        if not isinstance(score_data["score"], (int, float)):
            raise ResultError(f"task_scores.{track}.score must be numeric")
        if not isinstance(score_data["n"], int) or score_data["n"] < 0:
            raise ResultError(f"task_scores.{track}.n must be a non-negative integer")


def _validate_versions(data: dict[str, Any]) -> None:
    # Both are optional: results written before the fields existed used versions 1 and 1.1.
    version = data.get("scoring_version", 1)
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ResultError("scoring_version must be a positive integer")
    if not re.fullmatch(r"\d+(\.\d+)*", str(data.get("dataset_version", "1.1"))):
        raise ResultError("dataset_version must look like 1.2")


def load_result(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    validate_result(data)
    return data


def write_result(path: str | Path, data: dict[str, Any]) -> None:
    validate_result(data)
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
