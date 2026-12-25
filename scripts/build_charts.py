#!/usr/bin/env python3
"""Draw the report's charts from results/ and leaderboard/leaderboard.json.

Writes two PNGs to docs/charts/:
  overall_hard.png    every run on the hard split, with its 95% bootstrap interval
  track_heatmap.png   run x track on the hard split

Titles say what is drawn, not what follows from it: the scores can change.
Requires matplotlib (`pip install -e ".[viz]"`).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
from build_tables import counted, label, load_results

ROOT = Path(__file__).resolve().parents[1]
CHARTS = ROOT / "docs" / "charts"
LEADERBOARD = ROOT / "leaderboard" / "leaderboard.json"

INK, MUTED, GRID = "#191919", "#666666", "#e4e4e0"
VENDORS = {"Claude": "#f47230", "GPT": "#257de0"}
TRACKS = ["hard_culture", "hard_instruction", "hard_math", "hard_reading", "hard_reasoning"]


def vendor(run: str) -> str:
    return "Claude" if run.startswith("claude") else "GPT"


def new_axes(width: float, height: float, title: str) -> tuple[Any, Any]:
    fig, ax = plt.subplots(figsize=(width, height))
    # Over the whole figure, not the axes: the run names on the left are wide. A fixed distance
    # from the top edge, so that a tall chart keeps its title clear of the column names.
    top = 1 - 0.12 / height
    fig.suptitle(title, x=0.02, y=top, ha="left", va="top", fontsize=12, fontweight="bold", color=INK)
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
    title = f"hard split, {hard[0]['items']} questions: overall score with 95% bootstrap interval"
    fig, ax = new_axes(9, 0.36 * len(hard) + 1.7, title)
    low = min(row["overall_score_ci_low"] for row in hard)
    for y, row in enumerate(hard):
        run = row["run"].removesuffix(".hard")
        color = VENDORS[vendor(run)]
        ax.plot([row["overall_score_ci_low"], row["overall_score_ci_high"]], [y, y], color=color, lw=2, alpha=0.45)
        ax.scatter(row["overall_score"], y, color=color, s=60, zorder=3)
        ax.text(1.01, y, f"{row['overall_score']:.3f}", va="center", fontsize=9.5, color=INK)
    ax.set_yticks(range(len(hard)), [label(row["run"].removesuffix(".hard")) for row in hard])
    start = int(low * 20) / 20  # The next 0.05 below the lowest interval.
    ax.set_xlim(start, 1.006)
    ax.grid(axis="x", color=GRID)
    ax.set_xlabel(f"Overall score (the axis starts at {start:.2f})", color=MUTED)
    vendor_legend(ax, loc="upper left")
    save(fig, "overall_hard.png")


def track_heatmap(results: dict[str, dict[str, Any]]) -> None:
    runs = sorted(
        (run for run in results if "hard" in results[run]),
        key=lambda run: -results[run]["hard"]["overall_score"],
    )
    scores = [[results[run]["hard"]["task_scores"][t]["score"] for t in TRACKS] for run in runs]
    title = f"hard split, {counted(results[runs[0]]['hard'])} questions: score per track, sorted by overall score"
    fig, ax = new_axes(8, 0.36 * len(runs) + 1.6, title)
    ax.imshow(scores, cmap="Blues", vmin=0.55, vmax=1.0, aspect="auto")
    ax.set_xticks(range(len(TRACKS)), [track.removeprefix("hard_") for track in TRACKS])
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


def main() -> int:
    CHARTS.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = "DejaVu Sans"
    board = json.loads(LEADERBOARD.read_text(encoding="utf-8"))
    results = load_results()
    overall_hard({row["run"]: row for row in board["main"] + board["reference"]})
    track_heatmap(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
