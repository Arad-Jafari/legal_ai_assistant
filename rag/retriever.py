"""Legal retrieval: exact lookup, semantic search, ranking, and evidence status."""
from __future__ import annotations

from ai.latency import timed

import json
from time import perf_counter

from rag.legal_reference import ExactReferenceIndex, IndexedRecord, extract_legal_references
from rag.query_processor import process_query
from rag.retrieval_types import (
    LegalReference,
    MODES,
    RetrievalAuthorizationError,
    RetrievalError,
    RetrievalFilters,
    RetrievalRequest,
    RetrievalResponse,
    RetrievedPassage,
    SourceReference,
)
from rag.vector_store import StoreError


def cosine_similarity_from_distance(distance: float) -> float:
    """Chroma cosine space stores distance = 1 - cosine_similarity."""
    return 1.0 - float(distance)


def recover_original_metadata(metadata: dict) -> dict:
    raw = metadata.get('_ingest_original_metadata')
    if isinstance(raw, str):
        try:
            original = json.loads(raw)
            if isinstance(original, dict):
                return original
        except json.JSONDecodeError:
            pass
    return {key: value for key, value in metadata.items() if not str(key).startswith('_ingest_')}


def build_source_reference(record_id: str, metadata: dict) -> SourceReference:
    original = recover_original_metadata(metadata)

    def optional(key):
        value = original.get(key, metadata.get(key))
        return value if value is not None else None

    return SourceReference(
        record_id=record_id,
        law_name=optional('law_name'),
        instrument_label=optional('instrument_label'),
        article_number=str(optional('article_number')) if optional('article_number') is not None else None,
        article_label=optional('article_label'),
        page_start=optional('page_start') if type(optional('page_start')) is int else None,
        page_end=optional('page_end') if type(optional('page_end')) is int else None,
        source_file=optional('source_file'),
        source_url=optional('source_url'),
        source_version=optional('source_version'),
        legal_status=optional('legal_status'),
        requires_review=optional('requires_review') if type(optional('requires_review')) is bool else None,
        review_flags=optional('review_flags') if isinstance(optional('review_flags'), str) else None,
        citation_label=optional('citation_label'),
        category=optional('category'),
        record_kind=optional('record_kind'),
        part=optional('part') if type(optional('part')) is int else None,
        parts=optional('parts') if type(optional('parts')) is int else None,
    )


