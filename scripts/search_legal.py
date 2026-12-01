"""Terminal legal retrieval interface; paid embeddings require --live."""
from __future__ import annotations

import argparse
import json
import sys

from config import load_settings
from rag.context_builder import ContextBuilder
from rag.dataset_loader import load_dataset
from rag.embedder import Embedder
from rag.manifest import build_manifest
from rag.retrieval_types import (
    RetrievalAuthorizationError,
    RetrievalError,
    RetrievalFilters,
    RetrievalRequest,
)
from rag.retriever import LegalRetriever
from rag.vector_store import StoreError, VectorStore
from ai.api_client import ProviderError


def _configure_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass


def _print_json(payload) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _print_human(response, context=None) -> None:
    print(f'Query: {response.original_query}')
    print(f'Normalized: {response.normalized_query}')
    print(f'Mode: {response.mode} (effective={response.effective_mode})')
    print(f'Evidence status: {response.evidence_status}')
    print(f'Exact lookup status: {response.exact_lookup_status}')
    print(f'Returned: {response.returned_count} / candidates considered: {response.candidate_count}')
    if response.detected_references:
        print('Detected references:')
        for ref in response.detected_references:
            print(f'  - {ref.original_reference} -> article={ref.article_number} law={ref.law_name}')
    if response.ambiguous_references:
        print('Ambiguous references:')
        for ref in response.ambiguous_references:
            print(f'  - article={ref.article_number} law={ref.law_name or "unspecified"}')
    for passage in response.passages:
        src = passage.source_reference
        print('-' * 60)
        print(f'Rank {passage.rank}: {passage.record_id} [{passage.match_type}]')
        print(f'Law: {src.law_name} | Article: {src.article_label} | Status: {src.legal_status}')
        if passage.similarity is not None:
            print(f'Cosine similarity: {passage.similarity:.6f} (distance={passage.distance:.6f})')
        else:
            print('Cosine similarity: not assigned (exact match)')
        print(f'Reason: {passage.ranking_reason}')
        print(passage.text[:500])
    if response.warnings:
        print('Warnings:')
        for warning in response.warnings:
            print(f'  - {warning}')
    print('Usage:', json.dumps(response.usage, ensure_ascii=False))
    print('Timings:', json.dumps(response.timings, ensure_ascii=False))
    if context is not None:
        print('=' * 60)
        print(context.rendered_text)
        print(f'Context chars: {context.character_count}/{context.character_budget}; '
              f'included={context.included_count} omitted={context.omitted_count}')


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--query', required=True)
    parser.add_argument('--mode', choices=['auto', 'semantic', 'exact'], default='auto')
    parser.add_argument('--top-k', type=int)
    parser.add_argument('--candidate-k', type=int)
    parser.add_argument('--category')
    parser.add_argument('--law-name')
    parser.add_argument('--article-number')
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--show-context', action='store_true')
    return parser


def main(argv=None) -> int:
    _configure_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    embedder = None
    try:
        settings = load_settings()
        filters = None
        active = {}
        if args.category:
            active['category'] = args.category
        if args.law_name:
            active['law_name'] = args.law_name
        if args.article_number:
            active['article_number'] = str(args.article_number)
        if active:
            filters = RetrievalFilters(**active)
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        store = VectorStore(settings, build_manifest(settings, dataset)).initialize(create=False)
        embedder = Embedder(settings)
        retriever = LegalRetriever(settings, store, embedder)
        request = RetrievalRequest(
            query=args.query,
            top_k=args.top_k,
            candidate_k=args.candidate_k,
            mode=args.mode,
            filters=filters,
            allow_embeddings=bool(args.live),
        )
        response = retriever.retrieve(request)
        context = ContextBuilder(settings).build(response) if args.show_context else None
        if args.json:
            payload = response.to_dict()
            if context is not None:
                payload['context'] = context.to_dict()
            _print_json(payload)
        else:
            _print_human(response, context)
        return 0
    except RetrievalAuthorizationError as error:
        print(f'AUTHORIZATION REQUIRED: {error}')
        print('Exact-only lookup may run without --live; semantic search needs --live.')
        return 2
    except (ValueError, OSError, ProviderError, RetrievalError, StoreError) as error:
        print(f'FAIL: {type(error).__name__}: {error}')
        return 1
    finally:
        if embedder is not None:
            embedder.api.close()


if __name__ == '__main__':
    raise SystemExit(main())
