"""Checklist scoring: what a judge is sent, how its verdicts are read, and what they add up to."""

import hashlib
import json
import unittest
from dataclasses import replace

from persian_eval.backends import SYSTEM_PROMPT, format_prompt, prompt_hash, system_prompt
from persian_eval.dataset import DatasetError, DatasetRecord
from persian_eval.rubric import (
    COUNTS_NOTE,
    JUDGE_INSTRUCTIONS,
    calibration_problems,
    judge_accuracy,
    judge_prompt,
    judgement_hash,
    line_counts,
    parse_judgement,
    score_rubric,
)

REPLY = "سلام، متاسفانه چهارشنبه نمی‌تونم بیام. ممنون از درکتون."
ROW = {
    "id": "peval-kucheh-message-001",
    "track": "kucheh_message",
    "prompt": "یه پیام کوتاه به مدیرم بنویس که بگم چهارشنبه نمیام.",
    "choices": None,
    "answer": {
        "checks": [
            {"id": "day", "text": "می‌گوید چهارشنبه نمی‌آید.", "must": True},
            {"id": "short", "text": "کوتاه است."},
            {"id": "polite", "text": "مودبانه است."},
        ]
    },
    "metadata": {
        "scoring": "rubric",
        "reference_response": REPLY,
        "wrong_response": "سلام، فردا نمیام.",
        "wrong_checks": ["day"],
    },
    "source": "test",
    "split": "kucheh",
}
ITEM = DatasetRecord.from_dict(ROW)


def _says(reply=REPLY, item=ITEM, **verdicts):
    """What one judge said about ``reply``: every check passes unless named otherwise."""

    names = [check["id"] for check in item.answer["checks"]]
    return {
        "hash": judgement_hash(item, reply),
        "verdicts": {name: verdicts.get(name, True) for name in names},
    }


class JudgePromptTests(unittest.TestCase):
    def test_a_judge_sees_the_question_the_reply_and_the_checks(self):
        prompt = judge_prompt(ITEM, f"  {REPLY}\n")
        self.assertIn(f"<user_message>\n{ITEM.prompt}\n</user_message>", prompt)
        self.assertIn(f"<assistant_reply>\n{REPLY}\n</assistant_reply>", prompt)
        self.assertIn("1. [id: day] می‌گوید چهارشنبه نمی‌آید.\n2. [id: short] کوتاه است.", prompt)
        # Neither the worked answers nor which checks are vital: a judge only decides checks.
        self.assertNotIn("فردا نمیام", prompt)
        self.assertNotIn("must", prompt.replace(JUDGE_INSTRUCTIONS, ""))

    def test_the_instructions_do_not_change_by_accident(self):
        # Every saved verdict is tied to this text. Changing it means judging, and paying
        # for, all answers again; if that is intended, update the hash here.
        digest = hashlib.sha256(JUDGE_INSTRUCTIONS.encode("utf-8")).hexdigest()[:16]
        self.assertEqual(digest, "2641351c10225fab")

    def test_an_item_without_a_limit_is_sent_what_it_was_always_sent(self):
        # The verdicts already paid for are tied to this whole text, not only to the
        # instructions: nothing may be added to it for items that do not ask for it.
        self.assertEqual(judgement_hash(ITEM, REPLY), "7edd732206989122")
        self.assertNotIn("line_counts", judge_prompt(ITEM, REPLY))

    def test_a_stated_limit_comes_with_the_length_of_every_line(self):
        limited = replace(ITEM, metadata={**ITEM.metadata, "line_counts": True})
        prompt = judge_prompt(limited, f"این هم پیامک:\n\n«{REPLY}»\n")
        counts = prompt[prompt.index("<line_counts>") : prompt.index("<checklist>")]
        self.assertIn(COUNTS_NOTE, counts)
        self.assertIn("\n1. 3 words, 13 characters: این هم پیامک:\n", counts)
        self.assertIn(f"\n2. 8 words, {len(REPLY)} characters: سلام، متاسفانه", counts)
        self.assertLess(prompt.index("</assistant_reply>"), prompt.index("<line_counts>"))
        self.assertNotEqual(judgement_hash(limited, REPLY), judgement_hash(ITEM, REPLY))

    def test_the_note_on_counts_does_not_change_by_accident(self):
        # Part of what a judge is sent for an item with a limit, so tied to its verdicts.
        digest = hashlib.sha256(COUNTS_NOTE.encode("utf-8")).hexdigest()[:16]
        self.assertEqual(digest, "3667ecf8bf0d589c")

    def test_a_verdict_belongs_to_one_reply_and_one_checklist(self):
        reworded = replace(ITEM, answer={"checks": [{"id": "day", "text": "روز را می‌گوید."}]})
        hashes = {
            judgement_hash(ITEM, REPLY),
            judgement_hash(ITEM, REPLY + " خداحافظ"),
            judgement_hash(reworded, REPLY),
        }
        self.assertEqual(len(hashes), 3)

    def test_the_model_gets_the_message_alone(self):
        self.assertEqual(format_prompt(ITEM), ITEM.prompt)
        self.assertIsNone(system_prompt(ITEM))
        short_answer = DatasetRecord.from_dict(
            {**ROW, "answer": ["چهارشنبه"], "metadata": {"scoring": "exact"}}
        )
        self.assertEqual(system_prompt(short_answer), SYSTEM_PROMPT)
        # Older questions keep the hash their saved answers carry.
        text = format_prompt(short_answer).encode("utf-8")
        self.assertEqual(prompt_hash(short_answer), hashlib.sha256(text).hexdigest()[:16])
        # The same text sent without the system prompt is another question.
        self.assertNotEqual(
            prompt_hash(ITEM), hashlib.sha256(ITEM.prompt.encode()).hexdigest()[:16]
        )