class LegalRetriever:
    def __init__(self, settings, store, embedder, reference_index: ExactReferenceIndex | None = None):
        self.settings = settings
        self.store = store
        self.embedder = embedder
        self._index = reference_index

    @timed('exact_index_initialization')
    def ensure_index(self) -> ExactReferenceIndex:
        if self._index is not None:
            return self._index
        rows = {}
        for item in self.store.iter_metadata_batches():
            rows[item['id']] = dict(document=item['document'], metadata=item['metadata'])
        self._index = ExactReferenceIndex.from_store_records(rows)
        return self._index

    def _resolve_limits(self, request: RetrievalRequest) -> tuple[int, int, float | None]:
        top_k = self.settings.retrieval_top_k if request.top_k is None else request.top_k
        candidate_k = self.settings.retrieval_candidate_k if request.candidate_k is None else request.candidate_k
        if type(top_k) is not int or top_k < 1:
            raise ValueError('top_k must be a positive integer')
        if top_k > self.settings.retrieval_max_top_k:
            raise ValueError(f'top_k cannot exceed {self.settings.retrieval_max_top_k}')
        if type(candidate_k) is not int or candidate_k < top_k:
            raise ValueError('candidate_k must be an integer >= top_k')
        if candidate_k > 100:
            raise ValueError('candidate_k exceeds supported maximum')
        threshold = self.settings.retrieval_min_similarity if request.min_similarity is None else request.min_similarity
        if threshold is not None and (not isinstance(threshold, (int, float)) or isinstance(threshold, bool)
                                      or not -1.0 <= float(threshold) <= 1.0):
            raise ValueError('min_similarity must be within [-1, 1]')
        return top_k, candidate_k, None if threshold is None else float(threshold)

    def _usage_snapshot(self, start_index: int) -> dict:
        entries = list(self.embedder.usage[start_index:])
        prompt_values = [row.get('prompt_tokens') for row in entries if row.get('prompt_tokens') is not None]
        total_values = [row.get('total_tokens') for row in entries if row.get('total_tokens') is not None]
        requested = None
        returned = None
        for row in entries:
            if requested is None and row.get('requested_model'):
                requested = row.get('requested_model')
            if row.get('returned_model'):
                returned = row.get('returned_model')
        if requested is None and entries:
            requested = self.settings.embedding_model
        return dict(
            logical_api_requests=len(entries),
            available_prompt_tokens=sum(prompt_values) if prompt_values else None,
            available_total_tokens=sum(total_values) if total_values else None,
            usage_complete=bool(entries) and all(row.get('total_tokens') is not None for row in entries),
            requested_model=requested,
            returned_model=returned,
            entries=entries,
        )

    def _passage_from_indexed(self, row: IndexedRecord, rank: int, match_type: str, reason: str) -> RetrievedPassage:
        return RetrievedPassage(
            record_id=row.record_id,
            text=row.document,
            metadata=row.original_metadata,
            rank=rank,
            distance=None,
            similarity=None,
            match_type=match_type,
            source_reference=build_source_reference(row.record_id, row.metadata),
            ranking_reason=reason,
        )

    def _passage_from_semantic(self, row: dict, rank: int, reason: str) -> RetrievedPassage:
        distance = float(row['distance'])
        similarity = cosine_similarity_from_distance(distance)
        original = recover_original_metadata(row['metadata'])
        return RetrievedPassage(
            record_id=row['id'],
            text=row['document'],
            metadata=original,
            rank=rank,
            distance=distance,
            similarity=similarity,
            match_type='semantic',
            source_reference=build_source_reference(row['id'], row['metadata']),
            ranking_reason=reason,
        )

    @timed('exact_lookup')
    def _exact_lookup(self, references: list[LegalReference], filters: RetrievalFilters | None) -> dict:
        index = self.ensure_index()
        exact_rows: list[IndexedRecord] = []
        ambiguous: list[LegalReference] = []
        missing: list[LegalReference] = []
        statuses = []
        for reference in references:
            result = index.lookup(reference, filters)
            statuses.append(result['status'])
            if result['status'] == 'exact':
                exact_rows.extend(result['matches'])
            elif result['status'] == 'ambiguous':
                ambiguous.append(LegalReference(
                    original_reference=reference.original_reference,
                    article_number=reference.article_number,
                    reference_kind=reference.reference_kind,
                    law_name=reference.law_name,
                    instrument_label=reference.instrument_label,
                    category=reference.category,
                    ambiguous=True,
                ))
                # Expose candidates without silently choosing a single instrument/law.
                exact_rows.extend(result['matches'])
            elif result['status'] == 'missing':
                missing.append(reference)
        # Deduplicate exact rows while preserving instrument/part order.
        unique = []
        seen = set()
        for row in exact_rows:
            if row.record_id in seen:
                continue
            seen.add(row.record_id)
            unique.append(row)
        if ambiguous and not unique:
            status = 'ambiguous'
        elif unique and ambiguous:
            status = 'partial_ambiguous'
        elif unique:
            status = 'exact'
        elif missing and not ambiguous:
            status = 'missing'
        elif not references:
            status = 'none'
        else:
            status = statuses[0] if statuses else 'none'
        return dict(status=status, matches=unique, ambiguous=ambiguous, missing=missing)

    def _semantic_search(self, normalized_query: str, candidate_k: int, filters: RetrievalFilters | None,
                         allow_embeddings: bool, usage_start: int) -> tuple[list[dict], float, float]:
        del usage_start  # Usage is captured from embedder.usage by the caller.
        if not allow_embeddings:
            raise RetrievalAuthorizationError(
                'Semantic retrieval requires --live authorization before any embedding request'
            )
        started = perf_counter()
        vector = self.embedder.embed_query(normalized_query)
        embed_seconds = perf_counter() - started
        where = filters.to_chroma_where() if filters is not None else None
        started = perf_counter()
        try:
            rows = self.store.query_by_vector(vector, candidate_k, where=where)
        except StoreError:
            raise
        except Exception as error:
            raise RetrievalError('Semantic search failed') from error
        search_seconds = perf_counter() - started
        return rows, embed_seconds, search_seconds

    @timed('retrieval_merge_filter_order')
    def _merge_passages(self, exact_rows: list[IndexedRecord], semantic_rows: list[dict],
                        top_k: int, threshold: float | None, warnings: list[str]) -> list[RetrievedPassage]:
        passages: list[RetrievedPassage] = []
        seen = set()
        for row in exact_rows:
            if row.record_id in seen:
                continue
            seen.add(row.record_id)
            passages.append(self._passage_from_indexed(
                row, rank=0, match_type='exact',
                reason='exact legal reference candidate; no cosine score assigned',
            ))
        semantic_sorted = sorted(
            semantic_rows,
            key=lambda row: (-cosine_similarity_from_distance(row['distance']), row['id']),
        )
        for row in semantic_sorted:
            similarity = cosine_similarity_from_distance(row['distance'])
            if threshold is not None and similarity < threshold:
                continue
            if row['id'] in seen:
                # Preserve exact provenance; note semantic support without fabricating scores.
                for passage in passages:
                    if passage.record_id == row['id'] and passage.match_type == 'exact':
                        passage.match_type = 'exact+semantic'
                        passage.distance = float(row['distance'])
                        passage.similarity = similarity
                        passage.ranking_reason = (
                            'exact legal reference match also present in semantic candidates; '
                            f'similarity={similarity:.6f} is descriptive only'
                        )
                continue
            seen.add(row['id'])
            passages.append(self._passage_from_semantic(
                row, rank=0, reason=f'semantic cosine similarity={similarity:.6f}',
            ))
        selected = passages[:top_k]
        for index, passage in enumerate(selected, start=1):
            passage.rank = index
            status = passage.source_reference.legal_status
            if status and status != 'verified':
                warnings.append(
                    f'{passage.record_id} legal_status={status!r}; not presented as verified authority'
                )
            if passage.source_reference.requires_review:
                warnings.append(f'{passage.record_id} requires_review=true')
        return selected

    def _evidence_status(self, passages: list[RetrievedPassage], exact_info: dict,
                         threshold: float | None) -> str:
        if exact_info.get('status') == 'ambiguous' and not passages:
            return 'AMBIGUOUS_REFERENCE'
        if not passages:
            if exact_info.get('status') == 'missing':
                return 'NO_RESULTS'
            return 'NO_RESULTS'
        if exact_info.get('status') in {'ambiguous', 'partial_ambiguous'}:
            return 'AMBIGUOUS_REFERENCE'
        if threshold is None:
            return 'CANDIDATE_EVIDENCE_AVAILABLE'
        return 'UNASSESSED'

    @timed('retrieval')
    def retrieve(self, request: RetrievalRequest) -> RetrievalResponse:
        if request.mode not in MODES:
            raise ValueError("mode must be one of: semantic, exact, auto")
        if request.filters is not None and not isinstance(request.filters, RetrievalFilters):
            raise ValueError('filters must be RetrievalFilters')
        top_k, candidate_k, threshold = self._resolve_limits(request)
        timings = {}
        warnings = []
        usage_start = len(self.embedder.usage)
        started_total = perf_counter()

        started = perf_counter()
        processed = process_query(request.query, self.settings.retrieval_query_max_chars)
        timings['query_normalization_seconds'] = perf_counter() - started

        started = perf_counter()
        references = extract_legal_references(processed.normalized)
        timings['reference_extraction_seconds'] = perf_counter() - started

        exact_info = dict(status='none', matches=[], ambiguous=[], missing=[])
        semantic_rows: list[dict] = []
        timings['exact_lookup_seconds'] = 0.0
        timings['query_embedding_seconds'] = 0.0
        timings['chromadb_search_seconds'] = 0.0

        mode = request.mode
        run_exact = mode in {'exact', 'auto'} and self.settings.retrieval_exact_lookup_enabled and bool(references)
        if run_exact:
            started = perf_counter()
            exact_info = self._exact_lookup(references, request.filters)
            timings['exact_lookup_seconds'] = perf_counter() - started

        # Auto routing: exact-only for short explicit lookups; otherwise complement with semantics.
        lookup_like = bool(references) and len(processed.normalized) <= 80 and any(
            token in processed.normalized for token in ('ماده', 'اصل', 'تبصره', 'مواد')
        ) and not any(token in processed.normalized for token in (
            'آیا', 'چیست', 'چه ', 'چگونه', 'چرا', 'تحت چه', 'مشمول', 'شرایط',
        ))

        if mode == 'exact':
            run_semantic = False
        elif mode == 'semantic':
            run_semantic = True
        elif exact_info['status'] in {'exact', 'ambiguous'} and lookup_like:
            run_semantic = False
        else:
            run_semantic = True

        if run_exact and run_semantic:
            effective_mode = 'auto'
        elif run_exact:
            effective_mode = 'exact'
        else:
            effective_mode = 'semantic'

        if run_semantic:
            try:
                semantic_rows, embed_s, search_s = self._semantic_search(
                    processed.normalized, candidate_k, request.filters, request.allow_embeddings, usage_start
                )
                timings['query_embedding_seconds'] = embed_s
                timings['chromadb_search_seconds'] = search_s
            except RetrievalAuthorizationError:
                raise
            except StoreError as error:
                raise RetrievalError(str(error)) from error

        started = perf_counter()
        passages = self._merge_passages(exact_info['matches'], semantic_rows, top_k, threshold, warnings)
        timings['result_processing_seconds'] = perf_counter() - started
        timings['total_retrieval_seconds'] = perf_counter() - started_total

        if threshold is None and passages and any(p.match_type != 'exact' for p in passages):
            warnings.append(
                'No calibrated RETRIEVAL_MIN_SIMILARITY configured; semantic scores are unassessed '
                'and do not establish legal sufficiency'
            )
        if exact_info['ambiguous']:
            warnings.append('Ambiguous legal reference; multiple instruments or laws share the article number')
        for missing in exact_info['missing']:
            warnings.append(
                f"Exact reference not found in demo knowledge base: {missing.original_reference}"
            )

        evidence = self._evidence_status(passages, exact_info, threshold)
        usage = self._usage_snapshot(usage_start)
        return RetrievalResponse(
            original_query=processed.original,
            normalized_query=processed.normalized,
            mode=mode,
            effective_mode=effective_mode,
            passages=passages,
            detected_references=references,
            evidence_status=evidence,
            candidate_count=len(semantic_rows) + len(exact_info['matches']),
            returned_count=len(passages),
            warnings=list(dict.fromkeys(warnings)),
            usage=usage,
            timings=timings,
            ambiguous_references=exact_info['ambiguous'],
            exact_lookup_status=exact_info['status'],
            planned=False,
        )
