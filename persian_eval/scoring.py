"""Deterministic scorers for Persian Eval v1."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from decimal import ROUND_HALF_UP, Decimal
from itertools import pairwise
from typing import Any

from .dataset import DatasetRecord
from .normalize import (
    DECIMAL_RE,
    DIGITS,
    normalize_keep_zwnj,
    normalize_persian,
    strip_punctuation,
    strip_punctuation_keep_zwnj,
    tokenize,
    tokenize_answer,
)

# Stored in every result. Raise it when a change here can move a published score, then
# rescore the results: scores from different versions are not comparable.
#   1: up to December 2026 (results without the field)
#   2: word limits count a ZWNJ compound once; short answers compare numbers as numbers and
#      only where the reply states its answer; explanations no longer fail word-shape items
SCORING_VERSION = 2

DEFAULT_LABELS = ["الف", "ب", "پ", "ت", "ث", "ج", "چ", "ح"]

# Leading list markers, numbering, quotes, and markdown that may precede the
# first real letter of a line (acrostic checks look past them).
LINE_MARKER_RE = re.compile(r"^[\s\d\-\*•#>\.\)\(:،؛«»\"'`_~|\[\]]+")
# Some replies carry an HTML line break, which would otherwise glue "br" to the answer.
LINE_BREAK_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)


def score_record(record: DatasetRecord, prediction: str) -> tuple[float, dict[str, Any]]:
    scoring = record.metadata.get("scoring")
    prediction = LINE_BREAK_RE.sub("\n", str(prediction or ""))
    if scoring == "mcq":
        return score_mcq(record, prediction)
    if scoring == "exact":
        return score_exact(record, prediction)
    if scoring == "f1":
        return score_f1(record, prediction)
    if scoring == "concepts":
        return score_concepts(record, prediction)
    if scoring == "instruction":
        return score_instruction(record, prediction)
    if scoring == "json":
        return score_json(record, prediction)
    raise ValueError(f"Unsupported scoring type: {scoring}")


def score_mcq(record: DatasetRecord, prediction: str) -> tuple[float, dict[str, Any]]:
    labels = record.metadata.get("choice_labels") or DEFAULT_LABELS[: len(record.choices or [])]
    answer_index = record.metadata.get("answer_index")
    if answer_index is None:
        answer_index = _find_answer_index(record)
    predicted_index = None
    scored_candidate = ""
    for candidate in prediction_candidates(prediction):
        predicted_index = extract_choice_index(candidate, record.choices or [], labels)
        if predicted_index is not None or _names_two_options(candidate, labels):
            scored_candidate = candidate
            break
    score = 1.0 if predicted_index == answer_index else 0.0
    return score, {
        "predicted_index": predicted_index,
        "answer_index": answer_index,
        "scored_candidate": scored_candidate,
    }


def score_exact(record: DatasetRecord, prediction: str) -> tuple[float, dict[str, Any]]:
    """1.0 when the line that states the reply's answer gives an accepted answer."""

    accepted = _accepted_answers(record.answer)
    keys = [tokenize_answer(item) for item in accepted]
    lines = _answer_lines(prediction)
    for line, may_wrap in lines:
        match_kind = _match_answer(line, keys, may_wrap=may_wrap)
        if match_kind is not None:
            return 1.0, _exact_details(accepted, line, match_kind)
    return 0.0, _exact_details(accepted, lines[0][0] if lines else "", "none")


def _exact_details(accepted: list[str], line: str, match_kind: str) -> dict[str, Any]:
    return {
        "accepted": accepted,
        "normalized_prediction": " ".join(tokenize_answer(line)),
        "scored_candidate": line,
        "match_kind": match_kind,
    }


FINAL_ANSWER_RE = re.compile(
    r"(?:(?:پاسخ|جواب|نتیجه)\s*نهایی|final\s+answer)[\s*]*[:：][\s*]*(\S.*)|\\boxed\{([^{}]+)\}",
    re.IGNORECASE,
)
ANSWER_LABEL_RE = re.compile(r"^\W*(?:پاسخ|جواب|answer)\W*[:：]\s*", re.IGNORECASE)
PARENTHESES_RE = re.compile(r"\([^()]*\)")
SHORT_LINE_TOKENS = 8


