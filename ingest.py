"""Safe-by-default demo ingestion CLI; paid requests require --live."""
import argparse
import json
import math
from config import load_settings
from rag.dataset_loader import load_dataset
from rag.manifest import build_manifest, utc_now
from rag.ingestion import ingest, write_report
from rag.vector_store import VectorStore, StoreError
from rag.embedder import Embedder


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
        if settings.data_path == settings.full_data_path or settings.data_path.name != 'legal_rag_demo_candidates.jsonl' or settings.ingest_expected_records != 2661:
            raise ValueError('Only the 2661-record MVP demo dataset is allowed')
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        size = min(settings.ingest_batch_size, settings.batch_size)
        plan = dict(status='PLANNED', dataset=dataset.path.name, checksum=dataset.checksum,
                    records=len(dataset.records), dimensions=settings.dimensions, batch_size=size,
                    batches=math.ceil(len(dataset.records) / size), collection=settings.collection_name,
                    storage=str(settings.chroma_path), existing_database_status='UNKNOWN: not opened to avoid writes')
        print(json.dumps(plan, indent=2))
        if not args.live:
            print('No API calls or persistent writes. Live integration readiness is not established by this dry run.')
            return 0
        if not settings.api_key.strip():
            raise ValueError('API key required for authorized ingestion')
        store = VectorStore(settings, build_manifest(settings, dataset))
        embedder = Embedder(settings)
        try:
            report = ingest(settings, dataset, store, embedder, limit=args.limit)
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
