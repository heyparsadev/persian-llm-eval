"""Scoring version 2, pinned with real replies from the published runs.

Each case names the item and shows the reply as the model wrote it, so a rule can be
changed later with its reason in view. Cases marked "made up" guard a format that the
published runs do not contain.
"""

import unittest

from persian_eval.dataset import DatasetRecord
from persian_eval.normalize import tokenize_answer
from persian_eval.scoring import score_record


def _record(scoring, answer, choices=None, **metadata):
    return DatasetRecord.from_dict(
        {
            "id": "v2",
            "track": "test",
            "prompt": "پرسش",
            "choices": choices,
            "answer": answer,
            "metadata": {"scoring": scoring, **metadata},
            "source": "test",
            "split": "dev",
        }
    )


class ScoringV2Case(unittest.TestCase):
    def assert_scores(self, record, cases):
        for reply, expected in cases:
            with self.subTest(reply=reply[:60]):
                score, details = score_record(record, reply)
                self.assertEqual(score, expected, details)


class ShortAnswerTests(ScoringV2Case):
    def test_numbers_are_compared_as_numbers(self):
        # Dropping punctuation used to turn 4.8 into 48 and 8/3 into 83 (made up).
        self.assert_scores(
            _record("exact", ["24/5", "4.8"]),
            [("۴٫۸ روز", 1.0), ("۲۴/۵", 1.0), ("۴۸", 0.0), ("۲۴۵", 0.0), ("−۴٫۸", 0.0)],
        )
        self.assert_scores(_record("exact", ["8/3"]), [("۸/۳ ساعت", 1.0), ("۸۳", 0.0)])

    def test_more_decimals_that_round_to_the_key_are_right(self):
        # peval-hard-math-008; gpt-5-mini and gpt-5-thinking-medium.
        self.assert_scores(
            _record("exact", ["57.14", "400/7"]),
            [
                ("57.142857 کیلومتر بر ساعت", 1.0),
                ("۵۷٫۱۴۲۸۵۷ کیلومتر بر ساعت", 1.0),
                ("۵۷٫۲ کیلومتر بر ساعت", 0.0),
            ],
        )
        # One decimal is too coarse to round to (made up).
        self.assert_scores(_record("exact", ["4.8"]), [("4.81", 0.0)])

    def test_a_slash_can_be_the_persian_decimal_point(self):
        # Made up; Persian writes 3.6 hours as «۳/۶ ساعت».
        self.assert_scores(_record("exact", ["3.6"]), [("۳/۶ ساعت", 1.0), ("۶/۳ ساعت", 0.0)])

    def test_percent_sign_and_word_are_the_same(self):
        # peval-hard-math-001; gpt-5.
        self.assert_scores(_record("exact", ["4 درصد کاهش"]), [("۴٪ کاهش", 1.0)])

    def test_dates_and_times_are_not_fractions(self):
        self.assert_scores(
            _record("exact", ["2026-10-07"]), [("2026/10/7", 1.0), ("2026/7/10", 0.0)]
        )
        self.assert_scores(_record("exact", ["9:30"]), [("ساعت ۰۹:۳۰", 1.0), ("930", 0.0)])

    def test_only_the_final_answer_counts(self):
        # peval-practical-numbers-003; claude-sonnet-5.5-medium. The right date only comes up
        # on the way to a wrong one.
        reply = (
            "نکته: ۱ فروردین ۱۴۰۴ برابر ۲۰ مارس ۲۰۲۵ است. پس ۳۰ اسفند ۱۴۰۳ برابر ۱۹ مارس "
            "۲۰۲۵ است.\n\n۱۹ مارس ۲۰۲۵"
        )
        self.assert_scores(_record("exact", ["20 مارس 2025"]), [(reply, 0.0)])
        self.assert_scores(_record("exact", ["19 مارس 2025"]), [(reply, 1.0)])

    def test_reasoning_before_the_answer_is_fine(self):
        # peval-hard-math-022; claude-opus-5.5-low.
        reply = (
            "Sum of the five numbers: 5 × 20 = 100. Removing 15 leaves 85, and 85 / 4 = 21.25."
            "\n\nمیانگین چهار عدد باقی‌مانده ۲۱٫۲۵ است."
        )
        self.assert_scores(_record("exact", ["21.25"]), [(reply, 1.0)])

    def test_an_answer_may_come_before_its_explanation(self):
        # Made up: common in smaller chat models.
        explained = "**۲۵ سال**\n\nتوضیح: اگر x سال بگذرد، سن پدر دو برابر سن پسر می‌شود."
        self.assert_scores(_record("exact", ["25"]), [(explained, 1.0)])
        closing = "تهران\n\nسوال دیگری هم دارید؟"
        self.assert_scores(_record("exact", ["تهران"]), [(closing, 1.0)])

    def test_a_changed_mind_overrules_the_first_line(self):
        # Made up.
        self.assert_scores(
            _record("exact", ["25"]),
            [
                ("۲۵\n\nصبر کنید، دوباره:\n\n۳۰ سال", 0.0),
                ("۳۰\n\nصبر کنید، دوباره:\n\n۲۵ سال", 1.0),
                ("شاید ۲۵ سال\n\nنه، بیشتر است", 0.0),
            ],
        )

    def test_an_explicit_final_answer_decides_alone(self):
        # Made up.
        self.assert_scores(
            _record("exact", ["25"]),
            [
                ("**پاسخ نهایی:** ۲۵ سال\n\nیعنی وقتی پدر ۶۰ ساله است", 1.0),
                ("ابتدا ۲۵ به نظر می‌رسد.\nپاسخ نهایی: ۳۰", 0.0),
            ],
        )

    def test_spacing_is_not_spelling(self):
        # peval-public-shortqa-023; ten runs wrote the usual spelling and scored 0.
        self.assert_scores(
            _record("exact", ["سی و سه پل"]),
            [
                ("سی‌وسه‌پل", 1.0),
                ("سی‌وسه‌پل (پل الله‌وردی‌خان)", 1.0),
                # claude-sonnet-4-6 names two bridges.
                ("پل خواجو و پل سی‌وسه‌پل (الله‌وردی‌خان)", 0.0),
            ],
        )
        self.assert_scores(_record("exact", ["10"]), [("1 0", 0.0)])

    def test_offering_alternatives_is_not_an_answer(self):
        self.assert_scores(
            _record("exact", ["تهران"]),
            [("تهران یا اصفهان", 0.0), ("اصفهان یا تهران", 0.0), ("شهر تهران است.", 1.0)],
        )
        self.assert_scores(_record("exact", ["20"]), [("۱۰، ۲۰ یا ۳۰", 0.0)])
        # Two accepted forms of the same answer are fine.
        self.assert_scores(_record("exact", ["8/3", "2.67"]), [("۸/۳ یا ۲٫۶۷ ساعت", 1.0)])
        # peval-challenge-multihop-019; «یا» in parentheses gives another name.
        self.assert_scores(_record("exact", ["باجناق"]), [("هم‌داماد (یا «باجناق»)", 1.0)])

    def test_canonical_tokens(self):
        for text, tokens in [
            ("۲۲۰٬۰۰۰ تومان", ["220000", "تومان"]),
            ("۱٬۲۵۰٬۰۰۰", ["1250000"]),
            ("۳٫۵۰", ["3.5"]),
            ("12−5=7", ["12-5", "7"]),
            ("کووید-۱۹", ["کووید", "19"]),
            ("۲۱٫۲۵.", ["21.25"]),
        ]:
            with self.subTest(text):
                self.assertEqual(tokenize_answer(text), tokens)