def _answer_lines(prediction: str) -> list[tuple[str, bool]]:
    """Lines that state the reply's answer, each with whether it may wrap it in words.

    A number that only comes up on the way to another answer does not count, so the rest of
    a longer reply is not searched: an explicit "final answer" decides alone; otherwise the
    last line does. The first line counts too when it is the answer and nothing else, or
    when it is short and an explanation follows it.
    """

    text = strip_reasoning(prediction)
    marked = [first or second for first, second in FINAL_ANSWER_RE.findall(text)]
    if marked:
        return [(marked[-1].strip(), True)]
    lines = [line.strip() for line in text.splitlines() if tokenize_answer(line)]
    # A line in parentheses is a note on the answer.
    lines = [line for line in lines if tokenize_answer(PARENTHESES_RE.sub(" ", line))] or lines
    if len(lines) < 2:
        return [(line, True) for line in lines]
    last, first = lines[-1], ANSWER_LABEL_RE.sub("", lines[0])
    last_tokens, first_tokens = tokenize_answer(last), tokenize_answer(first)
    if len(last_tokens) > SHORT_LINE_TOKENS:
        return [(last, True), (first, len(first_tokens) <= SHORT_LINE_TOKENS)]
    if _has_number(last_tokens) and _has_number(first_tokens):
        return [(last, True)]  # A corrected number replaces the first one.
    return [(last, True), (first, False)]


def _has_number(tokens: list[str]) -> bool:
    return any(token[-1].isdigit() for token in tokens)


def _match_answer(line: str, keys: list[list[str]], *, may_wrap: bool) -> str | None:
    """How ``line`` gives one of the accepted ``keys``: exact, spacing, subsequence, or None."""

    tokens = tokenize_answer(line)
    if any(_same_tokens(key, tokens) for key in keys):
        return "exact"
    # Spacing is not spelling: «سی‌وسه‌پل» is «سی و سه پل».
    main = tokenize_answer(PARENTHESES_RE.sub(" ", line))
    if any(key and _squeeze(key) == _squeeze(main) for key in keys):
        return "spacing"
    if not may_wrap:
        return None
    in_main = [(at, at + len(key)) for key in keys for at in _find(main, key)]
    if in_main:
        stated = any(not _is_hedged(main, start, end, keys) for start, end in in_main)
        return "subsequence" if stated else None
    # Only inside parentheses: another name for the answer, as in «هم‌داماد (یا باجناق)».
    return "subsequence" if any(True for key in keys for _ in _find(tokens, key)) else None


def _is_hedged(tokens: list[str], start: int, end: int, keys: list[list[str]]) -> bool:
    """Whether tokens[start:end] is one of several options, as in «تهران یا اصفهان»."""

    if end < len(tokens) and tokens[end] == "یا":
        rest = tokens[end + 1 :]
        if not any(_same_tokens(key, rest[: len(key)]) for key in keys if key):
            return True
    if start > 1 and tokens[start - 1] == "یا":
        before = tokens[: start - 1]
        return not any(_same_tokens(key, before[-len(key) :]) for key in keys if key)
    return False


def _find(tokens: list[str], key: list[str]) -> Iterator[int]:
    """Positions where ``key`` occurs in ``tokens`` as a contiguous run."""

    if key:
        for start in range(len(tokens) - len(key) + 1):
            if _same_tokens(key, tokens[start : start + len(key)]):
                yield start


def _same_tokens(key: list[str], tokens: list[str]) -> bool:
    return len(key) == len(tokens) and all(map(_same_token, key, tokens))


def _same_token(key: str, token: str) -> bool:
    if key == token:
        return True
    if "." not in key:
        return False
    # Persian often writes the decimal point as a slash: «۳/۶ ساعت» is 3.6 hours.
    if token == key.replace(".", "/"):
        return True
    # More decimals than the key are fine if they round to it: 57.142857 for 57.14.
    places = len(key.partition(".")[2])
    if places < 2 or not DECIMAL_RE.fullmatch(token) or len(token.partition(".")[2]) <= places:
        return False
    return Decimal(token).quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP) == Decimal(key)


def _squeeze(tokens: list[str]) -> str:
    """Tokens without spaces; numbers stay delimited, so ``1 0`` never reads as ``10``."""

    return "".join(f"|{token}|" if token[-1].isdigit() else token for token in tokens)


def _contains_subsequence(haystack: list[str], needle: list[str]) -> bool:
    if not needle or len(needle) > len(haystack):
        return False
    for index in range(len(haystack) - len(needle) + 1):
        if haystack[index : index + len(needle)] == needle:
            return True
    return False


