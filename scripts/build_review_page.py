#!/usr/bin/env python3
"""Write a page for reading the checklist items of the `kucheh` split: data/review_kucheh.html.

Every item is numbered and shown with its question, its checklist (the checks a reply cannot
do without are marked), the reference answer, and the deliberately flawed answer with the
checks it is meant to fail. The page is one self-contained file for a native speaker to read
before the items are marked as accepted; it is not committed (data/review_*.html is ignored).

Usage:
    python scripts/build_review_page.py
    python scripts/build_review_page.py --output /tmp/review.html
"""

from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from persian_eval.dataset import DatasetRecord, load_records, rubric_checks  # noqa: E402

DATA = ROOT / "data" / "persian_eval_v1.kucheh.jsonl"
OUTPUT = ROOT / "data" / "review_kucheh.html"
PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
FIRST_HALF = 10  # Items 001 to 010 of each track were written before the first runs.
TRACK_TITLES = {
    "kucheh_message": "پیام و نامه",
    "kucheh_rewrite": "بازنویسی",
    "kucheh_summary": "خلاصه‌ی متن شلوغ",
    "kucheh_translate": "ترجمه‌ی کاربردی",
    "kucheh_hesab": "حساب‌وکتاب",
    "kucheh_advice": "راهنمایی",
}
STYLE = """
:root{--bg:#fbfaf7;--ink:#1f1f1c;--dim:#6b6a63;--line:#e3e1d8;--card:#fff;--good:#dcf3e3;--goodt:#14532d;--bad:#fbe3e0;--badt:#7f1d1d;--acc:#2f5fb3}
@media (prefers-color-scheme:dark){:root{--bg:#191917;--ink:#ecebe5;--dim:#a3a299;--line:#35342f;--card:#22221f;--good:#173d27;--goodt:#b7ebc8;--bad:#4a2320;--badt:#f5c1ba;--acc:#8fb4f0}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16.5px/1.95 Vazirmatn,"IRANSansX","SF Arabic","Geeza Pro",Tahoma,sans-serif}
main{max-width:46rem;margin:auto;padding:1.5rem 1rem 5rem}h1{font-size:1.5rem;line-height:1.6;margin:.2rem 0}
.intro{border-inline-start:4px solid var(--acc);padding:.2rem 1rem;margin:1rem 0 1.6rem}.intro p{margin:.4rem 0}
summary{font-weight:700;font-size:1.13rem;cursor:pointer;padding:.7rem 0;border-top:1px solid var(--line)}
article{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:.8rem 1rem;margin:0 0 .9rem}
header{display:flex;flex-wrap:wrap;gap:.5rem;align-items:center;font-weight:600}.n{background:var(--acc);color:var(--bg);border-radius:6px;min-width:1.9rem;text-align:center;padding:0 .4rem}
code{font:.82rem/1.6 ui-monospace,Menlo,monospace;color:var(--dim)}
.text{white-space:pre-wrap;overflow-wrap:anywhere;margin:.5rem 0;unicode-bidi:plaintext;text-align:start}
.q{font-size:1.03rem}h2{font-size:.88rem;color:var(--dim);margin:1rem 0 .2rem;font-weight:600}
ul{margin:.2rem 0;padding-inline-start:1.3rem}li{margin:.3rem 0;font-size:.97rem}
.must{font-weight:700}.must::after{content:" (ضروری)";color:var(--acc);font-weight:600;font-size:.85rem}
.good,.bad{border-radius:8px;padding:.5rem .8rem;font-size:.97rem}.good{background:var(--good);color:var(--goodt)}.bad{background:var(--bad);color:var(--badt)}
.fails{color:var(--dim);font-size:.9rem;margin:.3rem 0 0}
.tag{border:1px solid var(--line);border-radius:999px;padding:0 .6rem;font-size:.8rem;font-weight:500;color:var(--dim)}
"""
INTRO = """
<p>{count} سوال شماره‌دار. هر کدوم چهار بخش داره: خودِ سوال (همونی که مدل می‌بینه)، چک‌لیستی که مدل نمی‌بینه و داورها باهاش نمره می‌دن، یه جواب خوب، و یه جواب عمداً خراب.</p>
<p>موقع خوندن این سه تا رو نگاه کن: سوال شبیه چیزیه که یه آدم واقعی می‌نویسه؟ چک‌ها منصفانه و روشن‌ان؟ جواب خوب واقعاً خوبه؟</p>
<p>اگه همه‌چیز خوبه بنویس <b>«همه تأیید»</b>. اگه نه، فقط شماره‌ها رو بگو، مثلاً <b>«همه جز ۵ و ۱۲»</b>، و اگه دوست داشتی بگو چی عوض بشه.</p>
<p>چکِ <b>ضروری</b> یعنی اگه جواب اون رو نداشته باشه، کل سوال صفر می‌گیره.</p>
<p>برچسب <b>نیمه‌ی دوم</b> یعنی سوال بعد از اولین اجراها نوشته شده. برچسب <b>طول شمرده می‌شه</b> یعنی سوال یه سقف داره (مثلاً «تو یه پیامک جا بشه») و طول جواب رو برنامه می‌شمره و به داورها می‌ده.</p>
"""