class MultipleChoiceTests(ScoringV2Case):
    def test_invisible_characters_do_not_hide_a_label(self):
        # peval-practical-pragmatics-017, peval-hard-reasoning-022, and
        # peval-public-knowledge-029; Claude Opus 5.5.
        choices = ["یک", "دو", "سه", "چهار"]
        self.assert_scores(
            _record("mcq", "سه", choices, answer_index=2), [("\u200b**پ**", 1.0), ("پ", 1.0)]
        )
        self.assert_scores(_record("mcq", "دو", choices, answer_index=1), [("\ufe0f\u200dب", 1.0)])
        self.assert_scores(_record("mcq", "یک", choices, answer_index=0), [("<br>الف", 1.0)])

    def test_two_options_are_no_answer(self):
        # peval-hard-reasoning-003; claude-sonnet-4-6 scored 1.0 with «الف و ب».
        record = _record("mcq", "یک", ["یک", "دو", "سه", "چهار"], answer_index=0)
        self.assert_scores(record, [("الف و ب", 0.0), ("گزینه الف یا ب", 0.0), ("الف) یک", 1.0)])

    def test_an_option_inside_a_longer_option_is_not_a_second_answer(self):
        # peval-public-knowledge-027; claude-haiku-5.5-medium answered «پانزده», the text of the
        # right option, and scored 0.0 because the option «ده» is part of that word.
        record = _record("mcq", "پانزده", ["پنج", "ده", "پانزده", "بیست"], answer_index=2)
        self.assert_scores(
            record, [("پانزده", 1.0), ("پانزده دقیقه", 1.0), ("ده", 0.0), ("ده یا پانزده", 0.0)]
        )


