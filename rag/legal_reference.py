"""Deterministic legal-reference extraction and exact collection lookup."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass

from rag.query_processor import normalize_persian_text
from rag.retrieval_types import LegalReference, RetrievalFilters

_PERSIAN_ORDINALS = {
    'اول': '1', 'یکم': '1', 'دوم': '2', 'سوم': '3', 'چهارم': '4', 'پنجم': '5',
    'ششم': '6', 'هفتم': '7', 'هشتم': '8', 'نهم': '9', 'دهم': '10',
    'یازدهم': '11', 'دوازدهم': '12', 'سیزدهم': '13', 'چهاردهم': '14', 'پانزدهم': '15',
    'شانزدهم': '16', 'هفدهم': '17', 'هجدهم': '18', 'نوزدهم': '19', 'بیستم': '20',
    'بیست و یکم': '21', 'بیست و دوم': '22', 'بیست و سوم': '23', 'بیست و چهارم': '24',
    'بیست و پنجم': '25', 'بیست و ششم': '26', 'بیست و هفتم': '27', 'بیست و هشتم': '28',
    'بیست و نهم': '29', 'سی ام': '30', 'سی‌ام': '30',
}

# Conservative aliases keyed by normalized canonical law label used for matching.
_LAW_ALIASES: dict[str, tuple[str, str | None]] = {
    'قانون مدنی': ('قانون مدنی', 'civil'),
    'مدنی': ('قانون مدنی', 'civil'),
    'قانون تجارت': ('قانون تجارت', 'commerce'),
    'تجارت': ('قانون تجارت', 'commerce'),
    'قانون اساسی': ('قانون اساسی جمهوری اسلامی ایران', 'constitution'),
    'قانون اساسی جمهوری اسلامی ایران': ('قانون اساسی جمهوری اسلامی ایران', 'constitution'),
    'اساسی': ('قانون اساسی جمهوری اسلامی ایران', 'constitution'),
    'قانون مالیات های مستقیم': ('قانون مالیات‌های مستقیم', 'tax'),
    'قانون مالیاتهای مستقیم': ('قانون مالیات‌های مستقیم', 'tax'),
    'مالیات های مستقیم': ('قانون مالیات‌های مستقیم', 'tax'),
    'مالیاتهای مستقیم': ('قانون مالیات‌های مستقیم', 'tax'),
    'قانون تأمین اجتماعی': ('قانون تأمین اجتماعی', 'social'),
    'قانون تامین اجتماعی': ('قانون تأمین اجتماعی', 'social'),
    'تأمین اجتماعی': ('قانون تأمین اجتماعی', 'social'),
    'تامین اجتماعی': ('قانون تأمین اجتماعی', 'social'),
    'قانون بهبود مستمر محیط کسب و کار': ('قانون بهبود مستمر محیط کسب و کار', 'business'),
    'بهبود مستمر محیط کسب و کار': ('قانون بهبود مستمر محیط کسب و کار', 'business'),
    'محیط کسب و کار': ('قانون بهبود مستمر محیط کسب و کار', 'business'),
}


def fold_legal_text(text: str) -> str:
    """Matching key: normalized script/digits with ZWNJ treated as spaces."""
    value = normalize_persian_text(text)
    value = value.replace('\u200c', ' ')
    value = re.sub(r'\s+', ' ', value).strip()
    return value


def resolve_law_alias(name: str | None) -> tuple[str | None, str | None]:
    if not name:
        return None, None
    folded = fold_legal_text(name)
    if folded in _LAW_ALIASES:
        return _LAW_ALIASES[folded]
    for alias, resolved in _LAW_ALIASES.items():
        if folded == alias or folded.endswith(alias) or alias in folded:
            return resolved
    return name.strip(), None


def _parse_article_token(token: str) -> str | None:
    token = normalize_persian_text(token)
    if re.fullmatch(r'\d+', token):
        return str(int(token))
    return _PERSIAN_ORDINALS.get(token)


_ARTICLE_PATTERN = re.compile(
    r'(?P<kind>ماده|اصل|تبصره)\s+'
    r'(?P<article>\d+|[^\s،,]+(?:\s+و\s+[^\s،,]+)?)'
    r'(?:\s+(?:و|و\s+)?(?P<article2>\d+))?'
    r'(?:\s+(?P<law>قانون\s+[^،.؛\n]+|لایحه\s+[^،.؛\n]+))?',
    re.UNICODE,
)
_MULTI_ARTICLE = re.compile(
    r'مواد\s+(?P<a1>\d+)\s+و\s+(?P<a2>\d+)'
    r'(?:\s+(?P<law>قانون\s+[^،.؛\n]+))?',
    re.UNICODE,
)


def extract_legal_references(text: str) -> list[LegalReference]:
    """Extract explicit ماده/اصل/تبصره references; never invent missing laws."""
    normalized = normalize_persian_text(text)
    found: list[LegalReference] = []
    seen: set[tuple] = set()

    def add(kind: str, article: str | None, law_raw: str | None, original: str):
        if not article:
            return
        law_name, category = resolve_law_alias(law_raw)
        key = (kind, article, law_name)
        if key in seen:
            return
        seen.add(key)
        found.append(LegalReference(
            original_reference=original.strip(),
            article_number=article,
            reference_kind=kind,
            law_name=law_name,
            instrument_label=law_name,
            category=category,
            ambiguous=law_name is None,
        ))

    for match in _MULTI_ARTICLE.finditer(normalized):
        law = match.group('law')
        for article in (match.group('a1'), match.group('a2')):
            add('ماده', _parse_article_token(article), law, match.group(0))

    for match in _ARTICLE_PATTERN.finditer(normalized):
        kind = match.group('kind')
        raw_article = match.group('article')
        # Skip conjunction phrases handled by مواد pattern when duplicated.
        if ' و ' in raw_article and not _parse_article_token(raw_article):
            parts = [p.strip() for p in raw_article.split(' و ')]
            for part in parts:
                add(kind, _parse_article_token(part), match.group('law'), match.group(0))
            continue
        article = _parse_article_token(raw_article)
        if article is None and match.group('article2'):
            # "بیست و دوم" style already partially captured; try full span.
            article = _parse_article_token(f"{raw_article} و {match.group('article2')}")
            add(kind, article, match.group('law'), match.group(0))
            continue
        add(kind, article, match.group('law'), match.group(0))
        if match.group('article2'):
            add(kind, _parse_article_token(match.group('article2')), match.group('law'), match.group(0))

    return found


@dataclass(frozen=True)
class IndexedRecord:
    record_id: str
    document: str
    metadata: dict
    original_metadata: dict
    article_number: str | None
    law_name: str | None
    instrument_label: str | None
    category: str | None
    reference_kind: str | None
    part: int
    folded_law: str
    folded_instrument: str


def _reference_kind_from_label(article_label: str | None, category: str | None) -> str:
    label = normalize_persian_text(article_label or '')
    if label.startswith('اصل') or category == 'constitution':
        return 'اصل'
    if label.startswith('تبصره'):
        return 'تبصره'
    return 'ماده'


def _part_number(metadata: dict) -> int:
    value = metadata.get('part', 1)
    return value if type(value) is int and value >= 1 else 1


class ExactReferenceIndex:
    """In-memory exact index derived from verified collection metadata."""

    def __init__(self, records: list[IndexedRecord]):
        self.records = {row.record_id: row for row in records}
        self.by_article: dict[str, list[str]] = defaultdict(list)
        self.by_law_article: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.by_instrument_article: dict[tuple[str, str], list[str]] = defaultdict(list)
        for row in records:
            if not row.article_number:
                continue
            self.by_article[row.article_number].append(row.record_id)
            if row.folded_law:
                self.by_law_article[(row.folded_law, row.article_number)].append(row.record_id)
            if row.folded_instrument:
                self.by_instrument_article[(row.folded_instrument, row.article_number)].append(row.record_id)

    @classmethod
    def from_store_records(cls, rows: dict[str, dict]) -> ExactReferenceIndex:
        indexed = []
        for record_id, payload in rows.items():
            metadata = payload['metadata']
            try:
                original = json.loads(metadata.get('_ingest_original_metadata') or '{}')
            except (TypeError, json.JSONDecodeError):
                original = {}
            if not isinstance(original, dict):
                original = {}
            source = original or metadata
            law_name = source.get('law_name')
            instrument = source.get('instrument_label')
            article = source.get('article_number')
            if article is not None:
                article = str(article)
            category = source.get('category')
            indexed.append(IndexedRecord(
                record_id=record_id,
                document=payload['document'],
                metadata=metadata,
                original_metadata=source,
                article_number=article,
                law_name=law_name if isinstance(law_name, str) else None,
                instrument_label=instrument if isinstance(instrument, str) else None,
                category=category if isinstance(category, str) else None,
                reference_kind=_reference_kind_from_label(source.get('article_label'), category),
                part=_part_number(source),
                folded_law=fold_legal_text(law_name) if isinstance(law_name, str) else '',
                folded_instrument=fold_legal_text(instrument) if isinstance(instrument, str) else '',
            ))
        return cls(indexed)

    def _passes_filters(self, row: IndexedRecord, filters: RetrievalFilters | None) -> bool:
        if filters is None:
            return True
        source = row.original_metadata
        for key, value in filters.active_items():
            actual = source.get(key, row.metadata.get(key))
            if key == 'article_number' and actual is not None:
                actual = str(actual)
            if actual != value:
                return False
        return True

    def lookup(self, reference: LegalReference, filters: RetrievalFilters | None = None) -> dict:
        """Return exact/ambiguous/missing lookup without embeddings."""
        article = reference.article_number
        if not article:
            return dict(status='unsupported', matches=[], reference=reference)
        candidates: list[IndexedRecord] = []
        if reference.law_name:
            folded, _ = resolve_law_alias(reference.law_name)
            folded_key = fold_legal_text(folded or reference.law_name)
            ids = list(self.by_law_article.get((folded_key, article), []))
            # Social provisions are often stored under a collection law_name with a
            # more specific instrument_label; also match instrument aliases.
            ids += list(self.by_instrument_article.get((folded_key, article), []))
            # Prefer instrument/law matches that also satisfy reference_kind when known.
            for identifier in dict.fromkeys(ids):
                row = self.records[identifier]
                if reference.reference_kind and row.reference_kind != reference.reference_kind:
                    # Constitution uses اصل; allow when category matches.
                    if not (reference.reference_kind == 'اصل' and row.category == 'constitution'):
                        if not (reference.reference_kind == 'ماده' and row.reference_kind == 'ماده'):
                            continue
                candidates.append(row)
            # If alias resolved to instrument-like social title, also accept rows whose
            # instrument folds equal the alias even when law_name is the collection title.
            if not candidates:
                for identifier in self.by_article.get(article, []):
                    row = self.records[identifier]
                    if fold_legal_text(row.instrument_label or '') == folded_key or fold_legal_text(row.law_name or '') == folded_key:
                        candidates.append(row)
        else:
            for identifier in self.by_article.get(article, []):
                candidates.append(self.records[identifier])

        filtered = [row for row in candidates if self._passes_filters(row, filters)]
        filtered.sort(key=lambda row: (row.folded_law, row.folded_instrument, row.part, row.record_id))
        if not filtered:
            return dict(status='missing', matches=[], reference=reference)
        laws = {(row.law_name, row.instrument_label) for row in filtered}
        if reference.law_name is None and len(laws) > 1:
            return dict(status='ambiguous', matches=filtered, reference=reference)
        if reference.law_name and len({row.instrument_label for row in filtered}) > 1 and reference.instrument_label is None:
            # Multiple instruments share the article under one umbrella law.
            if len({row.instrument_label for row in filtered}) > 1:
                return dict(status='ambiguous', matches=filtered, reference=reference)
        return dict(status='exact', matches=filtered, reference=reference)