def fa(value: object) -> str:
    return str(value).translate(PERSIAN_DIGITS)


def block(css_class: str, value: str) -> str:
    return f'<div class="text {css_class}" dir="auto">{html.escape(value)}</div>'


def render_item(number: int, record: DatasetRecord) -> str:
    checks = rubric_checks(record)
    names = {check["id"]: check["text"] for check in checks}
    rows = "".join(
        ('<li class="must">' if check.get("must") else "<li>")
        + html.escape(check["text"])
        + "</li>"
        for check in checks
    )
    failed = "؛ ".join(names[name] for name in record.metadata["wrong_checks"])
    tags = ["نیمه‌ی دوم"] if int(record.id[-3:]) > FIRST_HALF else []
    if record.metadata.get("line_counts"):
        tags.append("طول شمرده می‌شه")
    tag_row = "".join(f'<span class="tag">{tag}</span>' for tag in tags)
    return (
        f'<article><header><b class="n">{fa(number)}</b> '
        f'<code dir="ltr">{html.escape(record.id.removeprefix("peval-kucheh-"))}</code>'
        f"{tag_row}</header>"
        f"{block('q', record.prompt)}"
        f"<h2>چک‌لیست</h2><ul>{rows}</ul>"
        f"<h2>جواب خوب (باید همه‌ی چک‌ها رو بگیره)</h2>"
        f"{block('good', record.metadata['reference_response'])}"
        f"<h2>جواب خراب (باید این چک‌ها رو نگیره)</h2>"
        f"{block('bad', record.metadata['wrong_response'])}"
        f'<p class="fails">{html.escape(failed)}</p></article>'
    )


def render_page(records: list[DatasetRecord]) -> str:
    sections = []
    number = 0
    for track, title in TRACK_TITLES.items():
        items = []
        for record in records:
            if record.track == track:
                number += 1
                items.append(render_item(number, record))
        first, last = number - len(items) + 1, number
        sections.append(
            f"<details open><summary>{title} ({fa(first)} تا {fa(last)})</summary>"
            f"{''.join(items)}</details>"
        )
    title = "بازبینی سوال‌های کوچه"
    return (
        '<!doctype html><html lang="fa" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{title}</title><style>{STYLE}</style></head><body><main>"
        f'<h1>{title}</h1><div class="intro">{INTRO.format(count=fa(len(records)))}</div>'
        f"{''.join(sections)}</main></body></html>\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    records = [
        record for record in load_records([args.data]) if record.metadata.get("scoring") == "rubric"
    ]
    args.output.write_text(render_page(records), encoding="utf-8")
    print(f"wrote {args.output} ({len(records)} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