class InstructionTests(ScoringV2Case):
    def test_a_zwnj_compound_is_one_word(self):
        # peval-practical-creative-013; claude-sonnet-5.5-high wrote exactly six words.
        record = _record("instruction", {"word_initial": "ب", "min_words": 6, "max_words": 6})
        self.assert_scores(
            record,
            [
                ("بچه‌های بازیگوش بالاخره بستنی بزرگ بخریدند.", 1.0),
                ("بچه‌های بازیگوش بالاخره بستنی بزرگ بزرگ بخریدند.", 0.0),
            ],
        )

    def test_dashes_and_emoji_are_not_words(self):
        record = _record("instruction", {"max_words": 3})
        self.assert_scores(record, [("عیدت مبارک – رفیق 🌸", 1.0), ("عیدت مبارک رفیق جان", 0.0)])

    def test_suffix_ignores_closing_punctuation(self):
        # peval-public-instruction-004; claude-opus-4-7.
        record = _record("instruction", {"required_prefix": "کتاب", "required_suffix": "است"})
        self.assert_scores(
            record,
            [
                ("کتاب بهترین همنشین انسان در تنهایی است.", 1.0),
                ("کتاب بهترین همنشین انسان است در تنهایی.", 0.0),
                ("کتاب همیشه با ما روراست.", 0.0),
            ],
        )

    def test_a_punctuation_suffix_is_still_required(self):
        # peval-practical-creative-025; claude-opus-5.5-low.
        record = _record("instruction", {"required_suffix": "؟"})
        self.assert_scores(
            record,
            [
                ("**سبقت حلزون‌ها از خودروها در ترافیک تهران؟**", 1.0),
                ("**سبقت حلزون‌ها از خودروها در ترافیک تهران**", 0.0),
            ],
        )

    def test_prefix_ignores_markdown_but_not_a_title(self):
        # peval-hard-instruction-026 (claude-sonnet-5.5-high) and -001 (claude-haiku-4-5).
        self.assert_scores(
            _record("instruction", {"required_prefix": "هشدار"}),
            [("**هشدار:** ارسال اطلاعات حساس با ایمیل خطرناک است.", 1.0)],
        )
        self.assert_scores(
            _record("instruction", {"required_prefix": "نتیجه:"}),
            [
                ("**نتیجه:** مطالعه گروهی مفید است.", 1.0),
                ("نتیجه مطالعه گروهی خوب است.", 0.0),
                ("# مزایای مطالعه گروهی\n\nنتیجه: مطالعه گروهی مفید است.", 0.0),
            ],
        )

    def test_forbidden_words_match_as_words(self):
        # peval-hard-instruction-016 (gpt-5-mini) and -015 (claude-opus-5.5-medium).
        self.assert_scores(
            _record("instruction", {"forbidden": ["حتما"]}),
            [("مرورگر را از خطرات احتمالی حفظ کنید.", 1.0), ("حتماً مرورگر را به‌روز کنید.", 0.0)],
        )
        self.assert_scores(
            _record("instruction", {"forbidden": ["بد"]}),
            [("بدین‌وسیله از زحمات شما سپاسگزارم.", 1.0), ("نمره‌ی بد نگرفتم.", 0.0)],
        )
        # Endings still count, and so do digits and punctuation anywhere.
        self.assert_scores(
            _record("instruction", {"forbidden": ["کوبید", "5", "؟"]}),
            [
                ("آب در هاون کوبیدن است.", 0.0),
                ("سال ۱۴۰۵", 0.0),
                ("چرا؟", 0.0),
                ("بیهوده است", 1.0),
            ],
        )