def score_f1(record: DatasetRecord, prediction: str) -> tuple[float, dict[str, Any]]:
    accepted = _accepted_answers(record.answer)
    best = 0.0
    best_answer = ""
    best_candidate = ""
    for candidate in prediction_candidates(prediction):
        prediction_tokens = tokenize(candidate)
        for answer in accepted:
            answer_tokens = tokenize(answer)
            current = token_f1(prediction_tokens, answer_tokens)
            window = _best_window_f1(prediction_tokens, answer_tokens)
            current = max(current, window)
            if current > best:
                best = current
                best_answer = answer
                best_candidate = candidate
    return best, {"best_answer": best_answer, "scored_candidate": best_candidate}


def score_concepts(record: DatasetRecord, prediction: str) -> tuple[float, dict[str, Any]]:
    """Share of the answer's key ideas that the reply expresses.

    ``answer`` lists the ideas a right answer contains, each as a list of wordings of which
    any will do. How the rest of the reply is phrased does not matter.
    """

    # Punctuation becomes a space here, so that «قوی/ضعیف» stays two words.
    text = re.sub(r"\W+", " ", normalize_persian(strip_reasoning(prediction)))
    found = [any(_mentions(text, wording) for wording in idea) for idea in record.answer]
    return sum(found) / len(found), {"ideas": found}


# Plural, person, tense, and comparison endings that Persian writes onto a word, as in «مشتریان»,
# «رفتند», «بزرگتر», and everyday «کاغذا». An ending after a ZWNJ is already a word of its own when
# a reply has been normalized.
WORD_ENDINGS = (
    "ی|ای|یی|ه|ا|ن|د|م|ت|ش|و|اش|ام|ان|یان|ات|ین|ند|اند|یم|ید|گی|گان|انه|تر|تری|ترین|ها|های|هایی|"
    "مان|تان|شان|شون"
)


def _mentions(text: str, wording: str) -> bool:
    """Whether a wording occurs in a normalized text, whatever its spacing and endings.

    «ریسک کم» is found in «ریسک‌کمتری», but «کوچ» is not found in «کوچک». A wording of one or
    two letters must stand alone, and one that ends in a lone letter is open: «موجود ن» covers
    موجود نبود, نیست, and نداشت.
    """

    words = re.sub(r"\W+", " ", normalize_persian(wording)).split()
    letters = "".join(words)
    if letters[-1:].isdigit():
        ending = r"(?!\d)"
    elif len(words) > 1 and len(words[-1]) == 1:
        ending = ""
    elif len(letters) <= 2:
        ending = r"\b"
    else:
        ending = rf"(?:{WORD_ENDINGS}){{0,2}}\b"
    return re.search(r"\b" + r"\s*".join(map(re.escape, letters)) + ending, text) is not None


def _best_window_f1(prediction_tokens: list[str], answer_tokens: list[str]) -> float:
    """Best F1 across all sliding windows of size |answer_tokens| in the prediction."""

    if not prediction_tokens or not answer_tokens:
        return 0.0
    size = len(answer_tokens)
    if size > len(prediction_tokens):
        return 0.0
    best = 0.0
    for start in range(len(prediction_tokens) - size + 1):
        window = prediction_tokens[start : start + size]
        score = token_f1(window, answer_tokens)
        best = max(best, score)
    return best


# Constraints on the words or letters of one sentence. Explaining the sentence («بررسی: …»)
# breaks them even when the sentence is right, so they are checked on the sentence alone.
# Items that also fix the lines of the reply are excluded: there the layout is the task.
SENTENCE_KEYS = {
    "word_palindrome",
    "letter_palindrome",
    "word_length_step",
    "word_initial",
    "word_final",
    "forbidden_chars",
}
LINE_KEYS = {"line_count", "line_initials", "lines_end_with", "words_per_line"}


