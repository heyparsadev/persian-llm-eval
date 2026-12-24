"""Key-idea scoring of free-text answers, on questions and replies from the reading tracks."""

import json
import unittest
from pathlib import Path

from persian_eval.backends import format_prompt
from persian_eval.dataset import DatasetError, DatasetRecord, load_records
from persian_eval.scoring import score_record

ROOT = Path(__file__).resolve().parents[1]


def _item(answer, scoring="concepts"):
    return DatasetRecord.from_dict(
        {
            "id": "x",
            "track": "reading",
            "prompt": "متن را بخوان و پاسخ کوتاه بده: ...",
            "answer": answer,
            "metadata": {"scoring": scoring},
            "source": "test",
            "split": "public_eval",
        }
    )


def _score(answer, reply):
    return score_record(_item(answer), reply)[0]


class ConceptScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paths = [
            ROOT / "data" / f"persian_eval_v1.{split}.jsonl" for split in ("public_eval", "hard")
        ]
        cls.records = {record.id: record for record in load_records(paths)}

    def test_right_answers_count_in_any_wording(self):
        # Replies of published runs, with the token F1 they used to get.
        for item, f1, reply in [
            ("public-reading-009", 0.50, "آن گوشه از باغ آفتاب کمتری می‌گرفت."),
            ("public-reading-015", 0.50, "تمرکز بر سه کار مهم به جای فهرست طولانی"),
            ("public-reading-025", 0.75, "نصب چراغ خورشیدی هزینه برق پارک‌ها را حدود ۳۰٪ کاهش داد."),
            ("hard-reading-011", 0.33, "جلسه حدنصاب نداشت و تصمیم آن فاقد اعتبار است."),
            ("hard-reading-021", 0.50, "مغالطه قمارباز (Gambler's Fallacy)"),
            ("hard-reading-029", 0.40, "چون رشد درآمد فقط از گران‌شدن قیمت آمده است."),
        ]:
            with self.subTest(item=item, f1=f1):
                self.assertEqual(score_record(self.records[f"peval-{item}"], reply)[0], 1.0)

    def test_wrong_and_partial_answers(self):
        for item, reply, score in [
            ("hard-reading-022", "نمی‌توان با قطعیت گفت کدام عامل نقش اصلی دارد.", 0.0),
            ("public-reading-010", "هزینه‌ها کاهش یافت", 1 / 3),  # Not which cost, nor how much.
            ("public-reading-021", "کم‌خوابی و استرس", 2 / 3),  # One of the two causes.
            ("public-reading-020", "زباله‌ی سطل عمومی دو برابر شده است", 0.5),
        ]:
            with self.subTest(item):
                self.assertAlmostEqual(score_record(self.records[f"peval-{item}"], reply)[0], score)

    def test_a_wording_is_found_whatever_its_spacing_and_ending(self):
        self.assertEqual(_score([["ریسک کم"]], "ریسک‌کمتری دارد"), 1.0)
        self.assertEqual(_score([["ملکشاه"]], "سلطان ملک‌شاه سلجوقی"), 1.0)
        self.assertEqual(_score([["قوی"], ["ضعیف"]], "تفاوت حریف قوی/ضعیف"), 1.0)
        self.assertEqual(_score([["مشتری"]], "رفتار مشتریان"), 1.0)
        self.assertEqual(_score([["موجود ن"]], "قطعه موجود نبود"), 1.0)
        # Whole words only: these used to give credit for «کوچک» and «شکار».
        self.assertEqual(_score([["کوچ"]], "یک مشکل کوچک"), 0.0)
        self.assertEqual(_score([["کار"]], "شکار"), 0.0)
        self.assertEqual(_score([["سن"]], "سنجش درآمد"), 0.0)
        self.assertEqual(_score([["سن"]], "میانگین سن جمعیت"), 1.0)
        self.assertEqual(_score([["30"]], "۳۰۰ نفر"), 0.0)
        self.assertEqual(_score([["30"]], "۳۰٪"), 1.0)

    def test_a_reply_without_content_never_gets_full_marks(self):
        # A draft of the lists gave the first of these full marks on four items, because «کند»,
        # «علت», and «زمان» were wordings of their own.
        reading = [r for r in self.records.values() if r.metadata["scoring"] == "concepts"]
        self.assertEqual(len(reading), 59)
        for reply in (
            "علت این موضوع آن است که در آن زمان مشکل ایجاد می‌کند.",
            "به نظر من مدیر تصمیم درستی گرفت و همه‌چیز خوب پیش رفت.",
            "علی‌رغم همه‌ی تلاش‌ها، رفتار آن‌ها نتیجه‌ای نداشت و این کوچک‌ترین مشکل بود.",
            "پاسخ این سوال در متن آمده است.",
        ):
            passed = [record.id for record in reading if score_record(record, reply)[0] == 1.0]
            self.assertEqual(passed, [], reply)

    def test_known_limit_reversed_relations_pass(self):
        # The scorer sees which ideas a reply mentions, not how it relates them. If this starts
        # to fail because the scorer got better, update CLAUDE.md and the benchmark report.
        reply = "معلوم شد پروژه الف ریسک کمتری دارد و زیرساخت بلندمدت می‌سازد."
        self.assertEqual(score_record(self.records["peval-hard-reading-002"], reply)[0], 1.0)

    def test_models_are_sent_the_same_text_as_under_f1(self):
        # Otherwise every saved reading answer would belong to an older wording.
        ideas, phrases = _item([["قزوین"]]), _item(["قزوین"], scoring="f1")
        self.assertEqual(format_prompt(ideas), format_prompt(phrases))

    def test_the_answer_must_be_a_list_of_ideas(self):
        for answer in ("قزوین", [], ["قزوین"], [[]], [["قزوین"], ["؟"]], {"ideas": [["قزوین"]]}):
            with self.subTest(json.dumps(answer, ensure_ascii=False)):
                self.assertRaises(DatasetError, _item, answer)


if __name__ == "__main__":
    unittest.main()
