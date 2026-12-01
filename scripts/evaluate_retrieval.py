"""Bounded retrieval evaluation; paid query embeddings require --live."""
from __future__ import annotations

import argparse
import json
import sys

from config import load_settings
from rag.dataset_loader import load_dataset
from rag.embedder import Embedder
from rag.manifest import build_manifest, utc_now
from rag.retrieval_evaluator import (
    RetrievalEvaluator,
    dataset_fingerprint,
    load_evaluation_cases,
    write_evaluation_report,
)
from rag.retriever import LegalRetriever
from rag.vector_store import StoreError, VectorStore
from ai.api_client import ProviderError


def _configure_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass


def main(argv=None) -> int:
    _configure_stdout()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--limit', type=int)
    parser.add_argument('--split', choices=['dev', 'holdout', 'all'], default='all')
    parser.add_argument('--thresholds', default='',
                        help='Comma-separated experimental similarity thresholds, e.g. 0.4,0.5,0.6,0.7')
    args = parser.parse_args(argv)
    embedder = None
    try:
        settings = load_settings()
        cases = load_evaluation_cases(settings.eval_path)
        split = None if args.split == 'all' else args.split
        thresholds = None
        if args.thresholds.strip():
            thresholds = [float(part.strip()) for part in args.thresholds.split(',') if part.strip()]
            for value in thresholds:
                if not -1.0 <= value <= 1.0:
                    raise ValueError('Thresholds must be within [-1, 1]')
        if not args.live:
            selected = [case for case in cases if split is None or case.split == split]
            if args.limit is not None:
                if args.limit < 1:
                    raise ValueError('limit must be a positive integer')
                selected = selected[:args.limit]
            if len(selected) > settings.retrieval_eval_max_queries:
                raise ValueError('Evaluation query budget exceeded')
            report = dict(
                status='PLANNED',
                generated_at=utc_now(),
                queries=len(selected),
                query_ids=[case.query_id for case in selected],
                evaluation_dataset=str(settings.eval_path),
                evaluation_fingerprint=dataset_fingerprint(settings.eval_path),
                note='No embedding requests executed; pass --live to authorize paid query embeddings',
            )
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0

        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        store = VectorStore(settings, build_manifest(settings, dataset)).initialize(create=False)
        embedder = Embedder(settings)
        retriever = LegalRetriever(settings, store, embedder)
        evaluator = RetrievalEvaluator(settings, retriever)
        result = evaluator.evaluate(
            cases, allow_embeddings=True, limit=args.limit, split=split, thresholds=thresholds,
        )
        report = dict(
            generated_at=utc_now(),
            collection=settings.collection_name,
            embedding_model=settings.embedding_model,
            dataset_sha256=dataset.checksum,
            evaluation_dataset=str(settings.eval_path),
            evaluation_fingerprint=dataset_fingerprint(settings.eval_path),
            retrieval_configuration=dict(
                candidate_k=settings.retrieval_candidate_k,
                top_k=settings.retrieval_top_k,
                min_similarity=settings.retrieval_min_similarity,
                exact_lookup_enabled=settings.retrieval_exact_lookup_enabled,
            ),
            split=args.split,
            **result,
        )
        out = settings.eval_report_path / 'latest_report.json'
        write_evaluation_report(out, report)
        print(json.dumps({key: report[key] for key in report if key != 'per_query'},
                         ensure_ascii=False, indent=2))
        print(f'Wrote {out}')
        return 0 if result.get('failed', 0) == 0 else 1
    except (ValueError, OSError, ProviderError, StoreError) as error:
        print(f'FAIL: {type(error).__name__}: {error}')
        return 1
    finally:
        if embedder is not None:
            embedder.api.close()


if __name__ == '__main__':
    raise SystemExit(main())