class LineCountsTests(unittest.TestCase):
    SMS = "قنادی ترنج از شنبه ۹ صبح تا ۹ شب باز است."

    def test_what_only_frames_a_line_is_not_counted(self):
        # Quotation marks, a list or quote marker, and markdown are not part of the text.
        for framed in (self.SMS, f"«{self.SMS}»", f"- **{self.SMS}**", f'> ۱. "{self.SMS}"'):
            with self.subTest(line=framed):
                self.assertTrue(line_counts(framed).startswith("1. 11 words, 41 characters: "))

    def test_a_compound_with_a_half_space_is_one_word_and_counts_its_half_space(self):
        self.assertEqual(line_counts("جمعه‌ها تعطیلیم"), "1. 2 words, 15 characters: جمعه‌ها تعطیلیم")

    def test_quotation_marks_inside_a_line_stay(self):
        self.assertEqual(line_counts("«ترنج» باز است"), "1. 3 words, 14 characters: «ترنج» باز است")

    def test_a_quotation_after_a_label_gets_a_row_of_its_own(self):
        rows = line_counts(f"پیامک: «{self.SMS}»").splitlines()
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0].startswith("1. 12 words, 50 characters: پیامک:"))
        self.assertTrue(
            rows[1].startswith("   quoted part of this line, 11 words, 41 characters: ")
        )

    def test_a_short_text_in_quotation_marks_is_measured_too(self):
        # What goes on a cake or a button is short, and a reply often gives it inside a sentence.
        rows = line_counts("روی کیک بنویس «حاج رضا، خسته نباشی» که جا بشه").splitlines()
        self.assertEqual(
            rows[1], "   quoted part of this line, 4 words, 19 characters: حاج رضا، خسته نباشی"
        )

    def test_lines_without_words_are_left_out(self):
        rows = line_counts("خط اول\n\n***\n—\nخط دوم").splitlines()
        self.assertEqual(
            rows, ["1. 2 words, 6 characters: خط اول", "2. 2 words, 6 characters: خط دوم"]
        )


class ParseJudgementTests(unittest.TestCase):
    def _reply(self, **changes):
        rows = [
            {"id": "day", "evidence": "«چهارشنبه نمی‌تونم بیام»", "pass": True},
            {"id": "short", "evidence": "دو جمله", "pass": True},
            {"id": "polite", "evidence": "بدون تشکر", "pass": False},
        ]
        return {"checks": [{**row, **changes.get(row["id"], {})} for row in rows]}

    def test_verdicts_and_evidence_are_read(self):
        for text in (
            json.dumps(self._reply(), ensure_ascii=False),
            "```json\n" + json.dumps(self._reply(), ensure_ascii=False) + "\n```",
            "Here is my verdict:\n" + json.dumps(self._reply(), ensure_ascii=False),
        ):
            parsed = parse_judgement(text, ITEM)
            self.assertEqual(parsed["verdicts"], {"day": True, "short": True, "polite": False})
            self.assertEqual(parsed["evidence"]["short"], "دو جمله")

    def test_evidence_in_persian_with_its_own_quotes_is_read(self):
        row = {"id": "day", "evidence": "می‌گوید «چهارشنبه نمی‌تونم بیام» و 'ممنون'", "pass": True}
        rows = [row, {"id": "short", "pass": True}, {"id": "polite", "pass": "false"}]
        parsed = parse_judgement(json.dumps({"checks": rows}, ensure_ascii=False), ITEM)
        self.assertEqual(parsed["verdicts"], {"day": True, "short": True, "polite": False})
        self.assertIn("«چهارشنبه", parsed["evidence"]["day"])
        self.assertNotIn("short", parsed["evidence"])

    def test_yes_and_no_count_as_verdicts(self):
        text = json.dumps(self._reply(day={"pass": "Yes"}, short={"pass": "no"}))
        self.assertEqual(parse_judgement(text, ITEM)["verdicts"]["short"], False)

    def test_a_judge_must_decide_every_check_once(self):
        complete = self._reply()
        unreadable = [
            "چک‌ها همه درست‌اند.",
            json.dumps({"checks": complete["checks"][:2]}),
            json.dumps({"checks": [*complete["checks"], complete["checks"][0]]}),
            json.dumps(self._reply(short={"pass": "maybe"})),
            json.dumps(self._reply(short={"id": "length"})),
            json.dumps({"verdicts": complete["checks"]}),
        ]
        for text in unreadable:
            self.assertIsNone(parse_judgement(text, ITEM), text)


