"""Validate generated [Sn] citations against application-owned source mappings."""
from __future__ import annotations

from ai.latency import timed

import re
from dataclasses import dataclass, field

from rag.legal_reference import fold_legal_text, resolve_law_alias
from rag.query_processor import normalize_persian_text
from rag.retrieval_types import BuiltContext, SourceReference

_CITATION_RE = re.compile(r'\[\s*([SsＳｓ][0-9۰-۹٠-٩]+)\s*\]')
_MALFORMED_RE = re.compile(r'[\[［]+\s*([SsＳｓ][^\]］\n]*)(?:[\]］]+|(?=\n|$))')
# Persian/Arabic digits are translated before matching; parentheses capture digits.
_SOURCE_ID_RE = re.compile(r'^[SsＳｓ]([0-9]+)$')
_DIGIT_MAP = str.maketrans({
    '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4',
    '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9',
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
})


def normalize_source_id(token: str | None) -> str | None:
    """Normalize case/Persian-Arabic digits and optional ASCII brackets only.

    Full-width S/s is formatting-equivalent; full-width/mixed/nested brackets
    and unsupported digit scripts are rejected, never repaired into valid IDs.
    """
    if not isinstance(token, str):
        return None
    value = token.strip()
    if value.startswith('[') and value.endswith(']'):
        value = value[1:-1].strip()
    value = value.translate(_DIGIT_MAP)
    match = _SOURCE_ID_RE.fullmatch(value)
    if not match:
        return None
    # Do not alias an unknown S01 to an application-owned S1.
    return f'S{match.group(1)}'

# Unambiguous attribution: "ماده N … [Sn]" or "[Sn] … ماده N".
# Does not treat بند/جزء/تبصره/chunk part numbers as article identifiers.
_ARTICLE_BEFORE_CITE_RE = re.compile(
    r'ماده\s+(?P<article>\d+)\s*'
    r'(?:قانون\s+(?P<law>[^\[\]\n،؛.]{2,80}?)\s*)?'
    r'\[(?P<source>S\d+)\]',
    re.UNICODE,
)
_ARTICLE_AFTER_CITE_RE = re.compile(
    r'\[(?P<source>S\d+)\]\s*'
    r'(?:که\s+|همان\s+|مربوط\s+به\s+|همان\s+منبع\s+)?'
    r'ماده\s+(?P<article>\d+)',
    re.UNICODE,
)


@dataclass(frozen=True)
class CitationValidation:
    valid: bool
    cited_source_ids: list[str]
    sources: list[SourceReference]
    answer_citations: list[str]
    declared_citations: list[str]
    available_source_ids: list[str]
    errors: list[str] = field(default_factory=list)
    public_field_citations: dict[str, list[str]] = field(default_factory=dict)


def extract_citations(text: str | None) -> list[str]:
    if not text:
        return []
    normalized = []
    for token in _CITATION_RE.findall(text):
        source_id = normalize_source_id(token)
        if source_id:
            normalized.append(source_id)
    return list(dict.fromkeys(normalized))


def extract_malformed_citations(text: str | None) -> list[str]:
    if not text:
        return []
    found = []
    for match in _MALFORMED_RE.finditer(text):
        token = match.group(1)
        # A valid-looking substring must not hide a malformed surrounding marker.
        if _CITATION_RE.fullmatch(match.group(0)) is None or normalize_source_id(token) is None:
            found.append(token)
    return list(dict.fromkeys(found))


@timed('citation_validation')
def validate_citations(
    answer: str | None,
    declared_ids: list[str],
    context: BuiltContext,
    *,
    require_citations: bool,
    allow_empty: bool = False,
    clarification_question: str | None = None,
    limitations: list[str] | None = None,
) -> CitationValidation:
    """Validate answer citations and scan all public model-generated fields.

    Conservative policy: any [Sn] marker in answer, clarification_question, or limitations
    must map to an included context source. Unknown markers (e.g. [S99]) fail validation
    even when used only to describe a refusal. Prefer that the model never reproduce
    nonexistent source identifiers. This does not claim factual entailment.
    """
    included = {block.source_id: block for block in context.blocks if block.included}
    available = [block.source_id for block in context.blocks if block.included]
    answer_citations = extract_citations(answer)
    declared: list[str] = []
    errors: list[str] = []
    for item in (declared_ids or []):
        if not isinstance(item, str) or not item.strip():
            errors.append('Declared citation identifiers must be nonempty strings')
            continue
        normalized = normalize_source_id(item)
        if normalized is None:
            errors.append(f'Malformed declared source identifier: {item.strip()}')
            continue
        if normalized not in declared:
            declared.append(normalized)
    public_fields = {
        'answer': answer or '',
        'clarification_question': clarification_question or '',
        'limitations': '\n'.join(limitations or []),
    }
    public_field_citations = {
        name: extract_citations(text) for name, text in public_fields.items() if extract_citations(text)
    }

    for field_name, text in public_fields.items():
        for bad in extract_malformed_citations(text):
            errors.append(f'Malformed source identifier in {field_name}: [{bad}]')
        for source_id in extract_citations(text):
            if source_id not in included:
                if any(block.source_id == source_id and not block.included for block in context.blocks):
                    errors.append(f'Citation to an omitted context passage in {field_name}: {source_id}')
                else:
                    errors.append(f'Unknown source identifier in {field_name}: {source_id}')

    if require_citations and not allow_empty:
        if not answer_citations and not declared:
            errors.append('Substantive answer contains no inline source citations')
            errors.append('Missing declared citation identifiers')
        elif not answer_citations and declared:
            errors.append('Substantive answer contains no inline source citations')
            errors.append('Declared cited_source_ids are present but missing from answer text')
        elif answer_citations and not declared:
            errors.append('Missing declared citation identifiers')
        elif set(answer_citations) != set(declared):
            errors.append('Mismatch between answer citations and declared citation IDs')
    elif set(answer_citations) != set(declared):
        errors.append('Mismatch between answer citations and declared citation IDs')

    combined = list(dict.fromkeys([*declared, *answer_citations]))
    for source_id in combined:
        if source_id not in included:
            # Prefer field-specific messages already recorded; keep declared/answer coverage.
            if not any(source_id in msg for msg in errors):
                if any(block.source_id == source_id and not block.included for block in context.blocks):
                    errors.append(f'Citation to an omitted context passage: {source_id}')
                else:
                    errors.append(f'Unknown source identifier: {source_id}')

    sources = []
    for source_id in combined:
        block = included.get(source_id)
        if block is not None:
            sources.append(block.source_reference)

    # Deduplicate while preserving order
    errors = list(dict.fromkeys(errors))

    return CitationValidation(
        valid=not errors,
        cited_source_ids=[source_id for source_id in combined if source_id in included],
        sources=sources,
        answer_citations=answer_citations,
        declared_citations=declared,
        available_source_ids=available,
        errors=errors,
        public_field_citations=public_field_citations,
    )


