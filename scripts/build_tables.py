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
# claude-opus-5.6-high -> family, version, setting. Claude 4.x names (claude-opus-4-7) do not match.
CLAUDE5_RE = re.compile(r"claude-(fable|opus|sonnet|haiku)-(5(?:\.\d+)?)-(.+)")
FAMILIES = ["fable", "opus", "sonnet", "haiku"]
EFFORTS = ["no-thinking", "low", "medium", "high", "xhigh", "max"]

Results = dict[str, dict[str, dict[str, Any]]]  # run -> split -> result file


def load_results() -> Results:
    published = {}
    for path in sorted((ROOT / "results").glob("*.json")):
        result = json.loads(path.read_text(encoding="utf-8"))
        run, _, split = path.stem.rpartition(".")
        # Checklist answers have no score until `persian-eval judge` has put them to the panel.
        if result["backend"] != "mock" and run and not result.get("unjudged"):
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

    if match := CLAUDE5_RE.fullmatch(run):
        return f"claude-{match[1]}-{match[2]} · {match[3].replace('-', ' ')}"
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


def table_claude_5_tokens(results: Results) -> str:
    """Every Claude 5.x setting over the four older splits, with cost and output tokens.

    Ordered by family, newest version first, then by how much the setting thinks.
    """

    found = []
    for run, splits in results.items():
        match = CLAUDE5_RE.fullmatch(run)
        if match and match[3] in EFFORTS and all(split in splits for split in SPLITS):
            family, version, effort = match.groups()
            order = (FAMILIES.index(family), -float(version), EFFORTS.index(effort))
            found.append((order, f"{family.title()} {version} · {effort.replace('-', ' ')}", splits))
    header, rows = [], []
    for _, name, splits in sorted(found, key=lambda item: item[0]):
        usage = [splits[split]["usage"] for split in SPLITS]
        per_item = sum(u["completion_tokens"] for u in usage) / sum(u["calls"] for u in usage)
        scores = [splits[split]["overall_score"] for split in SPLITS]
        cost = f"{sum(item['cost_usd'] for item in usage):.2f}"
        rows.append([name, *scores, older_mean(splits), cost, f"{per_item:.0f}"])
        names = (f"{split} ({counted(splits[split])})" for split in SPLITS)
        header = ["Setting", *names, "mean", "cost (USD)", "output tokens / item"]
    return render(header, ["---"] + [":---:"] * 5 + ["---:", "---:"], rows)


def older_mean(splits: dict[str, dict[str, Any]]) -> float | None:
    """The mean score of the four older splits, or None for a run that lacks one of them."""

    if any(split not in splits for split in SPLITS):
        return None
    return sum(splits[split]["overall_score"] for split in SPLITS) / len(SPLITS)


def cost_per_thousand(splits: dict[str, dict[str, Any]]) -> float | None:
    """What 1,000 answers to the four older splits cost, in USD at the price that was paid."""

    if any(split not in splits for split in SPLITS):
        return None
    usage = [splits[split]["usage"] for split in SPLITS]
    return 1000 * sum(item["cost_usd"] for item in usage) / sum(item["calls"] for item in usage)


def levels_table(headings: tuple[str, str, str, str], *, persian: bool = False) -> Callable[[Results], str]:
    """Claude 5.x models by thinking level, one row per model for each of three measures.

    Read along a row: does more thinking raise the score, and what does it cost? Nothing is
    in bold, because most differences in a row are smaller than the noise of a single run.
    """

    def table(results: Results) -> str:
        models: dict[tuple[int, float, str], dict[str, dict[str, dict[str, Any]]]] = {}
        for run, splits in results.items():
            match = CLAUDE5_RE.fullmatch(run)
            if match and match[3] in EFFORTS:
                family, version, effort = match.groups()
                key = (FAMILIES.index(family), -float(version), f"{family.title()} {version}")
                models.setdefault(key, {})[effort] = splits
        everyday = next(s["kucheh"] for by_level in models.values() for s in by_level.values() if "kucheh" in s)
        model, older, kucheh, cost = headings
        measures: list[tuple[str, Callable[[dict[str, dict[str, Any]]], float | None], int]] = [
            (older, older_mean, 3),
            (kucheh.format(n=counted(everyday)), lambda s: s["kucheh"]["overall_score"] if "kucheh" in s else None, 3),
            (cost, cost_per_thousand, 2),
        ]
        names = [effort.replace("-", " ") for effort in EFFORTS]
        if persian:
            names[0] = "بدون فکر"
        lines = ["| " + " | ".join([model, *names]) + " |", "|---|" + ":---:|" * len(EFFORTS)]
        for title, measure, decimals in measures:
            title = title.translate(PERSIAN_DIGITS) if persian else title
            lines.append(f"| **{title}** |" + " |" * len(EFFORTS))
            for key in sorted(models):
                values = [measure(models[key].get(effort, {})) for effort in EFFORTS]
                if any(value is not None for value in values):
                    cells = ["–" if value is None else f"{value:.{decimals}f}" for value in values]
                    if persian:
                        cells = [cell.translate(PERSIAN_DIGITS) for cell in cells]
                    lines.append("| " + " | ".join([key[2], *cells]) + " |")
        return "\n".join(lines) + "\n"

    return table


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


def table_models(results: Results) -> str:
    """One row per model over both older splits: how many settings ran, and the range they span."""

    models: dict[str, list[tuple[float, float]]] = {}
    header: list[str] = []
    for run, splits in results.items():
        if "public_eval" not in splits or "hard" not in splits:
            continue
        match = CLAUDE5_RE.fullmatch(run)
        model = f"claude-{match[1]}-{match[2]}" if match else re.sub(r"-thinking(-\w+)?$", "", run)
        both = [splits["public_eval"], splits["hard"]]
        models.setdefault(model, []).append((both[0]["overall_score"], both[1]["overall_score"]))
        names = (f"{name} ({counted(result)})" for name, result in zip(("public_eval", "hard"), both))
        header = ["Model", "settings", *names, "combined"]

    def span(values: list[float]) -> str:
        low, high = f"{min(values):.3f}", f"{max(values):.3f}"
        return low if low == high else f"{low} to {high}"

    rows = []
    for model, scores in models.items():
        combined = [(public + hard) / 2 for public, hard in scores]
        order = (-round(max(combined), 3), -round(min(combined), 3), model)
        cells = [model, len(scores), span([s[0] for s in scores]), span([s[1] for s in scores]), span(combined)]
        rows.append((order, cells))
    return render(header, ["---", ":---:", ":---:", ":---:", ":---:"], [cells for _, cells in sorted(rows)])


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
    "claude-5-tokens": table_claude_5_tokens,
    "levels": levels_table(
        (
            "Model",
            "Mean score, four older splits",
            "Score, everyday questions (`kucheh`, {n})",
            "Cost of 1,000 answers, older splits (USD, batch price)",
        )
    ),
    "levels-fa": levels_table(
        (
            "مدل",
            "میانگین نمره‌ی چهار split قدیمی‌تر",
            "نمره‌ی سوال‌های روزمره («کوچه»، {n} سوال)",
            "هزینه‌ی هزار جواب در splitهای قدیمی‌تر (دلار، قیمت Batch)",
        ),
        persian=True,
    ),
    "all-models": table_all_models,
    "models": table_models,
    **{f"tracks-{split}": tracks_table(split) for split in [*SPLITS, "kucheh"]},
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