class SentenceShapeTests(ScoringV2Case):
    def test_an_explained_sentence_is_judged_alone(self):
        # peval-challenge-wordplay-003; claude-opus-5.5-low. No run could pass this item.
        reply = (
            "**او نان تازه برایم فرستاد.**\n\n- او: ۲ حرف\n- نان: ۳ حرف\n- تازه: ۴ حرف\n"
            "- برایم: ۵ حرف\n- فرستاد: ۶ حرف"
        )
        record = _record("instruction", {"word_length_step": 1, "min_words": 5})
        self.assert_scores(record, [(reply, 1.0), (reply.replace("تازه", "داغ"), 0.0)])

    def test_an_unmarked_sentence_before_a_check_is_judged_alone(self):
        # peval-practical-creative-013; claude-sonnet-5.5-medium.
        reply = "بهار بی‌بهانه بر بام بابا بارید.\n\nبررسی: بهار (۱)، بی‌بهانه (۲)، بر (۳)"
        record = _record("instruction", {"word_initial": "ب", "min_words": 6, "max_words": 6})
        self.assert_scores(record, [(reply, 1.0)])

    def test_naming_the_forbidden_letter_is_allowed_in_the_note(self):
        # peval-practical-creative-007; claude-opus-5.5-high.
        reply = (
            "**بحر نیلگون هر صبح موج سفید و خروشنده به سوی شن می‌فرستد.**\n\n"
            "(۱۲ کلمه، بدون «ا» و «آ»)"
        )
        record = _record("instruction", {"forbidden_chars": ["ا", "آ"], "min_words": 8})
        self.assert_scores(record, [(reply, 1.0), (reply.replace("بحر", "دریا"), 0.0)])

    def test_a_label_before_the_sentence_is_not_a_word_of_it(self):
        # peval-challenge-wordplay-001; claude-haiku-5.5-low and claude-haiku-5.5-high.
        record = _record("instruction", {"word_palindrome": True, "min_words": 5})
        self.assert_scores(
            record,
            [
                (
                    "**جمله:** «تو با من، من با تو»\n\nکلمه‌ها را از آخر به اول بخوانی: "
                    "«تو با من، من با تو»، یعنی همان جمله. این جمله ۶ کلمه دارد.",
                    1.0,
                ),
                (
                    "**جمله:** «او به خانه رفت و رفت خانه به او»\n\n**کلمه‌ها از آخر به اول:** "
                    "او، به، خانه، رفت، و، رفت، خانه، به، او، که همان جمله اصلی است.",
                    1.0,
                ),
                # Made up: a wrong sentence stays wrong, and two labelled drafts are not one answer.
                ("**جمله:** «تو با من، من با او»", 0.0),
                ("جمله: گل سرخ است گل\nجمله: باران بارید و بارید باران", 0.0),
            ],
        )
        # peval-challenge-wordplay-003; claude-haiku-5.5-xhigh.
        reply = (
            "**جمله:** ما نان تازه امروز خوردیم.\n\n**شمارش حروف:** ما (۲) ← نان (۳) ← تازه (۴) "
            "← امروز (۵) ← خوردیم (۶)"
        )
        record = _record("instruction", {"word_length_step": 1, "min_words": 5})
        self.assert_scores(record, [(reply, 1.0), (reply.replace("تازه امروز", "امروز"), 0.0)])

    def test_several_drafts_are_not_one_answer(self):
        # Made up from peval-challenge-wordplay-001: a right draft among wrong ones.
        reply = "**گل سرخ است گل**\n\nدرست نیست.\n\n**باران بارید و بارید باران**"
        record = _record("instruction", {"word_palindrome": True, "min_words": 5})
        self.assert_scores(record, [(reply, 0.0), ("باران بارید و بارید باران", 1.0)])

    def test_items_that_fix_the_lines_keep_the_whole_reply(self):
        # peval-practical-creative-001 forbids any title or explanation.
        record = _record("instruction", {"line_count": 2, "forbidden_chars": ["ر"]})
        self.assert_scores(
            record, [("گل آمد\nبهانه شد", 1.0), ("گل آمد\nبهانه شد\n\nتوضیح: دو سطر", 0.0)]
        )


if __name__ == "__main__":
    unittest.main()
