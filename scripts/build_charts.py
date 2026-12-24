#!/usr/bin/env python3
"""Draw the report's charts from results/ and leaderboard/leaderboard.json.

Writes four PNGs to docs/charts/:
  overall_hard.png    every run on the hard split, with its 95% bootstrap interval
  track_heatmap.png   run x track on the hard split
  opus_thinking.png   Opus 4.7 at four thinking levels on the hard split
  public_vs_hard.png  best run per model, public_eval against hard

Titles say what is drawn, not what follows from it: the scores can change.
Requires matplotlib (`pip install -e ".[viz]"`).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
from build_tables import label, load_results

ROOT = Path(__file__).resolve().parents[1]
CHARTS = ROOT / "docs" / "charts"
LEADERBOARD = ROOT / "leaderboard" / "leaderboard.json"

INK, MUTED, GRID = "#191919", "#666666", "#e4e4e0"
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
VENDORS = {"Claude": ORANGE, "GPT": BLUE}
TRACKS = {
    "hard_culture": ("Culture", AQUA),
    "hard_instruction": ("Instruction", ORANGE),
    "hard_math": ("Math", BLUE),
    "hard_reading": ("Reading", YELLOW),
    "hard_reasoning": ("Reasoning", MAGENTA),
}


def vendor(run: str) -> str:
    return "Claude" if run.startswith("claude") else "GPT"


def new_axes(width: float, height: float, title: str) -> tuple[Any, Any]:
    fig, ax = plt.subplots(figsize=(width, height))
    ax.set_title(title, fontsize=12, loc="left", color=INK, pad=14)
    ax.spines[["top", "right", "left", "bottom"]].set_visible(False)
    ax.tick_params(length=0, colors=INK)
    ax.set_axisbelow(True)
    return fig, ax


def vendor_legend(ax: Any, **where: Any) -> None:
    for name, color in VENDORS.items():
        ax.scatter([], [], color=color, s=60, label=name)
    ax.legend(frameon=False, fontsize=10, labelcolor=INK, **where)


def save(fig: Any, name: str) -> None:
    fig.tight_layout()
    fig.savefig(CHARTS / name, dpi=150)
    plt.close(fig)
    print(f"wrote docs/charts/{name}")


def overall_hard(rows: dict[str, dict[str, Any]]) -> None:
    """Dots with intervals: bars would need a zero baseline and would hide the overlap."""

    hard = sorted((r for r in rows.values() if r["split"] == "hard"), key=lambda r: r["overall_score"])
    fig, ax = new_axes(9, 0.36 * len(hard) + 1.5, "hard split: overall score with 95% bootstrap interval")
    for y, row in enumerate(hard):
        run = row["run"].removesuffix(".hard")
        color = VENDORS[vendor(run)]
        ax.plot([row["overall_score_ci_low"], row["overall_score_ci_high"]], [y, y], color=color, lw=2, alpha=0.45)
        ax.scatter(row["overall_score"], y, color=color, s=60, zorder=3)
        ax.text(1.005, y, f"{row['overall_score']:.3f}", va="center", fontsize=9.5, color=INK)
    ax.set_yticks(range(len(hard)), [label(row["run"].removesuffix(".hard")) for row in hard])
    ax.set_xlim(0.76, 1.0)
    ax.grid(axis="x", color=GRID)
    ax.set_xlabel("Overall score (the axis starts at 0.76)", color=MUTED)
    vendor_legend(ax, loc="lower right")
    save(fig, "overall_hard.png")


def track_heatmap(results: dict[str, dict[str, Any]]) -> None:
    runs = sorted(
        (run for run in results if "hard" in results[run]),
        key=lambda run: -results[run]["hard"]["overall_score"],
    )
    scores = [[results[run]["hard"]["task_scores"][t]["score"] for t in TRACKS] for run in runs]
    fig, ax = new_axes(8, 0.36 * len(runs) + 1.4, "hard split: score per track, sorted by overall score")
    ax.imshow(scores, cmap="Blues", vmin=0.55, vmax=1.0, aspect="auto")
    ax.set_xticks(range(len(TRACKS)), [name for name, _ in TRACKS.values()])
    ax.xaxis.tick_top()
    ax.set_yticks(range(len(runs)), [label(run) for run in runs])
    for y, row in enumerate(scores):
        for x, score in enumerate(row):
            ax.text(x, y, f"{score:.2f}", ha="center", va="center", fontsize=9, color="white" if score > 0.82 else INK)
    # A thin gap in the background colour keeps neighbouring cells apart.
    ax.set_xticks([x - 0.5 for x in range(1, len(TRACKS))], minor=True)
    ax.set_yticks([y - 0.5 for y in range(1, len(runs))], minor=True)
    ax.grid(which="minor", color="white", lw=2)
    ax.tick_params(which="minor", length=0)
    save(fig, "track_heatmap.png")


def opus_thinking(results: dict[str, dict[str, Any]]) -> None:
    runs = {
        "no thinking": "claude-opus-4-7",
        "low": "claude-opus-4-7-thinking",
        "medium": "claude-opus-4-7-thinking-medium",
        "high": "claude-opus-4-7-thinking-high",
    }
    hard = [results[run]["hard"] for run in runs.values()]
    fig, ax = new_axes(8.5, 5, "Claude Opus 4.7 on the hard split, by thinking effort")
    for track, (name, color) in TRACKS.items():
        ax.plot(list(runs), [r["task_scores"][track]["score"] for r in hard], color=color, lw=2, marker="o", ms=7, label=name)
    overall = [r["overall_score"] for r in hard]
    ax.plot(list(runs), overall, color=INK, lw=3, marker="o", ms=8, label="Overall", zorder=5)
    for x, score in enumerate(overall):
        ax.annotate(f"{score:.3f}", (x, score), (0, -17), textcoords="offset points", ha="center", fontsize=10, color=INK)
    ax.set_ylim(0.6, 1.02)
    ax.grid(axis="y", color=GRID)
    ax.set_ylabel("Score (the axis starts at 0.6)", color=MUTED)
    ax.legend(frameon=False, fontsize=9.5, labelcolor=INK, ncol=6, loc="lower center", bbox_to_anchor=(0.5, -0.2))
    save(fig, "opus_thinking.png")


def public_vs_hard(results: dict[str, dict[str, Any]]) -> None:
    best: dict[str, tuple[float, float]] = {}
    for run, splits in results.items():
        if "public_eval" in splits and "hard" in splits:
            model = re.sub(r"(-thinking.*|(?<=5\.5)-(low|medium|high|max|no-thinking))$", "", run)
            point = (splits["public_eval"]["overall_score"], splits["hard"]["overall_score"])
            best[model] = max(best.get(model, (0.0, 0.0)), point, key=sum)
    fig, ax = new_axes(8, 6.4, "Best run of each model: public_eval against hard")
    ax.plot([0.8, 1.0], [0.8, 1.0], color=MUTED, lw=1, ls="--")
    ax.text(
        0.905, 0.9075, "equal scores", fontsize=9, color=MUTED,
        rotation=45, rotation_mode="anchor", transform_rotates_text=True,
    )
    # Offsets keep the labels of the crowded corner apart.
    nudge = {
        "claude-opus-4-7": (-9, 6, "right"),
        "gpt-5": (9, 6, "left"),
        "gpt-5-mini": (-9, -4, "right"),
        "claude-sonnet-4-6": (9, -11, "left"),
    }
    for model, (x, y) in best.items():
        dx, dy, side = nudge.get(model, (9, -4, "left"))
        ax.scatter(x, y, color=VENDORS[vendor(model)], s=80, zorder=3, edgecolors="white", linewidths=1.5)
        ax.annotate(model, (x, y), (dx, dy), textcoords="offset points", ha=side, fontsize=10, color=INK)
    ax.set_xlim(0.89, 1.0)
    ax.set_ylim(0.81, 0.95)
    ax.grid(color=GRID)
    ax.set_xlabel("public_eval", color=MUTED)
    ax.set_ylabel("hard", color=MUTED)
    vendor_legend(ax, loc="upper left")
    save(fig, "public_vs_hard.png")


def main() -> int:
    CHARTS.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["axes.titleweight"] = "bold"
    board = json.loads(LEADERBOARD.read_text(encoding="utf-8"))
    results = load_results()
    overall_hard({row["run"]: row for row in board["main"] + board["reference"]})
    track_heatmap(results)
    opus_thinking(results)
    public_vs_hard(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
