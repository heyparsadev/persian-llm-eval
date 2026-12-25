"""Dataset validator rules, each with the published item that made it necessary."""

import importlib.util
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from persian_eval.dataset import DatasetRecord, content_hash, load_records
from persian_eval.rubric import judgement_hash

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "validate_dataset", ROOT / "scripts" / "validate_dataset.py"
)
validator = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(validator)


def _item(prompt, answer, scoring="instruction", track="hard_instruction", **metadata):
    return DatasetRecord.from_dict(
        {
            "id": "x",
            "track": track,
            "prompt": prompt,
            "answer": answer,
            "metadata": {"scoring": scoring, **metadata},
            "source": "test",
            "split": "hard",
        }
    )


class ValidateDatasetTests(unittest.TestCase):
    def test_the_dataset_passes(self):
        records = load_records(sorted((ROOT / "data").glob("persian_eval_v1.*.jsonl")))
        for check in (
            validator.check_word_limits,
            validator.check_stated_wording,
            validator.check_reading_scoring,
            validator.check_review_still_applies,
            validator.check_reference_responses,
            validator.check_rubric_items,
            validator.check_id_format,
            validator.check_split_track_consistency,
            validator.check_prompt_lengths,
        ):
            self.assertEqual(check(records), [], check.__name__)
        self.assertEqual(validator.check_per_track_counts(records), [])

    def test_word_limits_are_the_stated_ones(self):
        for prompt, key, problem in [
            # hard-instruction-005 until v1.2: 31 to 40 words passed.
            ("بنویس؛ بین ۲۰ تا ۳۰ کلمه باشد.", {"min_words": 12, "max_words": 40}, "states 30"),
            # practical-writing-001: a cap padded for a counting bug that is gone.
            ("بنویس و بیشتر از ۶۰ کلمه نباشد.", {"max_words": 70}, "states 60"),
            # challenge-ambiguity-001: no run could know about the cap.
            ("همه‌ی معناها را کوتاه فهرست کن.", {"max_words": 70}, "states None"),
            # public-instruction-025: a rewrite stated the minimum, and the key lost it.
            ("یک جمله کوتاه (حداقل ۷ کلمه) بنویس. حداکثر ۳۰ کلمه.", {"max_words": 30}, "states 7"),
            # hard-instruction-001: too high for a floor that is not stated.
            ("یک پاسخ بنویس.", {"min_words": 12}, "not stated"),
        ]:
            with self.subTest(prompt):
                [error, *_] = validator.check_word_limits([_item(prompt, key)])
                self.assertIn(problem, error)

    def test_word_limits_are_read_as_people_write_them(self):
        for prompt, limits in [
            ("طول بین ۸ تا ۲۵ کلمه باشد.", (8, 25)),
            ("یک عنوان حداکثر ۶ کلمه‌ای بنویس", (None, 6)),
            ("یک جمله‌ی دقیقاً پنج‌کلمه‌ای بنویس", (5, 5)),
            ("یک عبارت دقیقاً چهارکلمه‌ای بنویس", (4, 4)),
            ("روی هم دست‌کم ۱۲ کلمه بنویس.", (12, None)),
            ("جمله باید شامل دو کلمه «بهار» و «خانواده» باشد.", (None, None)),
        ]:
            with self.subTest(prompt):
                self.assertEqual(validator.stated_word_limits(prompt), limits)
        # The other side: a low unstated minimum only keeps out token answers.
        floor = _item("کوتاه تشکر کن. حداکثر ۲۰ کلمه.", {"min_words": 6, "max_words": 20})
        self.assertEqual(validator.check_word_limits([floor]), [])

    def test_the_key_checks_the_wording_that_the_question_asks_for(self):
        for prompt, key, word in [
            # hard-instruction-015: the rewrite forbade another word than the key.
            ("نباید کلمه «متاسفانه» داشته باشد", {"forbidden": ["بد"]}, "متاسفانه"),
            # hard-instruction-029: the rewrite added a second word.
            ("نباید کلمه‌های «اجباری» یا «الزامی» داشته باشد", {"forbidden": ["اجباری"]}, "الزامی"),
            # hard-instruction-023: nothing checked the opening.
            ("باید با «جناب آقای» یا «سرکار خانم» شروع شود", {"min_words": 5}, "سرکار خانم"),
            ("با «است» تمام شود", {"required_prefix": "تبریک"}, "است"),
            ("درباره‌ی چای بنویس", {"required_keywords": ["قوری"]}, "قوری"),
        ]:
            with self.subTest(prompt):
                errors = validator.check_stated_wording([_item(prompt, key)])
                self.assertTrue(any(f"«{word}»" in error for error in errors), errors)

    def test_an_approval_covers_one_exact_text_and_key(self):
        # In May 2026 a rewrite of hard-math-019 kept its old key and stayed "accepted".
        item = _item("احتمال ۵ یا ۶ در یک پرتاب تاس؟", ["1/3"], scoring="exact", track="hard_math")
        review = {"status": "accepted", "approved": content_hash(item)}
        item = replace(item, metadata={**item.metadata, "review": review})
        self.assertEqual(validator.check_review_still_applies([item]), [])
        rewritten = replace(item, prompt="احتمال مجموع بیش از ۹ در دو پرتاب تاس؟")
        [error] = validator.check_review_still_applies([rewritten])
        self.assertIn(content_hash(rewritten), error)
        pending = replace(
            rewritten, metadata={**item.metadata, "review": {"status": "pending_review"}}
        )
        self.assertEqual(validator.check_review_still_applies([pending]), [])

    def _checklist_item(self, **changes):
        checks = [
            {"id": "day", "text": "می‌گوید چهارشنبه نمی‌آید.", "must": True},
            {"id": "polite", "text": "مودبانه است."},
            {"id": "short", "text": "کوتاه است."},
            {"id": "no_invent", "text": "چیزی از خودش نمی‌سازد."},
        ]
        metadata = {
            "reference_response": "چهارشنبه نمی‌آیم، ممنون.",
            "wrong_response": "نمی‌آیم.",
            "wrong_checks": ["day"],
        }
        metadata.update({key: value for key, value in changes.items() if key != "checks"})
        return _item(
            "به مدیرم بگو چهارشنبه نمیام.",
            {"checks": changes.get("checks", checks)},
            scoring="rubric",
            track="kucheh_message",
            **metadata,
        )

    def test_a_checklist_item_comes_with_what_its_judges_need(self):
        good = self._checklist_item()
        self.assertEqual(validator.check_rubric_items([good]), [])
        # A scorer cannot grade its worked answers, so that check leaves it alone.
        self.assertEqual(validator.check_reference_responses([good]), [])
        checks = good.answer["checks"]
        for changes, problem in [
            ({"checks": checks[:3]}, "4 to 8 checks"),
            ({"checks": [*checks[:3], {**checks[3], "id": "No invent"}]}, "lower-case words"),
            ({"checks": [{"id": "day", "text": "می‌گوید نمی‌آید."}, *checks[1:]]}, "must"),
            ({"checks": [*checks[:3], {"id": "x", "text": "كوتاه است."}]}, "Arabic letter"),
            ({"wrong_response": ""}, "needs a reference_response and a wrong_response"),
            ({"wrong_response": "چهارشنبه نمی‌آیم، ممنون."}, "is the reference_response"),
            ({"wrong_checks": []}, "wrong_checks"),
            ({"wrong_checks": ["tone"]}, "wrong_checks"),
        ]:
            with self.subTest(problem):
                [error] = validator.check_rubric_items([self._checklist_item(**changes)])
                self.assertIn(problem, error)
        other = _item(
            "به مدیرم بگو چهارشنبه نمیام.", ["چهارشنبه"], scoring="exact", track="kucheh_message"
        )
        self.assertIn("rubric scoring", validator.check_rubric_items([other])[0])

    def test_the_judges_verdicts_on_the_worked_answers_are_enforced_once_they_exist(self):
        item = self._checklist_item()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "calibration.json"
            errors, warnings = validator.check_rubric_calibration([item], path)
            self.assertEqual(errors, [])
            self.assertIn("not been put before the judges", warnings[0])

            def verdicts(reply, **failed):
                names = [check["id"] for check in item.answer["checks"]]
                said = {name: not failed.get(name, False) for name in names}
                return {"hash": judgement_hash(item, reply), "verdicts": said}

            def write(wrong_fails_day):
                answers = {
                    "reference": verdicts(item.metadata["reference_response"]),
                    "wrong": verdicts(item.metadata["wrong_response"], day=wrong_fails_day),
                }
                items = {
                    item.id: {
                        kind: {"judgements": {"a": said, "b": said}}
                        for kind, said in answers.items()
                    }
                }
                calibration = {"judges": {"a": {}, "b": {}}, "items": items}
                path.write_text(json.dumps(calibration), encoding="utf-8")

            write(wrong_fails_day=True)
            self.assertEqual(validator.check_rubric_calibration([item], path), ([], []))
            write(wrong_fails_day=False)
            [error] = validator.check_rubric_calibration([item], path)[0]
            self.assertIn("flawed answer passes day", error)
            # Editing a check afterwards means asking the judges again.
            write(wrong_fails_day=True)
            checks = [
                {**item.answer["checks"][0], "text": "می‌گوید نمی‌آید."},
                *item.answer["checks"][1:],
            ]
            [error] = validator.check_rubric_calibration(
                [self._checklist_item(checks=checks)], path
            )[0]
            self.assertIn("have not seen", error)
            self.assertEqual(validator.check_rubric_calibration([], path), ([], []))

    def test_reading_items_need_ideas_and_worked_examples(self):
        old = _item("متن", ["قزوین"], scoring="f1", track="hard_reading")
        self.assertIn("concepts", validator.check_reading_scoring([old])[0])
        bare = _item("متن", [["قزوین"]], scoring="concepts", track="hard_reading")
        self.assertEqual(len(validator.check_reading_scoring([bare])), 2)
        lax = _item(
            "متن",
            [["شهر"]],
            scoring="concepts",
            track="hard_reading",
            reference_response="شهر قزوین",
            wrong_response="شهر تهران",
        )
        [error] = validator.check_reference_responses([lax])
        self.assertIn("wrong_response", error)


if __name__ == "__main__":
    unittest.main()
