#!/usr/bin/env python3
"""Mechanical quality validator for Persian Eval JSONL datasets.

Runs in CI on every push and is also exposed for local use:

    python scripts/validate_dataset.py data/persian_eval_v1.*.jsonl

It enforces rules described in CONTRIBUTING_DATASET.md section 6.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path

# Allow `python scripts/validate_dataset.py …` without an editable install.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from persian_eval.dataset import (  # noqa: E402
    DatasetRecord,
    content_hash,
    load_records,
    rubric_checks,
)
from persian_eval.normalize import normalize_persian, strip_punctuation, tokenize  # noqa: E402
from persian_eval.rubric import calibration_problems  # noqa: E402
from persian_eval.scoring import score_record  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
# Written by `persian-eval judge --calibrate`: what the judges said about the worked answers.
CALIBRATION = ROOT / "data" / "kucheh_calibration.json"

PUBLIC_TRACKS = {"knowledge", "short_qa", "reading", "instruction", "culture"}
HARD_TRACKS = {
    "hard_reasoning",
    "hard_math",
    "hard_reading",
    "hard_instruction",
    "hard_culture",
}
DEV_TRACKS = PUBLIC_TRACKS  # dev mirrors public tracks at smaller scale.
PRACTICAL_TRACKS = {
    "practical_writing",
    "practical_editing",
    "practical_numbers",
    "practical_extraction",
    "practical_pragmatics",
    "practical_creative",
}

CHALLENGE_TRACKS = {
    "challenge_premise",
    "challenge_grounding",
    "challenge_ambiguity",
    "challenge_multihop",
    "challenge_wordplay",
}
KUCHEH_TRACKS = {
    "kucheh_message",
    "kucheh_rewrite",
    "kucheh_summary",
    "kucheh_translate",
    "kucheh_hesab",
    "kucheh_advice",
}
# Splits whose track names are `<split>_<id token>`.
PREFIXED_SPLITS = {"practical", "challenge", "kucheh"}

PER_SPLIT_TRACKS: dict[str, set[str]] = {
    "dev": DEV_TRACKS,
    "public_eval": PUBLIC_TRACKS,
    "hard": HARD_TRACKS,
    "practical": PRACTICAL_TRACKS,
    "challenge": CHALLENGE_TRACKS,
    "kucheh": KUCHEH_TRACKS,
}

# Minimum number of items per (split, track). dev is intentionally tiny;
# the real benchmark splits must have enough items to reduce per-track
# noise below ±15% with bootstrap confidence intervals.
PER_TRACK_MIN: dict[str, int] = {
    "dev": 2,
    "public_eval": 20,
    "hard": 20,
    "practical": 20,
    "challenge": 20,
    "kucheh": 20,
}

# Minimum prompt length per track (in characters of the normalized prompt).
PROMPT_MIN_CHARS: dict[str, int] = {
    "knowledge": 12,
    "short_qa": 8,
    "reading": 60,
    "instruction": 30,
    "culture": 12,
    "hard_reasoning": 30,
    "hard_math": 30,
    "hard_reading": 70,
    "hard_instruction": 40,
    "hard_culture": 20,
    "practical_writing": 60,
    "practical_editing": 40,
    "practical_numbers": 25,
    "practical_extraction": 80,
    "practical_pragmatics": 30,
    "practical_creative": 30,
    "challenge_premise": 25,
    "challenge_grounding": 80,
    "challenge_ambiguity": 25,
    "challenge_multihop": 25,
    "challenge_wordplay": 25,
    **dict.fromkeys(KUCHEH_TRACKS, 40),
}

ID_PATTERN = re.compile(
    r"^peval-(dev|public|hard|practical|challenge|kucheh)-([a-z]+)-(\d{3,})$"
)
# Some legacy IDs spell tracks without an underscore (e.g. `shortqa` for
# `short_qa`). The mapping below is the source of truth for id-token →
# canonical track name within a split.
ID_TRACK_ALIASES: dict[str, str] = {
    "knowledge": "knowledge",
    "shortqa": "short_qa",
    "reading": "reading",
    "instruction": "instruction",
    "culture": "culture",
    "reasoning": "hard_reasoning",
    "math": "hard_math",
}
ARABIC_LETTER_RE = re.compile(r"[يكةؤإأ]")
READING_LEAD = "متن را بخوان"

# Rules an instruction prompt states, as they read after normalize_persian().
NUMBER_WORDS = {
    word: number
    for number, word in enumerate(
        "یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده".split(), start=1
    )
}
_COUNT = rf"(\d+|{'|'.join(NUMBER_WORDS)})"
_WORDS = r" ?(?:کلمه|واژه)"
WORD_RANGE_RE = re.compile(rf"بین {_COUNT} (?:تا|و) {_COUNT}{_WORDS}")
WORD_EXACT_RE = re.compile(rf"دقیقا {_COUNT}{_WORDS}")
WORD_MAX_RE = re.compile(rf"(?:حداکثر|بیشتر از) {_COUNT}{_WORDS}")
WORD_MIN_RE = re.compile(rf"(?:حداقل|دست کم) {_COUNT}{_WORDS}")
_QUOTED = r"((?:«[^»]+»(?: یا | و |، )?)+)"
FORBIDDEN_WORD_RES = (
    re.compile(rf"نباید (?:شامل )?(?:کلمه|واژه)(?: ها)?(?: ?ی)? {_QUOTED}"),
    re.compile(rf"(?:کلمه|واژه)(?: ها)?(?: ?ی)? {_QUOTED} ?استفاده نکن"),
)
OPENING_RE = re.compile(rf"با (?:کلمه |عبارت )?{_QUOTED} ?(?:شروع|آغاز)")
ENDING_RE = re.compile(rf"با (?:کلمه |عبارت )?{_QUOTED} ?(?:تمام شود|پایان یابد)")
# A minimum the question does not state may only keep out token answers such as «ممنون».
MAX_UNSTATED_MINIMUM = 10


class DatasetQualityError(ValueError):
    """Raised when a mechanical quality check fails."""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", help="JSONL files to validate")
    parser.add_argument(
        "--strict-min-count",
        action="store_true",
        help="Fail if any (split, track) bucket is below its minimum (default: warn only).",
    )
    args = parser.parse_args(argv)

    records = load_records(args.paths)
    errors: list[str] = []
    warnings: list[str] = []

    errors.extend(check_id_format(records))
    errors.extend(check_split_track_consistency(records))
    errors.extend(check_arabic_letters(records))
    errors.extend(check_no_answer_leakage(records))
    errors.extend(check_choice_leakage(records))
    errors.extend(check_mcq_structure(records))
    errors.extend(check_instruction_structure(records))
    errors.extend(check_word_limits(records))
    errors.extend(check_stated_wording(records))
    errors.extend(check_reading_scoring(records))
    errors.extend(check_review_still_applies(records))
    errors.extend(check_json_structure(records))
    errors.extend(check_rubric_items(records))
    errors.extend(check_reference_responses(records))
    errors.extend(check_prompt_lengths(records))
    calibration_errors, calibration_warnings = check_rubric_calibration(records)
    errors.extend(calibration_errors)
    warnings.extend(calibration_warnings)

    count_messages = check_per_track_counts(records)
    if args.strict_min_count:
        errors.extend(count_messages)
    else:
        warnings.extend(count_messages)

    warnings.extend(check_answer_position_skew(records))

    for warning in warnings:
        print(f"warn: {warning}", file=sys.stderr)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)

    print(
        f"validate_dataset | records={len(records)} | "
        f"errors={len(errors)} | warnings={len(warnings)}",
        file=sys.stderr,
    )
    return 1 if errors else 0


def check_id_format(records: Iterable[DatasetRecord]) -> list[str]:
    errors: list[str] = []
    for record in records:
        match = ID_PATTERN.match(record.id)
        if not match:
            errors.append(f"{record.id}: id must match peval-{{split}}-{{track}}-{{NNN}}")
            continue
        split_token, track_token, _ = match.groups()
        expected_split = {
            "dev": "dev",
            "public": "public_eval",
            "hard": "hard",
            "practical": "practical",
            "challenge": "challenge",
            "kucheh": "kucheh",
        }[split_token]
        if record.split != expected_split:
            errors.append(
                f"{record.id}: id split token {split_token!r} does not match "
                f"row split {record.split!r}"
            )
        # Track token may be a prefix subset of the actual track (e.g. id uses
        # `knowledge` while the row track is `knowledge`). Just require that
        # the id token be contained in the row track for hard rows
        # (e.g. `peval-hard-reasoning-001` for track `hard_reasoning`).
        canonical_track = _resolve_track_alias(track_token, expected_split)
        if expected_split == "hard" and not record.track.startswith("hard_"):
            errors.append(f"{record.id}: hard split rows require a hard_* track")
        elif expected_split in PREFIXED_SPLITS and record.track != f"{expected_split}_{track_token}":
            errors.append(
                f"{record.id}: id track token {track_token!r} does not match "
                f"row track {record.track!r}"
            )
        elif canonical_track and canonical_track != record.track:
            errors.append(
                f"{record.id}: id track token {track_token!r} resolves to "
                f"{canonical_track!r}, does not match row track {record.track!r}"
            )
    return errors


def check_split_track_consistency(records: Iterable[DatasetRecord]) -> list[str]:
    errors: list[str] = []
    for record in records:
        allowed = PER_SPLIT_TRACKS.get(record.split)
        if allowed is None:
            errors.append(f"{record.id}: unknown split {record.split!r}")
            continue
        if record.track not in allowed:
            errors.append(
                f"{record.id}: track {record.track!r} not allowed in split {record.split!r}"
            )
    return errors


def check_arabic_letters(records: Iterable[DatasetRecord]) -> list[str]:
    errors: list[str] = []
    for record in records:
        if ARABIC_LETTER_RE.search(record.prompt):
            errors.append(f"{record.id}: prompt contains Arabic letter (use Persian ی/ک/ه)")
        for choice in record.choices or []:
            if ARABIC_LETTER_RE.search(choice):
                errors.append(f"{record.id}: choice contains Arabic letter")
                break
    return errors


def check_no_answer_leakage(records: Iterable[DatasetRecord]) -> list[str]:
    errors: list[str] = []
    for record in records:
        scoring = record.metadata.get("scoring")
        # MCQ items: the answer text is by construction one of the choices
        # and the choice-leakage check covers that. Skip here to avoid
        # double-flagging puzzle prompts that legitimately mention choice
        # text (liar/truth, ordering, etc.).
        if scoring not in {"exact", "f1"}:
            continue
        if record.track in {"reading", "hard_reading", "challenge_grounding"}:
            # Reading answers come from the passage by design.
            continue
        prompt_tokens = tokenize(record.prompt)
        for accepted in _iter_accepted_strings(record.answer):
            answer_tokens = tokenize(accepted)
            if len(answer_tokens) < 1:
                continue
            joined = "".join(answer_tokens)
            if len(joined) < 3:
                continue
            if _contains_subsequence(prompt_tokens, answer_tokens):
                errors.append(
                    f"{record.id}: answer tokens {answer_tokens!r} appear verbatim in prompt"
                )
                break
    return errors


def check_choice_leakage(records: Iterable[DatasetRecord]) -> list[str]:
    errors: list[str] = []
    for record in records:
        if not record.choices:
            continue
        if READING_LEAD in record.prompt:
            continue
        prompt_tokens = tokenize(record.prompt)
        # The correct answer's text appearing in prompt is the only real
        # leak; siblings in choices repeating prompt words is fine for
        # logic puzzles. We compare against the canonical answer choice.
        answer_index = record.metadata.get("answer_index")
        if not isinstance(answer_index, int) or answer_index >= len(record.choices):
            continue
        choice_tokens = tokenize(record.choices[answer_index])
        if len(choice_tokens) < 2:
            # Single-token choices (e.g. اعداد) are too short to flag
            # without false positives in puzzle prompts.
            continue
        if _contains_subsequence(prompt_tokens, choice_tokens):
            errors.append(
                f"{record.id}: correct choice tokens {choice_tokens!r} appear verbatim in prompt"
            )
    return errors


def _contains_subsequence(haystack: list[str], needle: list[str]) -> bool:
    if not needle or len(needle) > len(haystack):
        return False
    for index in range(len(haystack) - len(needle) + 1):
        if haystack[index : index + len(needle)] == needle:
            return True
    return False


def check_mcq_structure(records: Iterable[DatasetRecord]) -> list[str]:
    errors: list[str] = []
    for record in records:
        if record.metadata.get("scoring") != "mcq":
            continue
        choices = record.choices or []
        if not 3 <= len(choices) <= 5:
            errors.append(f"{record.id}: mcq must have 3–5 choices, got {len(choices)}")
            continue
        normalized = [strip_punctuation(choice) for choice in choices]
        if len(set(normalized)) != len(normalized):
            errors.append(f"{record.id}: mcq choices must be unique after normalization")
            continue
        answer_index = record.metadata.get("answer_index")
        if isinstance(answer_index, int):
            if answer_index >= len(choices):
                errors.append(f"{record.id}: answer_index out of range")
                continue
            answer_choice = strip_punctuation(choices[answer_index])
            answer_text = strip_punctuation(_canonical_answer(record.answer))
            if answer_text and answer_text != answer_choice:
                errors.append(
                    f"{record.id}: answer text does not match choices[answer_index]"
                )
    return errors


def check_instruction_structure(records: Iterable[DatasetRecord]) -> list[str]:
    errors: list[str] = []
    for record in records:
        if record.metadata.get("scoring") != "instruction":
            continue
        if not isinstance(record.answer, dict):
            errors.append(f"{record.id}: instruction answer must be an object")
            continue
        active = [key for key in INSTRUCTION_KEYS if key in record.answer]
        unknown = sorted(set(record.answer) - set(INSTRUCTION_KEYS))
        if unknown:
            errors.append(f"{record.id}: unknown instruction constraint(s): {unknown}")
        if not active:
            errors.append(f"{record.id}: instruction item has no active constraints")
            continue
        min_words = record.answer.get("min_words")
        max_words = record.answer.get("max_words")
        if (
            isinstance(min_words, int)
            and isinstance(max_words, int)
            and min_words > max_words
        ):
            errors.append(f"{record.id}: min_words > max_words")
    return errors


def stated_word_limits(prompt: str) -> tuple[int | None, int | None]:
    """The minimum and maximum number of words a prompt asks for."""

    text = normalize_persian(prompt)

    def number(match: re.Match[str], group: int = 1) -> int:
        return NUMBER_WORDS.get(match[group]) or int(match[group])

    if match := WORD_RANGE_RE.search(text):
        return number(match), number(match, 2)
    if match := WORD_EXACT_RE.search(text):
        return number(match), number(match)
    low, high = WORD_MIN_RE.search(text), WORD_MAX_RE.search(text)
    return number(low) if low else None, number(high) if high else None


def check_word_limits(records: Iterable[DatasetRecord]) -> list[str]:
    """The key enforces the word limits that the question states, no more and no less."""

    errors: list[str] = []
    for record in records:
        # `words_per_line` items state a number per line, not for the whole reply.
        if record.metadata.get("scoring") != "instruction" or "words_per_line" in record.answer:
            continue
        stated_min, stated_max = stated_word_limits(record.prompt)
        minimum, maximum = record.answer.get("min_words"), record.answer.get("max_words")
        if maximum != stated_max:
            errors.append(
                f"{record.id}: max_words is {maximum}, but the question states {stated_max}"
            )
        if stated_min is not None and minimum != stated_min:
            errors.append(
                f"{record.id}: min_words is {minimum}, but the question states {stated_min}"
            )
        if stated_min is None and (minimum or 0) > MAX_UNSTATED_MINIMUM:
            errors.append(f"{record.id}: min_words {minimum} is not stated in the question")
    return errors


def check_stated_wording(records: Iterable[DatasetRecord]) -> list[str]:
    """Words, openings, and endings in the question and in the key are the same ones."""

    errors: list[str] = []
    for record in records:
        if record.metadata.get("scoring") != "instruction":
            continue
        text, key = normalize_persian(record.prompt), record.answer
        rules = [
            ("forbids", FORBIDDEN_WORD_RES, ["forbidden"]),
            ("asks for the opening", (OPENING_RE,), ["required_prefix", "starts_with"]),
            (
                "asks for the ending",
                (ENDING_RE,),
                ["required_suffix", "ends_with", "lines_end_with", "word_final"],
            ),
        ]
        for verb, patterns, fields in rules:
            enforced = {strip_punctuation(v) for f in fields for v in _flat(key.get(f))}
            quoted = {
                strip_punctuation(word)
                for pattern in patterns
                for match in pattern.finditer(text)
                for word in re.findall(r"«([^»]+)»", match[1])
            }
            for word in sorted(quoted - enforced):
                if not any(word.startswith(entry) or word in entry for entry in enforced if entry):
                    errors.append(f"{record.id}: the question {verb} «{word}», the key does not")
        # The corrected spelling is the answer of an editing item, so it is not in its prompt.
        if record.track != "practical_editing":
            squeezed = strip_punctuation(text).replace(" ", "")
            for word in _flat(key.get("required_keywords")):
                if strip_punctuation(word).replace(" ", "") not in squeezed:
                    errors.append(f"{record.id}: the key requires «{word}», the question does not")
    return errors


def _flat(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)] if value is not None else []


def check_reading_scoring(records: Iterable[DatasetRecord]) -> list[str]:
    """Reading answers are free text, so they are scored by key ideas with worked examples."""

    errors: list[str] = []
    for record in records:
        scoring = record.metadata.get("scoring")
        if record.track in {"reading", "hard_reading"} and scoring != "concepts":
            errors.append(f"{record.id}: reading items use concepts scoring, not {scoring}")
        if scoring == "concepts":
            for name in ("reference_response", "wrong_response"):
                if not record.metadata.get(name):
                    errors.append(f"{record.id}: concepts items need metadata.{name}")
    return errors


def check_review_still_applies(records: Iterable[DatasetRecord]) -> list[str]:
    """An accepted item still has the question, options, and key that were accepted."""

    errors: list[str] = []
    for record in records:
        review = record.metadata.get("review") or {}
        if review.get("status") == "accepted" and review.get("approved") != content_hash(record):
            errors.append(
                f"{record.id}: changed after it was accepted; set status to pending_review, or "
                f"approve it again with review.approved = {content_hash(record)!r}"
            )
    return errors


INSTRUCTION_KEYS = (
    "required_keywords",
    "forbidden",
    "min_words",
    "max_words",
    "required_prefix",
    "required_suffix",
    "required_any",
    "forbidden_chars",
    "required_exact",
    "forbidden_exact",
    "starts_with",
    "ends_with",
    "line_count",
    "line_initials",
    "lines_end_with",
    "distinct_line_endings",
    "words_per_line",
    "word_initial",
    "word_final",
    "word_palindrome",
    "letter_palindrome",
    "min_letters",
    "word_length_step",
)


def check_json_structure(records: Iterable[DatasetRecord]) -> list[str]:
    errors: list[str] = []
    scalar = (str, int, float, bool, type(None))
    for record in records:
        if record.metadata.get("scoring") != "json":
            continue
        for key, value in record.answer.items():
            options = value if isinstance(value, list) else [value]
            if not options or not all(isinstance(option, scalar) for option in options):
                errors.append(
                    f"{record.id}: json field {key!r} must be a scalar or a list of scalars"
                )
    return errors


RUBRIC_CHECK_ID_RE = re.compile(r"[a-z][a-z0-9_]*")
RUBRIC_MIN_CHECKS, RUBRIC_MAX_CHECKS = 4, 8


def check_rubric_items(records: Iterable[DatasetRecord]) -> list[str]:
    """A checklist item can be judged, and comes with the two answers that test its checklist.

    The reference answer is meant to meet every check and the flawed one to fail the checks
    named in ``wrong_checks``. Whether they do is for the judges to say (see
    ``check_rubric_calibration``); this only makes sure there is something to put to them.
    """

    errors: list[str] = []
    for record in records:
        if record.track in KUCHEH_TRACKS and record.metadata.get("scoring") != "rubric":
            errors.append(f"{record.id}: kucheh items use rubric scoring")
        if record.metadata.get("scoring") != "rubric":
            continue
        checks = rubric_checks(record)
        ids = [check["id"] for check in checks]
        if not RUBRIC_MIN_CHECKS <= len(checks) <= RUBRIC_MAX_CHECKS:
            errors.append(
                f"{record.id}: a checklist has {RUBRIC_MIN_CHECKS} to {RUBRIC_MAX_CHECKS} "
                f"checks, not {len(checks)}"
            )
        if not all(RUBRIC_CHECK_ID_RE.fullmatch(check_id) for check_id in ids):
            errors.append(f"{record.id}: check ids are lower-case words such as no_invent")
        if not any(check.get("must") for check in checks):
            errors.append(f"{record.id}: no check says what the reply cannot do without (must)")
        if any(ARABIC_LETTER_RE.search(check["text"]) for check in checks):
            errors.append(f"{record.id}: a check contains an Arabic letter (use Persian ی/ک/ه)")
        answers = [record.metadata.get(f"{name}_response") for name in ("reference", "wrong")]
        if not all(isinstance(answer, str) and answer.strip() for answer in answers):
            errors.append(f"{record.id}: needs a reference_response and a wrong_response")
        elif answers[0] == answers[1]:
            errors.append(f"{record.id}: the wrong_response is the reference_response")
        wrong_checks = record.metadata.get("wrong_checks")
        if not isinstance(wrong_checks, list) or not wrong_checks or set(wrong_checks) - set(ids):
            errors.append(
                f"{record.id}: wrong_checks names the checks that the wrong_response fails"
            )
    return errors


def check_rubric_calibration(
    records: Iterable[DatasetRecord], path: Path = CALIBRATION
) -> tuple[list[str], list[str]]:
    """Errors and warnings from the judges' verdicts on the worked answers of checklist items.

    Until the judges have been asked (no file yet) this only warns. From then on every item
    has to pass: its reference answer meets each check, its flawed answer fails the named
    ones, and both were judged as they read now.
    """

    rubric = [record for record in records if record.metadata.get("scoring") == "rubric"]
    if not rubric:
        return [], []
    if not path.exists():
        warning = (
            f"{len(rubric)} checklist items have not been put before the judges yet; "
            "run `persian-eval judge --calibrate` on their file"
        )
        return [], [warning]
    calibration = json.loads(path.read_text(encoding="utf-8"))
    return calibration_problems(rubric, calibration), []


def check_reference_responses(records: Iterable[DatasetRecord]) -> list[str]:
    """A reference response gets a perfect score, and a wrong response does not.

    This proves instruction constraints are jointly satisfiable, that answer keys parse the
    way the author intended, and that a plausible mistake is told apart.
    """

    errors: list[str] = []
    for record in records:
        if record.metadata.get("scoring") == "rubric":
            continue  # Its worked answers are put before the judges, not a scorer.
        reference = record.metadata.get("reference_response")
        if reference is not None:
            score, details = score_record(record, str(reference))
            if score != 1.0:
                errors.append(f"{record.id}: reference_response scores {score:.3f}: {details}")
        wrong = record.metadata.get("wrong_response")
        if wrong is not None and score_record(record, str(wrong))[0] == 1.0:
            errors.append(f"{record.id}: wrong_response gets a perfect score")
    return errors


def check_prompt_lengths(records: Iterable[DatasetRecord]) -> list[str]:
    errors: list[str] = []
    for record in records:
        minimum = PROMPT_MIN_CHARS.get(record.track)
        if minimum is None:
            continue
        normalized = normalize_persian(record.prompt)
        if len(normalized) < minimum:
            errors.append(
                f"{record.id}: prompt too short for track {record.track!r} "
                f"({len(normalized)} < {minimum} chars)"
            )
    return errors


def check_per_track_counts(records: list[DatasetRecord]) -> list[str]:
    bucket: dict[tuple[str, str], int] = defaultdict(int)
    for record in records:
        bucket[(record.split, record.track)] += 1
    present_splits = {record.split for record in records}
    messages: list[str] = []
    for split, tracks in PER_SPLIT_TRACKS.items():
        if split not in present_splits:
            continue
        minimum = PER_TRACK_MIN.get(split, 0)
        for track in tracks:
            count = bucket.get((split, track), 0)
            if count < minimum:
                messages.append(
                    f"split={split!r} track={track!r}: {count} items "
                    f"(< minimum {minimum})"
                )
    return messages


def check_answer_position_skew(records: Iterable[DatasetRecord]) -> list[str]:
    by_track: dict[str, Counter[int]] = defaultdict(Counter)
    for record in records:
        if record.metadata.get("scoring") != "mcq":
            continue
        index = record.metadata.get("answer_index")
        if isinstance(index, int):
            by_track[record.track][index] += 1
    messages: list[str] = []
    for track, counter in by_track.items():
        total = sum(counter.values())
        if total < 12:
            continue
        most_common_index, most_common_count = counter.most_common(1)[0]
        ratio = most_common_count / total
        if ratio > 0.5:
            messages.append(
                f"track={track!r}: answer position {most_common_index} "
                f"appears in {ratio:.0%} of items (> 50%)"
            )
    return messages


def _resolve_track_alias(token: str, expected_split: str) -> str | None:
    canonical = ID_TRACK_ALIASES.get(token)
    if canonical is None:
        return None
    if expected_split == "hard" and not canonical.startswith("hard_"):
        return f"hard_{canonical}" if f"hard_{canonical}" in HARD_TRACKS else canonical
    if expected_split != "hard" and canonical.startswith("hard_"):
        return None
    return canonical


def _iter_accepted_strings(answer: object) -> Iterable[str]:
    if isinstance(answer, list):
        for item in answer:
            if isinstance(item, str):
                yield item
    elif isinstance(answer, str):
        yield answer


def _canonical_answer(answer: object) -> str:
    if isinstance(answer, list):
        return next((item for item in answer if isinstance(item, str)), "")
    if isinstance(answer, str):
        return answer
    return ""


if __name__ == "__main__":
    raise SystemExit(main())
