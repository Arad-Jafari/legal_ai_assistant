"""Application-owned legal citation presentation from validated SourceReference objects.

The generation model selects valid [Sn] identifiers. Python resolves display metadata
from stored source objects. Hierarchy fields that are absent in metadata are omitted;
they are never invented.
"""
from __future__ import annotations

import re
from typing import Iterable

from rag.retrieval_types import SourceReference

LEGAL_REFERENCE_HEADING = 'مستندات و مواد قانونی'

# Supported when present on SourceReference / Chroma metadata:
# law_name, instrument_label, article_label, article_number, page_start/page_end,
# source_url, legal_status, requires_review, citation_label, part/parts (chunk index only).
#
# Not available as dedicated structured fields in the current corpus metadata:
# باب، فصل، بخش، بند، جزء، تبصره as separate typed columns.
# Those may appear inside article_label or passage text only when already present.

_HEADING_SPLIT_RE = re.compile(
    r'(?:^|\n)(?:#{1,3}\s*)?مستندات و مواد قانونی\s*(?:\n|$)',
    re.MULTILINE,
)

_PERSIAN_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')


def to_persian_digits(value: str | int) -> str:
    return str(value).translate(_PERSIAN_DIGITS)


def strip_model_legal_reference_section(answer: str) -> str:
    """Remove a trailing model-authored legal-reference section to avoid duplication."""
    if not answer:
        return answer
    match = _HEADING_SPLIT_RE.search(answer)
    if not match:
        return answer.rstrip()
    return answer[: match.start()].rstrip()


def format_source_reference_line(source_id: str, src: SourceReference) -> str:
    title_parts: list[str] = []
    law = (src.law_name or '').strip() or (src.instrument_label or '').strip()
    if law:
        title_parts.append(law)
    article = (src.article_label or '').strip()
    if article:
        title_parts.append(article)
    elif (src.article_number or '').strip():
        title_parts.append(f'ماده {to_persian_digits(src.article_number.strip())}')

    headline = ' — '.join(title_parts) if title_parts else (
        (src.citation_label or '').strip() or src.record_id
    )
    lines = [f'{headline} [{source_id}]']

    if src.page_start is not None:
        if src.page_end is not None and src.page_end != src.page_start:
            page = f'{to_persian_digits(src.page_start)}–{to_persian_digits(src.page_end)}'
        else:
            page = to_persian_digits(src.page_start)
        lines.append(f'صفحه منبع: {page}')
    return '\n'.join(lines)


def build_legal_reference_section(
    cited_source_ids: Iterable[str],
    sources: Iterable[SourceReference],
) -> str:
    by_record: dict[str, SourceReference] = {}
    ordered_ids: list[str] = []
    source_list = list(sources)
    id_list = list(dict.fromkeys(cited_source_ids))

    # Prefer pairing by order of cited ids against provided SourceReference list.
    # SourceReference does not carry source_id; caller should pass sources already
    # ordered to match cited_source_ids (as citation_validator does).
    for index, source_id in enumerate(id_list):
        ordered_ids.append(source_id)
        if index < len(source_list):
            by_record[source_id] = source_list[index]

    blocks = [LEGAL_REFERENCE_HEADING]
    for source_id in ordered_ids:
        src = by_record.get(source_id)
        if src is None:
            blocks.append(f'[{source_id}]')
            continue
        blocks.append(format_source_reference_line(source_id, src))
    return '\n\n'.join(blocks)


def attach_legal_reference_section(
    answer: str | None,
    cited_source_ids: Iterable[str],
    sources: Iterable[SourceReference],
) -> str | None:
    """Strip any model reference appendix and append application-owned metadata."""
    if answer is None:
        return None
    cleaned = strip_model_legal_reference_section(answer)
    ids = list(dict.fromkeys(cited_source_ids))
    source_list = list(sources)
    if not ids or not source_list:
        return cleaned
    section = build_legal_reference_section(ids, source_list)
    if not cleaned:
        return section
    return f'{cleaned}\n\n{section}'


# Civil Code Article 190 — four essential conditions (regression helper).
_ARTICLE_190_CONDITIONS = (
    ('قصد و رضا', re.compile(r'قصد|رضا|رضای')),
    ('اهلیت', re.compile(r'اهلیت')),
    ('موضوع معین', re.compile(r'موضوع\s*معین|مورد\s*معامله')),
    ('مشروعیت جهت معامله', re.compile(r'مشروعیت\s*جهت|جهت\s*معامله|مشروع')),
)


def missing_civil_code_190_conditions(answer: str) -> list[str]:
    """Return names of Article 190 conditions absent from answer text.

    Keyword presence is a necessary regression signal for completeness tests; it is
    not proof of full legal correctness or factual entailment.
    """
    missing = []
    for label, pattern in _ARTICLE_190_CONDITIONS:
        if not pattern.search(answer or ''):
            missing.append(label)
    return missing
