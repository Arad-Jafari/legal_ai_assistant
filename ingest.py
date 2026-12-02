"""Safe-by-default ingestion CLI; paid GapGPT requests require --live."""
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
from rag.knowledge_base import V3_COLLECTION

V3_CHROMA_NAMES = frozenset({'chroma_v3', 'v3'})


def knowledge_base_mode(settings) -> str:
    """Allow isolated full-dataset V3 GapGPT collection only for live production ingest."""
    isolated_v3 = (
        settings.provider == 'gapgpt'
        and settings.data_path.name == 'legal_rag_all.jsonl'
        and settings.data_path.resolve() == settings.full_data_path.resolve()
        and settings.ingest_expected_records == 3856
        and settings.collection_name == V3_COLLECTION
        and settings.dimensions == 3072
        and settings.embedding_model == 'gemini-embedding-001'
        and (
            settings.chroma_path.name in V3_CHROMA_NAMES
            or settings.chroma_path.as_posix().endswith('/chroma/v3')
            or settings.chroma_path.as_posix().endswith('\\chroma\\v3')
        )
    )
    if isolated_v3:
        return 'v3'
    raise ValueError('Only the isolated 3856-record GapGPT V3 dataset path is allowed for ingestion')


def _v3_budget() -> float:
    raw = os.environ.get('INGEST_MAX_ESTIMATED_COST_USD', '2.00')
    try:
        budget = float(raw)
    except (TypeError, ValueError):
        raise ValueError('INGEST_MAX_ESTIMATED_COST_USD must be a positive number') from None
    if budget <= 0 or budget > 5.0:
        raise ValueError('V3 embedding budget must be within (0, 5.0] USD')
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
        mode_name = knowledge_base_mode(settings)
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        size = min(settings.ingest_batch_size, settings.batch_size)
        batches = math.ceil(len(dataset.records) / size)
        plan = dict(
            status='PLANNED', knowledge_base=mode_name, provider=settings.provider,
            dataset=dataset.path.name, checksum=dataset.checksum,
            records=len(dataset.records), dimensions=settings.dimensions, batch_size=size,
            batches=batches, collection=settings.collection_name,
            embedding_model=settings.embedding_model, base_url=settings.base_url,
            storage=str(settings.chroma_path),
            max_http_attempts=batches * (settings.max_retries + 1),
            existing_database_status='UNKNOWN: not opened to avoid writes',
            max_estimated_cost_usd=_v3_budget(),
            cost_ceiling_per_1m=EMBEDDING_COST_CEILING_PER_1M,
        )
        print(json.dumps(plan, indent=2))
        if not args.live:
            print('No API calls or persistent writes. Live integration readiness is not established by this dry run.')
            return 0
        if not settings.api_key.strip():
            raise ValueError('GAPGPT_API_KEY required for authorized ingestion')
        if 'openrouter.ai' in settings.base_url:
            raise ValueError('OpenRouter base URL is not allowed for V3 ingestion')
        store = VectorStore(settings, build_manifest(settings, dataset))
        embedder = Embedder(settings)
        try:
            report = ingest(settings, dataset, store, embedder, limit=args.limit,
                            max_estimated_cost_usd=_v3_budget())
            print(json.dumps({k: v for k, v in report.items() if k != 'usage'}, ensure_ascii=True))
            return 1 if report['status'] == 'FAILED' else 0
        finally:
            embedder.api.close()
    except Exception as error:
        print(f'FAILED: {type(error).__name__}; preflight, compatibility, or ingestion failed; no completion claimed')
        if args.live and settings is not None and not isinstance(error, StoreError):
            write_report(settings.ingest_report_path, dict(status='FAILED', end=utc_now(), error=type(error).__name__))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