def score_instruction(record: DatasetRecord, prediction: str) -> tuple[float, dict[str, Any]]:
    constraints = dict(record.answer)
    prediction = strip_reasoning(prediction)
    details: dict[str, Any] = {}
    if SENTENCE_KEYS & constraints.keys() and not LINE_KEYS & constraints.keys():
        sentence = answer_sentence(prediction)
        if sentence != prediction:
            prediction = details["scored_text"] = sentence
    normalized_prediction = normalize_persian(prediction)
    checks: dict[str, bool] = {}

    required_keywords = constraints.get("required_keywords", [])
    if required_keywords:
        checks["required_keywords"] = all(
            normalize_persian(keyword) in normalized_prediction for keyword in required_keywords
        )

    forbidden = constraints.get("forbidden", [])
    if forbidden:
        checks["forbidden"] = not any(
            _uses_forbidden(normalized_prediction, item) for item in forbidden
        )

    words = _words(prediction)
    if "min_words" in constraints:
        checks["min_words"] = len(words) >= int(constraints["min_words"])
    if "max_words" in constraints:
        checks["max_words"] = len(words) <= int(constraints["max_words"])
    if "required_prefix" in constraints:
        checks["required_prefix"] = _starts_with(
            normalized_prediction, normalize_persian(constraints["required_prefix"])
        )
    if "required_suffix" in constraints:
        checks["required_suffix"] = _ends_with(
            normalized_prediction, normalize_persian(constraints["required_suffix"])
        )

    checks.update(_extended_instruction_checks(constraints, prediction))

    if not checks:
        return 0.0, {"checks": checks, "constraint_score": 0.0}
    passed = sum(1 for value in checks.values() if value)
    constraint_score = passed / len(checks)
    strict_score = 1.0 if passed == len(checks) else 0.0
    return strict_score, {"checks": checks, "constraint_score": constraint_score, **details}


# «جمله: …» or «**جمله:** …»: the label is formatting, like bold or quotation marks.
SENTENCE_LABEL_RE = re.compile(r"[\s*_#>-]*(?:جمله|عبارت|متن|پاسخ|جواب)[\s*_]*[:：][\s*_]*(\S.*)")
BOLD_LINE_RE = re.compile(r"\*\*([^*]+)\*\*[.!]?")
QUOTED_LINE_RE = re.compile(r"[«\"“]([^«»\"“”]+)[»\"”][.!]?")
EXPLANATION_RE = re.compile(r"\W*(?:بررسی|توضیح|یادداشت)")


def answer_sentence(text: str) -> str:
    """The one sentence a reply offers when it also explains it, else the whole reply.

    The choice never looks at the constraints: a reply with several drafts has no single
    answer and is judged whole, so writing many attempts does not help.
    """

    sentences: dict[str, str] = {}
    for line in text.splitlines():
        labelled = SENTENCE_LABEL_RE.fullmatch(line.strip())
        bold = None if labelled else BOLD_LINE_RE.fullmatch(line.strip())
        if labelled:
            content = labelled.group(1).rstrip("*_ ")
        else:
            content = bold.group(1).strip() if bold else line.strip()
        quoted = QUOTED_LINE_RE.fullmatch(content)
        if (labelled or bold or quoted) and not content.endswith(":"):
            sentence = quoted.group(1) if quoted else content
            sentences[strip_punctuation(sentence)] = sentence
    if len(sentences) == 1:
        return next(iter(sentences.values()))
    opening, *rest = re.split(r"\n\s*\n", text.strip(), maxsplit=1)
    if not sentences and "\n" not in opening and rest and EXPLANATION_RE.match(rest[0]):
        return opening
    return text


def _starts_with(normalized_text: str, prefix: str) -> bool:
    # Bold, headings, and opening quotes are formatting; the prefix's own colon is not.
    return re.sub(r"\*|^[\s#>«\"]+", "", normalized_text).startswith(prefix)


def _ends_with(normalized_text: str, suffix: str) -> bool:
    text = normalized_text.rstrip(' *»"')
    if suffix[-1:].isalnum():
        # «با «است» تمام شود» is met by «... است.»; a suffix such as «؟» is taken literally.
        while text and not text[-1].isalnum():
            text = text.rstrip(text[-1])
    boundary = r"\b" if suffix[:1].isalnum() else ""  # «راست» does not end with «است».
    return re.search(rf"{boundary}{re.escape(suffix)}$", text) is not None


def _uses_forbidden(normalized_text: str, item: str) -> bool:
    """Whether a forbidden entry is used. Single words match as words, with their endings."""

    entry = normalize_persian(item)
    if not entry.isalpha():
        return entry in normalized_text  # Punctuation, digits, and phrases.
    # «حتما» is not used in «احتمالی»; «کوبید» is used in «کوبیدن». The endings of very short
    # words make other words («بد» in «بدین»), so those must stand alone.
    ending = r"\b" if len(entry) <= 2 else ""
    return re.search(rf"\b{re.escape(entry)}{ending}", normalized_text) is not None


