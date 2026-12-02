"""Persian/Arabic query validation and conservative normalization."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Arabic Yeh/Kaf and presentation forms commonly seen in Iranian legal text.
_CHAR_MAP = str.maketrans({
    '\u064a': '\u06cc',  # ي → ی
    '\u0649': '\u06cc',  # ى → ی
    '\u0643': '\u06a9',  # ك → ک
    '\u06a9': '\u06a9',
    '\u06cc': '\u06cc',
})

_DIGIT_MAP = str.maketrans({
    '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4',
    '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9',
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
})

# Drop invisible formatting marks except ZWNJ (U+200C), which can be meaningful.
_FORMAT_RE = re.compile(r'[\u200b\u200d\u200e\u200f\u202a-\u202e\u2060\ufeff]')
_SPACE_RE = re.compile(r'\s+')
_ARABIC_MARKS_RE = re.compile(r'[\u064b-\u065f\u0670\u0640]')


@dataclass(frozen=True)
class ProcessedQuery:
    original: str
    normalized: str


def normalize_persian_text(text: str) -> str:
    """Normalize script/digit variants without changing legal meaning."""
    if not isinstance(text, str):
        raise ValueError('Input must be nonempty text')
    # Compatibility forms and optional vowel/tatweel marks commonly occur in
    # OCR/query input. This never rewrites stored legal documents or embeddings.
    value = unicodedata.normalize('NFKC', text)
    value = _ARABIC_MARKS_RE.sub('', value)
    value = _FORMAT_RE.sub('', value)
    value = value.translate(_CHAR_MAP).translate(_DIGIT_MAP)
    value = value.replace('\u00a0', ' ')
    value = _SPACE_RE.sub(' ', value).strip()
    return value


def process_query(query: str, max_chars: int) -> ProcessedQuery:
    if not isinstance(query, str):
        raise ValueError('Query must be a nonempty string')
    if not query.strip():
        raise ValueError('Query must not be blank')
    if type(max_chars) is not int or max_chars < 1:
        raise ValueError('Maximum query length must be a positive integer')
    if len(query) > max_chars:
        raise ValueError(f'Query exceeds maximum length of {max_chars} characters')
    return ProcessedQuery(original=query, normalized=normalize_persian_text(query))
