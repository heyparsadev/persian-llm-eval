#!/usr/bin/env python3
"""Render a leaderboard JSON as one static HTML page."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "leaderboard" / "leaderboard.json"
OUTPUT = ROOT / "leaderboard" / "index.html"


def fmt_score(value: object) -> str:
    try:
        return f"{float(value) * 100:.1f}"
    except (TypeError, ValueError):
        return ""


def render_table(rows: list[dict[str, object]]) -> str:
    if not rows:
        return "<p class=\"empty\">هنوز نتیجه‌ای ثبت نشده است.</p>"

    track_keys = sorted({
        key for row in rows for key in row if key.endswith("_score") and key != "overall_score"
    })
    headers = ["Run", "Type", "Items", "Overall"] + [key.replace("_score", "") for key in track_keys]
    body = []
    for row in rows:
        cells = [
            html.escape(str(row.get("run") or row.get("model_id", ""))),
            html.escape(str(row.get("model_type", ""))),
            html.escape(str(row.get("items", ""))),
            fmt_score(row.get("overall_score")),
        ]
        cells.extend(fmt_score(row.get(key)) for key in track_keys)
        body.append("<tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr>")

    header_html = "".join(f"<th>{html.escape(header)}</th>" for header in headers)
    return f"<table><thead><tr>{header_html}</tr></thead><tbody>{''.join(body)}</tbody></table>"


SPLIT_TITLES = {
    "practical": "practical — کارهای روزمره",
    "challenge": "challenge — سوال‌های چالشی",
    "kucheh": "kucheh — کوچه: سوال‌های روزمره با چک‌لیست و داور",
    "hard": "hard — سخت",
    "public_eval": "public_eval — عمومی",
}


def render_by_split(rows: list[dict[str, object]]) -> str:
    """One table per split, so each table only has that split's tracks."""

    splits = list(SPLIT_TITLES) + sorted(
        {str(row.get("split")) for row in rows if row.get("split") not in SPLIT_TITLES}
    )
    parts = []
    for split in splits:
        subset = [row for row in rows if str(row.get("split")) == split]
        if subset:
            title = html.escape(SPLIT_TITLES.get(split, split))
            parts.append(f"<h3>{title}</h3>{render_table(subset)}")
    return "".join(parts) or render_table([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=INPUT, help="leaderboard JSON to read")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="HTML page to write")
    args = parser.parse_args(argv)
    data = json.loads(args.input.read_text(encoding="utf-8"))
    main_rows = data.get("main", [])
    reference_rows = data.get("reference", [])
    generated_at = html.escape(str(data.get("generated_at", "unknown")))
    # Every row carries the same versions; the build refuses to mix them.
    first = next(iter(main_rows + reference_rows), {})
    versions = "".join(
        f" · {name} v{html.escape(str(first[key]))}"
        for name, key in (("dataset", "dataset_version"), ("scoring", "scoring_version"))
        if key in first
    )
    document = f"""<!doctype html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Persian LLM Eval Leaderboard</title>
  <style>
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #f7f7f4;
      color: #1d1d1b;
    }}
    main {{
      max-width: 1080px;
      margin: 0 auto;
      padding: 32px 20px 56px;
    }}
    h1 {{
      margin: 0 0 8px;
      font-size: 32px;
      letter-spacing: 0;
    }}
    h2 {{
      margin-top: 32px;
      font-size: 20px;
      letter-spacing: 0;
    }}
    p {{
      line-height: 1.8;
    }}
    .meta {{
      color: #60635f;
      direction: ltr;
      text-align: left;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      background: white;
      border: 1px solid #deded8;
    }}
    th, td {{
      padding: 10px 12px;
      border-bottom: 1px solid #ededeb;
      text-align: left;
      direction: ltr;
      white-space: nowrap;
    }}
    th {{
      background: #ecece6;
      font-weight: 700;
    }}
    tr:last-child td {{
      border-bottom: 0;
    }}
    .empty {{
      color: #60635f;
      background: white;
      border: 1px solid #deded8;
      padding: 14px;
    }}
  </style>
</head>
<body>
  <main>
    <h1>Persian LLM Eval</h1>
    <p>Leaderboard محلی برای دمو و بررسی سریع. امتیازها به درصد نمایش داده شده‌اند.</p>
    <p>اجراهای هر split روی سوال‌های یکسان مقایسه می‌شوند: سوالی که متنش بعد از بعضی اجراها عوض شده، برای هیچ‌کدام حساب نمی‌شود. ستون Items تعداد سوال‌های شمرده‌شده است.</p>
    <p class="meta">Generated at: {generated_at}{versions}</p>
    <h2>مدل‌های open-weight</h2>
    {render_table(main_rows)}
    <h2>API reference baselines</h2>
    {render_by_split(reference_rows)}
  </main>
</body>
</html>
"""
    args.output.write_text(document, encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