def _extended_instruction_checks(constraints: dict[str, Any], prediction: str) -> dict[str, bool]:
    """Constraint types added for the practical and challenge splits (optional, strict).

    Content: ``required_any`` (groups of alternatives; punctuation-insensitive),
    ``forbidden_chars`` (lipograms), ``required_exact``/``forbidden_exact``
    (ZWNJ kept significant, so «می‌خواهم» differs from «می خواهم»; a
    ``required_exact`` entry may be a list of spellings), ``starts_with``/
    ``ends_with`` (like ``required_prefix``/``required_suffix`` but ignoring
    punctuation; ``starts_with`` may list alternatives).

    Lines: ``line_count``, ``line_initials`` (acrostic), ``lines_end_with``
    (rhyme/radif), ``distinct_line_endings``, ``words_per_line``.

    Words: ``word_initial``/``word_final`` (every word starts/ends with),
    ``word_palindrome`` (same word sequence backwards), ``letter_palindrome``
    and ``min_letters``, ``word_length_step`` (each word exactly N letters
    longer than the previous). Word-shape checks treat a ZWNJ compound such as
    «می‌روم» as one word.
    """

    checks = _content_checks(constraints, prediction)
    checks.update(_line_checks(constraints, prediction))
    checks.update(_word_checks(constraints, prediction))
    return checks


def _content_checks(constraints: dict[str, Any], prediction: str) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    loose_prediction = strip_punctuation(prediction)
    required_any = constraints.get("required_any", [])
    if required_any:
        checks["required_any"] = all(
            any(strip_punctuation(option) in loose_prediction for option in group)
            for group in required_any
        )
    forbidden_chars = constraints.get("forbidden_chars", [])
    if forbidden_chars:
        normalized_prediction = normalize_persian(prediction)
        checks["forbidden_chars"] = all(
            normalize_persian(char) not in normalized_prediction for char in forbidden_chars
        )
    if "starts_with" in constraints:
        checks["starts_with"] = any(
            loose_prediction.startswith(strip_punctuation(option))
            for option in _options(constraints["starts_with"])
        )
    if "ends_with" in constraints:
        checks["ends_with"] = loose_prediction.endswith(strip_punctuation(constraints["ends_with"]))
    exact_prediction = normalize_keep_zwnj(prediction)
    required_exact = constraints.get("required_exact", [])
    if required_exact:
        checks["required_exact"] = all(
            any(normalize_keep_zwnj(option) in exact_prediction for option in _options(item))
            for item in required_exact
        )
    forbidden_exact = constraints.get("forbidden_exact", [])
    if forbidden_exact:
        checks["forbidden_exact"] = all(
            normalize_keep_zwnj(item) not in exact_prediction for item in forbidden_exact
        )
    return checks


def _line_checks(constraints: dict[str, Any], prediction: str) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    lines = [line.strip() for line in prediction.splitlines() if strip_punctuation(line)]
    if "line_count" in constraints:
        checks["line_count"] = len(lines) == int(constraints["line_count"])
    if "line_initials" in constraints:
        expected = [_fold_letter(letter) for letter in constraints["line_initials"]]
        checks["line_initials"] = [_first_letter(line) for line in lines] == expected
    if "lines_end_with" in constraints:
        suffixes = [strip_punctuation(item) for item in _options(constraints["lines_end_with"])]
        checks["lines_end_with"] = bool(lines) and all(
            any(strip_punctuation(line).endswith(suffix) for suffix in suffixes) for line in lines
        )
    if constraints.get("distinct_line_endings"):
        last_words = [tokenize(line)[-1] for line in lines if tokenize(line)]
        checks["distinct_line_endings"] = len(last_words) == len(set(last_words))
    if "words_per_line" in constraints:
        counts = [len(_words(line)) for line in lines]
        checks["words_per_line"] = counts == [int(item) for item in constraints["words_per_line"]]
    return checks


