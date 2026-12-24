"""Persian text normalization utilities used by deterministic scorers."""

from __future__ import annotations

import re
import string
import unicodedata

ARABIC_TO_PERSIAN = str.maketrans(
    {
        "ي": "ی",
        "ى": "ی",
        "ك": "ک",
        "ة": "ه",
        "ۀ": "ه",
        "ؤ": "و",
        "إ": "ا",
        "أ": "ا",
        "آ": "آ",
    }
)

DIGITS = str.maketrans(
    {
        "۰": "0",
        "۱": "1",
        "۲": "2",
        "۳": "3",
        "۴": "4",
        "۵": "5",
        "۶": "6",
        "۷": "7",
        "۸": "8",
        "۹": "9",
        "٠": "0",
        "١": "1",
        "٢": "2",
        "٣": "3",
        "٤": "4",
        "٥": "5",
        "٦": "6",
        "٧": "7",
        "٨": "8",
        "٩": "9",
    }
)

DIACRITICS_RE = re.compile(r"[\u064b-\u065f\u0670]")
# Zero-width spaces and joiners, direction marks, soft hyphens, and emoji variation
# selectors. Nobody can see them and models emit them by accident, so they must not decide
# a score. ZWNJ (U+200C) is part of Persian spelling and is deliberately not listed.
INVISIBLE_RE = re.compile(
    r"[\u00ad\u200b\u200d-\u200f\u202a-\u202e\u2060-\u2069\ufe00-\ufe0f\ufeff]"
)
WHITESPACE_RE = re.compile(r"\s+")
PERSIAN_PUNCTUATION = "،؛؟«»٪٫٬…ـ"
PUNCTUATION_TABLE = str.maketrans("", "", string.punctuation + PERSIAN_PUNCTUATION)

# Short answers keep the marks that belong to a number, which ``tokenize`` drops: without
# them 3.5 reads as 35 and 8/3 as 83.
NUMBER_MARKS = str.maketrans({"٫": ".", "−": "-", "–": "-", "⁄": "/", "%": " درصد ", "٪": " درصد "})
THOUSANDS_RE = re.compile(r"(?<!\d)\d{1,3}(?:[,٬،]\d{3})+(?!\d)")
DECIMAL_RE = re.compile(r"-?\d+(?:\.\d+)?")
ANSWER_TOKEN_RE = re.compile(
    r"\d+(?:[/:-]\d+){2,}"  # dates: 1405/10/04, 2026-10-07
    r"|\d+:\d\d"  # times: 9:30
    r"|(?:(?<!\w)-)?\d+/\d+"  # fractions: 8/3
    r"|\d+(?:\.\d+)?-\d+(?:\.\d+)?"  # ranges and differences: 10-15
    r"|(?:(?<!\w)-)?\d+(?:\.\d+)?"  # numbers: 20, 3.5, -4
    r"|[^\W\d_]+"  # words
)


def normalize_persian(text: object) -> str:
    """Normalize Persian/Arabic variants, digits, diacritics, and whitespace."""

    if text is None:
        return ""
    value = INVISIBLE_RE.sub("", unicodedata.normalize("NFKC", str(text)))
    value = value.translate(ARABIC_TO_PERSIAN)
    value = value.translate(DIGITS)
    value = value.replace("\u200c", " ")
    value = DIACRITICS_RE.sub("", value)
    value = WHITESPACE_RE.sub(" ", value)
    return value.strip().lower()


def normalize_keep_zwnj(text: object) -> str:
    """Normalize letters, digits, and diacritics but keep ZWNJ (نیم‌فاصله) significant.

    ``normalize_persian`` folds ZWNJ into a space, which is right for answer
    matching but makes spacing mistakes invisible. This variant is used by
    the ZWNJ-sensitive ``required_exact`` / ``forbidden_exact`` constraints.
    """

    if text is None:
        return ""
    value = INVISIBLE_RE.sub("", unicodedata.normalize("NFKC", str(text)))
    value = value.translate(ARABIC_TO_PERSIAN)
    value = value.translate(DIGITS)
    value = DIACRITICS_RE.sub("", value)
    # \s does not match U+200C, so collapsing whitespace leaves ZWNJ intact.
    value = WHITESPACE_RE.sub(" ", value)
    return value.strip()


def strip_punctuation(text: object) -> str:
    """Normalize text and remove punctuation."""

    return WHITESPACE_RE.sub(" ", normalize_persian(text).translate(PUNCTUATION_TABLE)).strip()


def strip_punctuation_keep_zwnj(text: object) -> str:
    """Like ``strip_punctuation`` but ZWNJ stays inside words."""

    value = normalize_keep_zwnj(text).lower().translate(PUNCTUATION_TABLE)
    return WHITESPACE_RE.sub(" ", value).strip()


def tokenize(text: object) -> list[str]:
    """Tokenize normalized Persian text with a whitespace baseline."""

    cleaned = strip_punctuation(text)
    if not cleaned:
        return []
    return cleaned.split()


def tokenize_answer(text: object) -> list[str]:
    """Tokens of a short answer, with every number as one canonical token.

    ``220,000`` is ``220000``, ``3.50`` is ``3.5``, ``8/3`` stays ``8/3``, ``-4%`` is ``-4``
    and ``درصد``, and ``2026-10-07`` and ``2026/10/7`` are the same date. Persian and Arabic
    digits and separators read the same way.
    """

    value = normalize_persian(text).translate(NUMBER_MARKS)
    value = THOUSANDS_RE.sub(lambda match: re.sub(r"\D", "", match.group()), value)
    return [_canonical_number(token) for token in ANSWER_TOKEN_RE.findall(value)]


def _canonical_number(token: str) -> str:
    if DECIMAL_RE.fullmatch(token):
        whole, _, decimals = token.lstrip("-").partition(".")
        number = whole.lstrip("0") or "0"
        if decimals.rstrip("0"):
            number += "." + decimals.rstrip("0")
        return f"-{number}" if token.startswith("-") else number
    if token.count("-") > 1:
        token = token.replace("-", "/")  # A date; its separator carries no meaning.
    return re.sub(r"(?<!\d)0+(?=\d)", "", token)