class ScoreRubricTests(unittest.TestCase):
    def test_a_check_is_met_when_most_judges_say_yes(self):
        judgements = {"a": _says(), "b": _says(polite=False), "c": _says(short=False, polite=False)}
        score, details = score_rubric(ITEM, REPLY, judgements, ["a", "b", "c"])
        self.assertAlmostEqual(score, 2 / 3)
        self.assertEqual(details["checks"], {"day": True, "short": True, "polite": False})
        self.assertEqual(details["split"], ["short", "polite"])
        self.assertEqual(details["judges"], 3)

    def test_two_judges_have_to_agree(self):
        judgements = {"a": _says(), "b": _says(polite=False)}
        score, details = score_rubric(ITEM, REPLY, judgements, ["a", "b"])
        self.assertAlmostEqual(score, 2 / 3)
        self.assertFalse(details["checks"]["polite"])

    def test_failing_a_check_the_reply_cannot_do_without_scores_zero(self):
        judgements = {"a": _says(day=False), "b": _says(day=False), "c": _says()}
        score, details = score_rubric(ITEM, REPLY, judgements, ["a", "b", "c"])
        self.assertEqual(score, 0.0)
        self.assertEqual(details["failed_must"], ["day"])
        self.assertTrue(details["checks"]["polite"])

    def test_an_answer_waits_until_every_judge_has_seen_it(self):
        self.assertEqual(score_rubric(ITEM, REPLY, {}, []), (None, {"unjudged": True}))
        judgements = {"a": _says(), "b": _says()}
        self.assertIsNone(score_rubric(ITEM, REPLY, judgements, ["a", "b", "c"])[0])
        # A verdict on another reply, or on an older checklist, does not count.
        stale = {"a": _says(), "b": _says(reply="سلام")}
        self.assertIsNone(score_rubric(ITEM, REPLY, stale, ["a", "b"])[0])
        self.assertEqual(score_rubric(ITEM, REPLY, judgements, ["a", "b"])[0], 1.0)

    def test_a_judge_whose_reply_could_not_be_read_abstains(self):
        unread = {"hash": judgement_hash(ITEM, REPLY), "error": "unreadable verdict"}
        judgements = {"a": _says(), "b": _says(polite=False), "c": unread}
        score, details = score_rubric(ITEM, REPLY, judgements, ["a", "b", "c"])
        self.assertAlmostEqual(score, 2 / 3)  # One yes out of two is not a majority.
        self.assertEqual(details["judges"], 2)
        alone = {"a": _says(), "b": unread, "c": unread}
        self.assertIsNone(score_rubric(ITEM, REPLY, alone, ["a", "b", "c"])[0])
        self.assertEqual(score_rubric(ITEM, REPLY, {"a": _says()}, ["a"])[0], 1.0)

    def test_an_empty_reply_scores_zero_without_any_judge(self):
        self.assertEqual(score_rubric(ITEM, " \n", {}, ["a", "b"]), (0.0, {"empty": True}))