def _word_checks(constraints: dict[str, Any], prediction: str) -> dict[str, bool]:
    checks: dict[str, bool] = {}
    words = _words(prediction)
    if "word_initial" in constraints:
        letter = _fold_letter(constraints["word_initial"])
        checks["word_initial"] = bool(words) and all(
            _fold_letter(word[0]) == letter for word in words
        )
    if "word_final" in constraints:
        suffix = strip_punctuation(constraints["word_final"])
        checks["word_final"] = bool(words) and all(word.endswith(suffix) for word in words)
    if constraints.get("word_palindrome"):
        checks["word_palindrome"] = len(words) >= 2 and words == words[::-1]
    letters = _letters(prediction)
    if constraints.get("letter_palindrome"):
        checks["letter_palindrome"] = len(letters) >= 2 and letters == letters[::-1]
    if "min_letters" in constraints:
        checks["min_letters"] = len(letters) >= int(constraints["min_letters"])
    if "word_length_step" in constraints:
        step = int(constraints["word_length_step"])
        lengths = [len(_letters(word)) for word in words]
        checks["word_length_step"] = len(lengths) >= 2 and all(
            later - earlier == step for earlier, later in pairwise(lengths)
        )
    return checks


def _words(text: str) -> list[str]:
    """Words as a reader counts them: «می‌روم» is one word, a lone dash or emoji is none."""

    words = strip_punctuation_keep_zwnj(text).split()
    return [word for word in words if any(char.isalnum() for char in word)]


def _letters(text: str) -> list[str]:
    """Letters only (no spaces, ZWNJ, digits, or punctuation), alef-madda folded."""

    return ["ا" if char == "آ" else char for char in strip_punctuation(text) if char.isalpha()]


def _options(item: Any) -> list[Any]:
    return item if isinstance(item, list) else [item]


def _first_letter(line: str) -> str:
    stripped = LINE_MARKER_RE.sub("", normalize_persian(line))
    return _fold_letter(stripped[:1])


def _fold_letter(letter: str) -> str:
    # Alef with madda counts as alef for acrostics and alliteration.
    value = normalize_persian(letter)[:1]
    return "ا" if value == "آ" else value


def score_json(record: DatasetRecord, prediction: str) -> tuple[float, dict[str, Any]]:
    """Field-level accuracy of a JSON object extracted from the prediction.

    ``record.answer`` maps each expected key to its gold value. A list value
    means "any of these". ``null`` gold values are satisfied by null, an empty
    string, or a missing key (this is how items test for hallucinated fields).
    Numbers compare numerically, so ``"8,500,000"`` and ``8500000`` both match.
    """

    expected = record.answer
    parsed = extract_json_object(prediction)
    if parsed is None:
        return 0.0, {"parsed": False, "fields": {}, "field_accuracy": 0.0}
    fields = {
        key: _json_value_matches(gold, parsed.get(key, _MISSING)) for key, gold in expected.items()
    }
    accuracy = sum(1 for ok in fields.values() if ok) / len(fields) if fields else 0.0
    return accuracy, {
        "parsed": True,
        "fields": fields,
        "field_accuracy": accuracy,
        "extra_keys": sorted(key for key in parsed if key not in expected),
    }


class _Missing:
    pass


_MISSING = _Missing()


