"""Bounded Persian embedding smoke test; dry-run unless --live is supplied."""
import argparse
import json
from pathlib import Path
from config import load_settings
from rag.embedder import Embedder
from rag.similarity import cosine_similarity
from ai.api_client import ProviderError

SINGLE = 'قراردادهای خصوصی در صورتی که مخالف صریح قانون نباشند، معتبر هستند.'
QUERIES = ('قرارداد خصوصی تحت چه شرایطی اعتبار قانونی دارد؟',
           'چه کسانی مشمول پرداخت مالیات‌های مستقیم هستند؟')


def select_records(path: Path) -> list[dict]:
    """Select unchanged provisions by metadata plus subject text; fail if absent."""
    with path.open(encoding='utf-8') as source:
        rows = [json.loads(line) for line in source if line.strip()]
    criteria = (
        lambda r: r['metadata'].get('category') == 'civil' and str(r['metadata'].get('article_number')) == '10',
        lambda r: r['metadata'].get('category') == 'commerce' and str(r['metadata'].get('article_number')) == '1' and 'شرکت' in r['text'],
        lambda r: r['metadata'].get('category') == 'tax' and str(r['metadata'].get('article_number')) == '1',
        lambda r: r['metadata'].get('category') == 'social' and 'بیمه' in r['text'],
        lambda r: r['metadata'].get('category') == 'civil' and str(r['metadata'].get('article_number')) == '30',
    )
    selected = []
    for matches in criteria:
        row = next((r for r in rows if matches(r)), None)
        if row is None:
            raise ValueError('Required legal sample missing; inspect dataset before live testing')
        selected.append(row)
    return selected


def enforce_budget(planned: int, limit: int) -> None:
    if planned > min(limit, 20):
        raise ValueError('Smoke test text-input budget exceeded before any request')


def _print_usage(usage: list[dict]) -> None:
    print('Request usage (null means unavailable; no costs estimated):')
    print(json.dumps(usage, ensure_ascii=True))


def run(settings, records, embedder) -> bool:
    enforce_budget(1 + len(records) + len(QUERIES), settings.test_max_texts)
    print('Progress: requesting single-document embedding...')
    single = embedder.embed_document(SINGLE)
    print('Single vector dimensions:', len(single), 'first five:', single[:5])
    print(f'Progress: requesting batch embeddings for {len(records)} legal records...')
    vectors = embedder.embed_documents([record['text'] for record in records])
    print(f'Progress: received {len(vectors)} document vectors')
    passed = True
    for query_number, (query, expected) in enumerate(zip(QUERIES, (0, 2)), start=1):
        print(f'Progress: requesting instructed query embedding {query_number}/{len(QUERIES)}...')
        query_vector = embedder.embed_query(query)
        scores = [cosine_similarity(query_vector, vector) for vector in vectors]
        order = sorted(range(len(records)), key=lambda index: scores[index], reverse=True)
        for rank, index in enumerate(order, 1):
            record = records[index]
            metadata = record['metadata']
            print(json.dumps(dict(rank=rank, score=scores[index], id=record['id'],
                                  law=metadata.get('law_name'), article=metadata.get('article_number'),
                                  source=metadata.get('source_file'), page=metadata.get('page_start'),
                                  preview=record['text'][:100]), ensure_ascii=True))
        success = order[0] == expected
        print('Semantic ranking:', 'PASS' if success else 'FAIL')
        passed &= success
    _print_usage(embedder.usage)
    if not passed:
        print('FAIL: semantic ranking did not match expected top results')
    return passed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Authorize paid embedding requests')
    args = parser.parse_args(argv)
    embedder = None
    try:
        settings = load_settings()
        records = select_records(settings.data_path)
        planned = 1 + len(records) + len(QUERIES)
        print('Planned embedding text inputs:', planned, '; limit:', settings.test_max_texts)
        enforce_budget(planned, settings.test_max_texts)
        print('Selected record IDs:', [r['id'] for r in records])
        if not args.live:
            print('PLAN: single Persian document, five real legal records, two instructed queries; no network used.')
            return 0
        print('Progress: starting live embedding smoke test...')
        embedder = Embedder(settings)
        try:
            return 0 if run(settings, records, embedder) else 1
        finally:
            embedder.api.close()
    except (ValueError, OSError, ProviderError) as error:
        print(f'FAIL: {type(error).__name__}: {error}')
        if embedder is not None and embedder.usage:
            _print_usage(embedder.usage)
        print('Smoke test could not complete; no successful semantic result claimed')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
