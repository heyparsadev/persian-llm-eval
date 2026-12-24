#!/usr/bin/env python3
"""Fill the result tables in the docs from results/*.json.

A table sits between `<!-- table:NAME -->` and `<!-- /table -->`. Edit the text
around it by hand, never the numbers inside it. The number after a column name is
how many questions the column counts: runs of a split are compared on the questions
that all of them answered in the current wording.

    python scripts/build_tables.py           # rewrite the tables
    python scripts/build_tables.py --check   # fail if one is out of date (CI)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from persian_eval.leaderboard import comparable_results  # noqa: E402

DOCS = ["README.md", "README_FA.md", "docs/BENCHMARK_REPORT.md"]
TABLE_RE = re.compile(r"(<!-- table:([\w.-]+) -->\n).*?(<!-- /table -->)", re.DOTALL)
SPLITS = ["practical", "challenge", "hard", "public_eval"]
PERSIAN_DIGITS = str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫")

Results = dict[str, dict[str, dict[str, Any]]]  # run -> split -> result file


def load_results() -> Results:
    published = {}
    for path in sorted((ROOT / "results").glob("*.json")):
        result = json.loads(path.read_text(encoding="utf-8"))
        run, _, split = path.stem.rpartition(".")
        if result["backend"] != "mock" and run:
            published[run, split] = result
    results: Results = {}
    for (run, split), result in zip(published, comparable_results(list(published.values()))):
        results.setdefault(run, {})[split] = result
    return results


def counted(result: dict[str, Any], track: str | None = None) -> int:
    """How many questions a result, or one of its tracks, is scored on."""

    return sum(scores["n"] for name, scores in result["task_scores"].items() if track in {None, name})


def label(run: str) -> str:
    """claude-opus-5.5-low -> claude-opus-5.5 · low; gpt-5-thinking-medium -> gpt-5 + thinking (medium)."""

    if match := re.fullmatch(r"(claude-[a-z]+-5\.5)-(.+)", run):
        return f"{match[1]} · {match[2].replace('-', ' ')}"
    if match := re.fullmatch(r"(.+?)-thinking(?:-(\w+))?", run):
        # The first Opus 4.7 thinking run used low effort and has no suffix.
        return f"{match[1]} + thinking ({match[2] or 'low'})"
    return run


def render(header: list[str], align: list[str], rows: list[list[Any]]) -> str:
    """A Markdown table; floats get three decimals and the best of each column is bold."""

    top = {
        column: max(row[column] for row in rows if isinstance(row[column], float))
        for column in range(len(header))
        if any(isinstance(row[column], float) for row in rows)
    }
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join(align) + "|"]
    for row in rows:
        cells = []
        for column, value in enumerate(row):
            text = f"{value:.3f}" if isinstance(value, float) else str(value)
            is_best = isinstance(value, float) and value == top[column]
            cells.append(f"**{text}**" if is_best else text)
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def claude_55(results: Results, *, tokens: bool = False) -> tuple[list[str], list[list[Any]]]:
    """Every Claude 5.5 setting over the four splits, with cost and optional output tokens."""

    header, rows = [], []
    for model in ("opus", "sonnet"):
        for effort in ("no-thinking", "low", "medium", "high", "max"):
            splits = results.get(f"claude-{model}-5.5-{effort}", {})
            if not all(split in splits for split in SPLITS):
                continue
            scores = [splits[split]["overall_score"] for split in SPLITS]
            usage = [splits[split]["usage"] for split in SPLITS]
            row = [f"{model.title()} 5.5 · {effort.replace('-', ' ')}", *scores, sum(scores) / 4]
            row.append(f"{sum(item['cost_usd'] for item in usage):.2f}")
            if tokens:
                per_item = sum(u["completion_tokens"] for u in usage) / sum(u["calls"] for u in usage)
                row.append(f"{per_item:.0f}")
            rows.append(row)
            header = ["Setting", *(f"{split} ({counted(splits[split])})" for split in SPLITS), "mean"]
            header += ["cost (USD)"] + (["output tokens / item"] if tokens else [])
    return header, rows


def table_claude_55(results: Results) -> str:
    header, rows = claude_55(results)
    return render(header, ["---"] + [":---:"] * 5 + ["---:"], rows)


def table_claude_55_tokens(results: Results) -> str:
    header, rows = claude_55(results, tokens=True)
    return render(header, ["---"] + [":---:"] * 5 + ["---:", "---:"], rows)


def table_claude_55_fa(results: Results) -> str:
    english, rows = claude_55(results)
    counts = [name.partition(" ")[2] for name in english[1:5]]
    names = [f"{name} {n}" for name, n in zip(["کاربردی", "چالشی", "سخت", "عمومی"], counts)]
    header = ["تنظیم", *names, "میانگین", "هزینه (دلار)"]
    table = render(header, ["---"] + [":---:"] * 5 + ["---:"], [["", *row[1:]] for row in rows])
    lines = table.translate(PERSIAN_DIGITS).splitlines()
    for index, row in enumerate(rows, start=2):  # Model names keep their Latin digits.
        name = row[0].replace("no thinking", "بدون فکر")
        lines[index] = lines[index].replace("|  |", f"| {name} |", 1)
    return "\n".join(lines) + "\n"


def table_all_models(results: Results) -> str:
    """Runs that cover both older splits, ranked by the mean of the two; equal scores share a rank."""

    rows, header = [], []
    for run, splits in results.items():
        if "public_eval" in splits and "hard" in splits:
            both = [splits["public_eval"], splits["hard"]]
            public, hard = (result["overall_score"] for result in both)
            rows.append([label(run), public, hard, (public + hard) / 2])
            names = (f"{name} ({counted(result)})" for name, result in zip(("public_eval", "hard"), both))
            header = ["Rank", "Run", *names, "combined"]
    rows.sort(key=lambda row: (-round(row[3], 3), row[0]))
    shown = [round(row[3], 3) for row in rows]
    ranked = [[shown.index(score) + 1, *row] for score, row in zip(shown, rows)]
    return render(header, [":---:", "---", ":---:", ":---:", ":---:"], ranked)


def tracks_table(split: str) -> Callable[[Results], str]:
    def table(results: Results) -> str:
        runs = [(run, splits[split]) for run, splits in results.items() if split in splits]
        runs.sort(key=lambda item: -item[1]["overall_score"])
        tracks = sorted(runs[0][1]["task_scores"])
        rows = [
            [label(run), *(float(result["task_scores"][t]["score"]) for t in tracks), result["overall_score"]]
            for run, result in runs
        ]
        names = (f"{track.removeprefix(f'{split}_')} ({counted(runs[0][1], track)})" for track in tracks)
        header = ["Run", *names, "overall"]
        return render(header, ["---"] + [":---:"] * (len(tracks) + 1), rows)

    return table


TABLES: dict[str, Callable[[Results], str]] = {
    "claude-5.5": table_claude_55,
    "claude-5.5-tokens": table_claude_55_tokens,
    "claude-5.5-fa": table_claude_55_fa,
    "all-models": table_all_models,
    **{f"tracks-{split}": tracks_table(split) for split in SPLITS},
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="fail if a table is out of date")
    args = parser.parse_args(argv)
    results = load_results()
    outdated = []
    for name in DOCS:
        path = ROOT / name
        text = path.read_text(encoding="utf-8")
        filled = TABLE_RE.sub(lambda m: m[1] + TABLES[m[2]](results) + m[3], text)
        if filled == text:
            continue
        outdated.append(name)
        if not args.check:
            path.write_text(filled, encoding="utf-8")
            print(f"updated the tables in {name}")
    if args.check and outdated:
        print(
            f"out of date: {', '.join(outdated)}; run python scripts/build_tables.py",
            file=sys.stderr,
        )
        return 1
    if not outdated:
        print("all tables are up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