def extract_json_object(prediction: str) -> dict[str, Any] | None:
    """Return the first JSON object found in a response, tolerating fences and prose."""

    text = strip_reasoning(prediction).translate(DIGITS)
    candidates = [
        match.group(1) for match in re.finditer(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    ]
    candidates.append(text)
    decoder = json.JSONDecoder()
    for candidate in candidates:
        for start in [index for index, char in enumerate(candidate) if char == "{"]:
            try:
                value, _ = decoder.raw_decode(candidate, start)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
    return None


def _json_value_matches(gold: Any, value: Any) -> bool:
    if isinstance(gold, list):
        return any(_json_value_matches(option, value) for option in gold)
    if gold is None:
        return value is _MISSING or value is None or (isinstance(value, str) and not value.strip())
    if value is _MISSING or value is None:
        return False
    if isinstance(gold, bool):
        # JSON booleans, or the strings "true"/"false"; never 0/1.
        text = value.strip().lower() if isinstance(value, str) else None
        return value is gold or text == str(gold).lower()
    if isinstance(gold, (int, float)):
        number = _as_number(value)
        return number is not None and abs(number - float(gold)) <= 1e-6 * max(1.0, abs(gold))
    return _text_matches(str(gold), value)


def _text_matches(gold: str, value: Any) -> bool:
    # Exact after normalisation, or the gold phrase inside a slightly longer value
    # ("محله سعادت‌آباد" for "سعادت آباد").
    gold_tokens = tokenize(gold)
    value_tokens = tokenize(value)
    return value_tokens == gold_tokens or (
        bool(gold_tokens)
        and len(value_tokens) <= len(gold_tokens) + 2
        and _contains_subsequence(value_tokens, gold_tokens)
    )


def _as_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = re.sub(r"[\s,٬_']", "", normalize_persian(value)).replace("٫", ".")
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def token_f1(prediction_tokens: list[str], answer_tokens: list[str]) -> float:
    if not prediction_tokens or not answer_tokens:
        return 1.0 if prediction_tokens == answer_tokens else 0.0
    common = 0
    remaining = answer_tokens.copy()
    for token in prediction_tokens:
        if token in remaining:
            common += 1
            remaining.remove(token)
    if common == 0:
        return 0.0
    precision = common / len(prediction_tokens)
    recall = common / len(answer_tokens)
    return 2 * precision * recall / (precision + recall)


def extract_choice_index(prediction: str, choices: list[str], labels: list[str]) -> int | None:
    normalized = strip_punctuation(prediction)
    prediction_tokens = normalized.split()
    if _names_two_options(prediction, labels):
        return None
    if prediction_tokens:
        first = prediction_tokens[0]
        if first in labels:
            return labels.index(first)
        if first == "گزینه" and len(prediction_tokens) > 1:
            label_token = prediction_tokens[1]
            if label_token == "ی" and len(prediction_tokens) > 2:
                label_token = prediction_tokens[2]
            if label_token in labels:
                return labels.index(label_token)

    texts = {index: strip_punctuation(choice) for index, choice in enumerate(choices)}
    found = [index for index, text in texts.items() if text and text in normalized]
    # An option whose text is part of a longer option («ده» in «پانزده») is only named where it
    # also stands outside that longer text, so «پانزده» names one option and «ده یا پانزده» two.
    matched: list[int] = []
    for index in found:
        rest = normalized
        for other in found:
            if other != index and texts[index] in texts[other]:
                rest = rest.replace(texts[other], " ")
        if texts[index] in rest:
            matched.append(index)
    if len(matched) == 1:
        return matched[0]
    return None


def _names_two_options(prediction: str, labels: list[str]) -> bool:
    """Whether a reply hedges between options, as in «الف و ب»."""

    tokens = strip_punctuation(prediction).removeprefix("گزینه ").split()
    return (
        len(tokens) > 2
        and tokens[1] in {"و", "یا"}
        and {tokens[0], tokens[2]} <= set(labels)
        and tokens[0] != tokens[2]
    )


def strip_reasoning(prediction: str) -> str:
    """Remove common hidden/visible reasoning wrappers before deterministic scoring."""

    value = str(prediction or "").strip()
    if "</think>" in value:
        value = value.split("</think>")[-1].strip()
    value = re.sub(r"<think>.*?</think>", "", value, flags=re.DOTALL | re.IGNORECASE).strip()
    return value


def prediction_candidates(prediction: str) -> list[str]:
    """Return likely final-answer snippets, ordered from most to least specific."""

    stripped = strip_reasoning(prediction)
    candidates: list[str] = []
    marker_patterns = [
        r"(?:پاسخ\s*نهایی|جواب\s*نهایی|نتیجه\s*نهایی|پاسخ|جواب|نتیجه)\s*[:：]\s*(.+)",
        r"(?:final\s*answer|answer|therefore)\s*[:：]\s*(.+)",
    ]
    for pattern in marker_patterns:
        for match in re.finditer(pattern, stripped, flags=re.IGNORECASE | re.DOTALL):
            candidates.append(match.group(1).strip())
    for match in re.finditer(r"\\boxed\{([^{}]+)\}", stripped):
        candidates.append(match.group(1).strip())
    for line in reversed([item.strip() for item in stripped.splitlines() if item.strip()]):
        candidates.append(line)
    candidates.append(stripped)
    candidates.append(str(prediction or "").strip())

    deduped: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        cleaned = candidate.strip()
        if not cleaned:
            continue
        key = normalize_persian(cleaned)
        if key and key not in seen:
            seen.add(key)
            deduped.append(cleaned)
    return deduped


def _find_answer_index(record: DatasetRecord) -> int:
    answer = strip_punctuation(record.answer)
    for index, choice in enumerate(record.choices or []):
        if strip_punctuation(choice) == answer:
            return index
    raise ValueError(f"{record.id}: cannot infer answer_index from answer")


def _accepted_answers(answer: Any) -> list[str]:
    if isinstance(answer, list):
        return [str(item) for item in answer]
    return [str(answer)]