class CalibrationTests(unittest.TestCase):
    def _calibration(self, reference, wrong):
        wrong_reply = ITEM.metadata["wrong_response"]
        judgements = {
            "reference": {"a": _says(**reference), "b": _says(**reference)},
            "wrong": {"a": _says(wrong_reply, **wrong), "b": _says(wrong_reply, **wrong)},
        }
        items = {ITEM.id: {kind: {"judgements": said} for kind, said in judgements.items()}}
        return {"judges": {"a": {}, "b": {}}, "items": items}

    def test_good_answer_passes_and_flawed_answer_is_caught(self):
        self.assertEqual(calibration_problems([ITEM], self._calibration({}, {"day": False})), [])

    def test_a_reference_that_fails_a_check_is_reported(self):
        [problem] = calibration_problems(
            [ITEM], self._calibration({"polite": False}, {"day": False})
        )
        self.assertIn("reference answer fails polite", problem)

    def test_a_flaw_the_judges_miss_is_reported(self):
        [problem] = calibration_problems([ITEM], self._calibration({}, {}))
        self.assertIn("flawed answer passes day", problem)

    def test_each_judge_is_counted_on_its_own(self):
        wrong_reply = ITEM.metadata["wrong_response"]
        unread = {"hash": judgement_hash(ITEM, REPLY), "error": "unreadable verdict"}
        judgements = {
            # "strict" fails a check of the good answer; "lax" lets the planted flaw through.
            "reference": {"strict": _says(polite=False), "lax": _says(), "lost": unread},
            "wrong": {"strict": _says(wrong_reply, day=False), "lax": _says(wrong_reply)},
        }
        items = {ITEM.id: {kind: {"judgements": said} for kind, said in judgements.items()}}
        calibration = {"judges": {"strict": {}, "lax": {}, "lost": {}}, "items": items}
        report = judge_accuracy([ITEM], calibration)
        strict = report["strict"]
        self.assertEqual((strict["reference_checks"], strict["reference_failed"]), (3, 1))
        self.assertEqual((strict["flaws"], strict["flaws_missed"], strict["unread"]), (1, 0, 0))
        self.assertEqual((report["lax"]["reference_failed"], report["lax"]["flaws_missed"]), (0, 1))
        # No readable verdict on either worked answer.
        self.assertEqual(report["lost"]["unread"], 2)
        self.assertEqual(report["lost"]["reference_checks"], 0)
        # Two judges cannot show which of them is the odd one out.
        self.assertEqual((strict["decisions"], strict["alone"]), (0, 0))

    def test_the_judge_that_stands_alone_is_counted(self):
        wrong_reply = ITEM.metadata["wrong_response"]
        agreed = _says(wrong_reply, day=False, polite=False)
        judgements = {
            "reference": {
                "a": _says(),
                "b": _says(),
                "lenient": _says(),
                "harsh": _says(short=False),
            },
            # The planted flaw is caught by all; one judge alone lets another check through.
            "wrong": {
                "a": agreed,
                "b": agreed,
                "lenient": _says(wrong_reply, day=False),
                "harsh": agreed,
            },
        }
        items = {ITEM.id: {kind: {"judgements": said} for kind, said in judgements.items()}}
        panel = {label: {} for label in ("a", "b", "lenient", "harsh")}
        calibration = {"judges": panel, "items": items}
        report = judge_accuracy([ITEM], calibration)
        self.assertEqual(report["a"]["decisions"], 6)  # Three checks on each worked answer.
        self.assertEqual((report["a"]["alone"], report["b"]["alone"]), (0, 0))
        self.assertEqual((report["lenient"]["alone"], report["lenient"]["alone_passing"]), (1, 1))
        self.assertEqual((report["harsh"]["alone"], report["harsh"]["alone_passing"]), (1, 0))

    def test_worked_answers_no_judge_has_seen_are_reported(self):
        for calibration in ({}, self._calibration({}, {"day": False}) | {"judges": {"z": {}}}):
            [problem] = calibration_problems([ITEM], calibration)
            self.assertIn("have not seen", problem)
        edited = replace(ITEM, metadata={**ITEM.metadata, "reference_response": "سلام."})
        [problem] = calibration_problems([edited], self._calibration({}, {"day": False}))
        self.assertIn("have not seen", problem)


class RubricItemTests(unittest.TestCase):
    def test_a_checklist_needs_checks_with_their_own_ids_and_texts(self):
        broken = [
            {},
            {"checks": []},
            {"checks": ["کوتاه است."]},
            {"checks": [{"id": "a", "text": "کوتاه است."}, {"id": "a", "text": "مودبانه است."}]},
            {"checks": [{"id": "a", "text": " "}]},
            {"checks": [{"text": "کوتاه است."}]},
        ]
        for answer in broken:
            with self.assertRaises(DatasetError, msg=answer):
                DatasetRecord.from_dict({**ROW, "answer": answer})


if __name__ == "__main__":
    unittest.main()
