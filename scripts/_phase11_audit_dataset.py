"""Offline audit of the full legal JSONL versus the demo subset. No network calls."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FULL = ROOT / 'data' / 'processed' / 'legal_rag_all.jsonl'
DEMO = ROOT / 'data' / 'processed' / 'legal_rag_demo_candidates.jsonl'
OUT = ROOT / 'storage' / 'ingestion' / 'phase11_dataset_audit.json'

REQUIRED_META = (
    'law_name', 'instrument_label', 'article_number', 'article_label',
    'source_file', 'source_url', 'page_start', 'page_end', 'review_flags',
    'legal_status', 'citation_label', 'record_kind', 'demo_candidate',
    'requires_review', 'category', 'jurisdiction',
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def load_lines(path: Path):
    raw = path.read_bytes()
    text = raw.decode('utf-8')
    rows = []
    errors = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            errors.append({'line': number, 'error': 'blank'})
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            errors.append({'line': number, 'error': f'json:{error.msg}'})
            continue
        if not isinstance(row, dict):
            errors.append({'line': number, 'error': 'not_object'})
            continue
        rows.append((number, row))
    return raw, rows, errors


def nonempty(value) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    return True


def classify(meta: dict, text: str) -> list[str]:
    flags = []
    review = meta.get('review_flags')
    if isinstance(review, list) and review:
        flags.append('has_review_flags')
    elif isinstance(review, str) and review.strip():
        flags.append('has_review_flags')
    status = meta.get('legal_status')
    if status not in (None, '', 'verified'):
        flags.append(f'legal_status:{status}')
    if meta.get('requires_review') is True:
        flags.append('requires_review')
    if meta.get('demo_candidate') is False:
        flags.append('demo_candidate_false')
    article = meta.get('article_number')
    label = meta.get('article_label')
    if not nonempty(article) or not nonempty(label):
        flags.append('missing_article_attribution')
    if not nonempty(meta.get('law_name')):
        flags.append('missing_law_name')
    if not nonempty(text):
        flags.append('empty_text')
    kind = str(meta.get('record_kind') or '')
    if kind and kind not in {'article', 'clause', 'note', 'provision', 'chunk'}:
        flags.append(f'record_kind:{kind}')
    return flags


def summarize(path: Path):
    raw, rows, errors = load_lines(path)
    ids = []
    texts = {}
    metas = {}
    key_counter = Counter()
    missing_required = Counter()
    status_counter = Counter()
    review_flag_counter = Counter()
    kind_counter = Counter()
    demo_counter = Counter()
    law_counter = Counter()
    instrument_counter = Counter()
    category_counter = Counter()
    empty_text = 0
    bad_pages = 0
    duplicate_ids = []
    seen = set()
    char_total = 0
    classifications = Counter()
    structural_invalid = []
    for number, row in rows:
        identifier = row.get('id')
        text = row.get('text')
        meta = row.get('metadata')
        if not isinstance(identifier, str) or not identifier.strip():
            structural_invalid.append({'line': number, 'reason': 'bad_id'})
            continue
        if identifier in seen:
            duplicate_ids.append(identifier)
        seen.add(identifier)
        ids.append(identifier)
        if not isinstance(text, str) or not text.strip():
            empty_text += 1
            text = '' if not isinstance(text, str) else text
        if not isinstance(meta, dict):
            structural_invalid.append({'line': number, 'id': identifier, 'reason': 'bad_metadata'})
            meta = {}
        texts[identifier] = text
        metas[identifier] = meta
        char_total += len(text)
        key_counter.update(meta.keys())
        for key in REQUIRED_META:
            if key not in meta or (isinstance(meta.get(key), str) and not meta.get(key).strip() and key not in {
                'review_flags', 'source_url', 'source_version', 'article_number', 'article_label'
            }):
                if key not in meta:
                    missing_required[key] += 1
        status_counter[str(meta.get('legal_status'))] += 1
        kind_counter[str(meta.get('record_kind'))] += 1
        demo_counter[str(meta.get('demo_candidate'))] += 1
        law_counter[str(meta.get('law_name'))] += 1
        instrument_counter[str(meta.get('instrument_label'))] += 1
        category_counter[str(meta.get('category'))] += 1
        flags = meta.get('review_flags')
        if isinstance(flags, list):
            for flag in flags:
                review_flag_counter[str(flag)] += 1
        elif isinstance(flags, str) and flags.strip():
            review_flag_counter[flags.strip()] += 1
        else:
            review_flag_counter['<none>'] += 1
        start, end = meta.get('page_start'), meta.get('page_end')
        if start is not None and end is not None:
            if type(start) is not int or type(end) is not int or start < 1 or end < start:
                bad_pages += 1
        for label in classify(meta, text if isinstance(text, str) else ''):
            classifications[label] += 1
    return {
        'path': str(path),
        'bytes': len(raw),
        'sha256': hashlib.sha256(raw).hexdigest(),
        'lines': len(rows) + len(errors),
        'records': len(rows),
        'parse_errors': errors[:20],
        'parse_error_count': len(errors),
        'unique_ids': len(seen),
        'duplicate_id_count': len(duplicate_ids),
        'duplicate_ids_sample': duplicate_ids[:20],
        'empty_text': empty_text,
        'structural_invalid': structural_invalid[:30],
        'structural_invalid_count': len(structural_invalid),
        'bad_page_ranges': bad_pages,
        'char_total': char_total,
        'char_mean': round(char_total / len(rows), 2) if rows else 0,
        'metadata_keys': dict(key_counter),
        'missing_required_keys': dict(missing_required),
        'legal_status': dict(status_counter),
        'record_kind': dict(kind_counter),
        'demo_candidate': dict(demo_counter),
        'review_flags': dict(review_flag_counter.most_common(40)),
        'laws': dict(law_counter.most_common(30)),
        'instruments': dict(instrument_counter.most_common(30)),
        'categories': dict(category_counter),
        'classifications': dict(classifications),
        'ids': ids,
        'texts': texts,
        'metas': metas,
    }


def main():
    full = summarize(FULL)
    demo = summarize(DEMO)
    full_ids = set(full['ids'])
    demo_ids = set(demo['ids'])
    only_full = sorted(full_ids - demo_ids)
    only_demo = sorted(demo_ids - full_ids)
    both = full_ids & demo_ids
    text_mismatch = []
    meta_mismatch = []
    for identifier in sorted(both):
        if full['texts'][identifier] != demo['texts'][identifier]:
            text_mismatch.append(identifier)
        if full['metas'][identifier] != demo['metas'][identifier]:
            meta_mismatch.append(identifier)
    extra_meta = Counter()
    extra_status = Counter()
    extra_flags = Counter()
    extra_demo = Counter()
    extra_laws = Counter()
    extra_kinds = Counter()
    extra_chars = 0
    exclusion_reasons = Counter()
    for identifier in only_full:
        meta = full['metas'][identifier]
        text = full['texts'][identifier]
        extra_chars += len(text)
        extra_status[str(meta.get('legal_status'))] += 1
        extra_demo[str(meta.get('demo_candidate'))] += 1
        extra_laws[str(meta.get('law_name'))] += 1
        extra_kinds[str(meta.get('record_kind'))] += 1
        flags = meta.get('review_flags')
        if isinstance(flags, list):
            for flag in flags:
                extra_flags[str(flag)] += 1
            if not flags:
                extra_flags['<empty_list>'] += 1
        elif isinstance(flags, str) and flags.strip():
            extra_flags[flags.strip()] += 1
        else:
            extra_flags['<none>'] += 1
        reasons = []
        if meta.get('demo_candidate') is False:
            reasons.append('demo_candidate_false')
        if meta.get('requires_review') is True:
            reasons.append('requires_review')
        if meta.get('legal_status') not in (None, '', 'verified'):
            reasons.append(f"legal_status={meta.get('legal_status')}")
        if isinstance(flags, list) and flags:
            reasons.append('review_flags')
        if not reasons:
            reasons.append('no_explicit_exclusion_flag')
        exclusion_reasons['+'.join(reasons)] += 1
        extra_meta.update(meta.keys())
    # Overlap of text bodies with different IDs inside the full set.
    by_text = {}
    overlapping = 0
    for identifier, text in full['texts'].items():
        by_text.setdefault(text, []).append(identifier)
    overlap_groups = [ids for ids in by_text.values() if len(ids) > 1]
    overlapping = sum(len(ids) for ids in overlap_groups)

    def drop_heavy(summary):
        return {key: value for key, value in summary.items() if key not in {'ids', 'texts', 'metas'}}

    report = {
        'full': drop_heavy(full),
        'demo': drop_heavy(demo),
        'comparison': {
            'full_count': full['records'],
            'demo_count': demo['records'],
            'additional_records': len(only_full),
            'demo_only_records': len(only_demo),
            'shared_ids': len(both),
            'shared_text_mismatches': len(text_mismatch),
            'shared_metadata_mismatches': len(meta_mismatch),
            'shared_text_mismatch_sample': text_mismatch[:10],
            'demo_only_sample': only_demo[:10],
            'extra_chars': extra_chars,
            'extra_char_mean': round(extra_chars / len(only_full), 2) if only_full else 0,
            'extra_legal_status': dict(extra_status),
            'extra_demo_candidate': dict(extra_demo),
            'extra_review_flags': dict(extra_flags.most_common(40)),
            'extra_laws': dict(extra_laws.most_common(30)),
            'extra_record_kind': dict(extra_kinds),
            'exclusion_reason_combinations': dict(exclusion_reasons.most_common(40)),
            'identical_text_groups': len(overlap_groups),
            'records_in_identical_text_groups': overlapping,
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({
        'wrote': str(OUT),
        'full_records': full['records'],
        'full_sha256': full['sha256'],
        'full_bytes': full['bytes'],
        'demo_records': demo['records'],
        'demo_sha256': demo['sha256'],
        'additional': len(only_full),
        'structural_invalid': full['structural_invalid_count'],
        'duplicate_ids': full['duplicate_id_count'],
        'empty_text': full['empty_text'],
        'parse_errors': full['parse_error_count'],
        'char_mean_full': full['char_mean'],
        'char_total_full': full['char_total'],
        'extra_char_mean': report['comparison']['extra_char_mean'],
        'demo_candidate': full['demo_candidate'],
        'legal_status': full['legal_status'],
        'exclusion': report['comparison']['exclusion_reason_combinations'],
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
