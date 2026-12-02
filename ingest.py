"""Safe-by-default ingestion CLI; paid requests require --live."""
import argparse
import json
import math
import os
from config import ROOT, load_settings
from rag.dataset_loader import load_dataset
from rag.manifest import build_manifest, utc_now
from rag.ingestion import EMBEDDING_COST_CEILING_PER_1M, ingest, write_report
from rag.vector_store import VectorStore, StoreError
from rag.embedder import Embedder

V2_COLLECTION = 'iranian_legal_qwen3_embedding_8b_v2'
V1_CHROMA = (ROOT / 'storage' / 'chroma').resolve()


def knowledge_base_mode(settings) -> str:
    """Allow the original demo collection or an isolated full-dataset V2 collection."""
    if (settings.data_path.name == 'legal_rag_demo_candidates.jsonl'
            and settings.ingest_expected_records == 2661
            and settings.collection_name == 'iranian_legal_qwen3_embedding_8b_v1'):
        return 'v1'
    isolated_v2 = (
        settings.data_path.name == 'legal_rag_all.jsonl'
        and settings.data_path.resolve() == settings.full_data_path.resolve()
        and settings.ingest_expected_records == 3856
        and settings.collection_name == V2_COLLECTION
        and settings.chroma_path.name == 'chroma_v2'
        and settings.chroma_path.resolve() != V1_CHROMA
    )
    if isolated_v2:
        return 'v2'
    raise ValueError('Only the 2661-record V1 demo dataset or the isolated 3856-record V2 dataset is allowed')


def _v2_budget() -> float:
    raw = os.environ.get('INGEST_MAX_ESTIMATED_COST_USD', '0.20')
    try:
        budget = float(raw)
    except (TypeError, ValueError):
        raise ValueError('INGEST_MAX_ESTIMATED_COST_USD must be a positive number') from None
    if budget <= 0 or budget > 0.20:
        raise ValueError('V2 embedding budget must be within (0, 0.20] USD')
    return budget


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true')
    mode.add_argument('--live', action='store_true')
    parser.add_argument('--limit', type=int)
    args = parser.parse_args(argv)
    if args.limit is not None and (not args.live or args.limit < 1):
        parser.error('--limit requires --live and a positive integer')
    settings = None
    try:
        settings = load_settings()
        mode = knowledge_base_mode(settings)
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        size = min(settings.ingest_batch_size, settings.batch_size)
        batches = math.ceil(len(dataset.records) / size)
        plan = dict(status='PLANNED', knowledge_base=mode, dataset=dataset.path.name, checksum=dataset.checksum,
                    records=len(dataset.records), dimensions=settings.dimensions, batch_size=size,
                    batches=batches, collection=settings.collection_name,
                    storage=str(settings.chroma_path),
                    max_http_attempts=batches * (settings.max_retries + 1),
                    existing_database_status='UNKNOWN: not opened to avoid writes')
        if mode == 'v2':
            plan['max_estimated_cost_usd'] = _v2_budget()
            plan['cost_ceiling_per_1m'] = EMBEDDING_COST_CEILING_PER_1M
        print(json.dumps(plan, indent=2))
        if not args.live:
            print('No API calls or persistent writes. Live integration readiness is not established by this dry run.')
            return 0
        if not settings.api_key.strip():
            raise ValueError('API key required for authorized ingestion')
        store = VectorStore(settings, build_manifest(settings, dataset))
        embedder = Embedder(settings)
        try:
            budget = _v2_budget() if mode == 'v2' else None
            report = ingest(settings, dataset, store, embedder, limit=args.limit,
                            max_estimated_cost_usd=budget)
            print(json.dumps(report, ensure_ascii=True))
            return 1 if report['status'] == 'FAILED' else 0
        finally:
            embedder.api.close()
    except Exception as error:
        print(f'FAILED: {type(error).__name__}; preflight, compatibility, or ingestion failed; no completion claimed')
        # A lock loser must not overwrite the active writer's report.
        if args.live and settings is not None and not isinstance(error, StoreError):
            write_report(settings.ingest_report_path, dict(status='FAILED', end=utc_now(), error=type(error).__name__))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