def verification_warnings(sources: list[SourceReference]) -> list[str]:
    warnings = []
    if any((src.legal_status and src.legal_status != 'verified') or src.requires_review for src in sources):
        warnings.append(
            'این پاسخ بر اساس متون حقوقی موجود در پایگاه دانش تهیه شده است. '
            'اعتبار، کامل بودن و آخرین اصلاحات منابع باید با مراجع رسمی بررسی شود.'
        )
    for src in sources:
        if src.legal_status and src.legal_status != 'verified':
            warnings.append(f'{src.record_id} legal_status={src.legal_status!r}')
        if src.requires_review:
            warnings.append(f'{src.record_id} requires_review=true')
    return list(dict.fromkeys(warnings))


def _metadata_article_number(src: SourceReference) -> str | None:
    """Return canonical Western digit article number from metadata when available."""
    raw = (src.article_number or '').strip()
    if raw:
        normalized = normalize_persian_text(raw)
        if re.fullmatch(r'\d+', normalized):
            return str(int(normalized))
    label = (src.article_label or '').strip()
    if label:
        match = re.search(r'ماده\s+(\d+)', normalize_persian_text(label))
        if match:
            return str(int(match.group(1)))
    return None


def _laws_compatible(claimed_law: str | None, source_law: str | None) -> bool:
    """True when no law was claimed, or claimed law aliases match source law metadata."""
    if not claimed_law or not claimed_law.strip():
        return True
    if not source_law or not source_law.strip():
        return True
    claimed_canonical, _ = resolve_law_alias(claimed_law)
    source_canonical, _ = resolve_law_alias(source_law)
    claimed_fold = fold_legal_text(claimed_canonical or claimed_law)
    source_fold = fold_legal_text(source_canonical or source_law)
    if not claimed_fold or not source_fold:
        return True
    return claimed_fold in source_fold or source_fold in claimed_fold


@timed('article_attribution_validation')
def detect_unambiguous_article_attribution_mismatches(
    answer: str | None,
    context: BuiltContext,
) -> list[str]:
    """Detect only reliable ماده-N ↔ [Sn] mismatches against stored metadata.

    Deferred / not attempted:
    - Semantic claim-to-source support
    - Cross-references mentioned without an adjacent [Sn]
    - بند / جزء / تبصره / chunk-part confusion
    - Cases where source metadata lacks a usable article number
    """
    if not answer or not answer.strip():
        return []
    text = normalize_persian_text(answer)
    included = {block.source_id: block for block in context.blocks if block.included}
    errors: list[str] = []

    matches: list[re.Match[str]] = []
    matches.extend(_ARTICLE_BEFORE_CITE_RE.finditer(text))
    matches.extend(_ARTICLE_AFTER_CITE_RE.finditer(text))

    for match in matches:
        source_id = match.group('source')
        claimed_article = str(int(match.group('article')))
        block = included.get(source_id)
        if block is None:
            continue
        actual = _metadata_article_number(block.source_reference)
        if actual is None:
            continue
        claimed_law = match.groupdict().get('law')
        source_law = block.source_reference.law_name or block.source_reference.instrument_label
        if claimed_law and not _laws_compatible(claimed_law, source_law):
            errors.append(
                f'Unambiguous law attribution mismatch for {source_id}: '
                f'answer claims قانون {claimed_law.strip()} but source metadata is '
                f'{(source_law or "").strip() or "unknown"}'
            )
            continue
        if claimed_article != actual:
            errors.append(
                f'Unambiguous article attribution mismatch for {source_id}: '
                f'answer claims ماده {claimed_article} but source metadata is ماده {actual}'
            )
    return list(dict.fromkeys(errors))
