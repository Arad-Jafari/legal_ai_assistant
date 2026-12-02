"""Sequential, resumable ingestion. Chroma records are the source of truth."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
from time import perf_counter
import uuid
from ai.api_client import ProviderError
from rag.dataset_loader import adapt_metadata, canonical
from rag.manifest import utc_now
from rag.similarity import validate_vector
from rag.vector_store import StoreError


# Highest listed OpenRouter provider price for qwen/qwen3-embedding-8b on 2026-12-02
# (SiliconFlow). The configured catalog rate remains $0.01 / 1M. The ceiling is the
# spend guard so automatic routing cannot pass a cheaper estimate.
EMBEDDING_COST_CEILING_PER_1M = 0.04
TOKEN_UPPER_PER_CHAR = 1.0


def _available_token_total(entries: list[dict], key: str):
    """Sum reported tokens; None means unavailable, distinct from a true zero total."""
    values = [entry[key] for entry in entries if entry.get(key) is not None]
    return sum(values) if values else None


@contextmanager
def writer_lock(path: Path):
    """OS-owned nonblocking lock; automatically released even after a crash."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        handle.seek(0, 2)
        if not handle.tell():
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise StoreError('Another ingestion process holds the writer lock') from None
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def write_report(path: Path, report: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
            json.dump(report, output, ensure_ascii=False, indent=2, allow_nan=False)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _read_spend(path: Path) -> float:
    if not path.is_file():
        return 0.0
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
        amount = float(payload.get('estimated_cost_ceiling_usd') or 0)
    except (OSError, ValueError, TypeError):
        raise StoreError('Embedding spend ledger is unreadable') from None
    if amount < 0 or amount != amount or amount == float('inf'):
        raise StoreError('Embedding spend ledger is invalid')
    return amount


def _batch_token_upper(texts: list[str]) -> int:
    return max(1, int(sum(len(text) for text in texts) * TOKEN_UPPER_PER_CHAR))


def _actual_batch_tokens(entry: dict | None, texts: list[str]) -> int:
    tokens = None if entry is None else entry.get('prompt_tokens')
    if type(tokens) is int and tokens >= 0:
        return tokens
    return _batch_token_upper(texts)


def verify_records(store, dataset, settings) -> dict:
    """Validate all existing rows and return missing IDs; never embeds text."""
    store.check_compatibility()
    identifiers = store.all_ids()
    if len(set(identifiers)) != len(identifiers) or set(identifiers) - set(dataset.hashes):
        raise StoreError('Duplicate or unexpected stored record IDs')
    source = {row['id']: row for row in dataset.records}
    for start in range(0, len(identifiers), 64):
        batch = identifiers[start:start + 64]
        rows = store.get_records(batch)
        if set(rows) != set(batch):
            raise StoreError('Stored IDs could not be fetched consistently')
        for identifier, stored in rows.items():
            original = source[identifier]
            if stored['document'] != original['text'] or stored['metadata'] != adapt_metadata(original, dataset, settings.ingest_schema_version):
                raise StoreError('Stored document, metadata, or record fingerprint conflict')
            validate_vector(stored['embedding'], settings.dimensions)
            if json.loads(stored['metadata']['_ingest_original_metadata']) != original['metadata']:
                raise StoreError('Original metadata is not recoverable')
    missing = [row['id'] for row in dataset.records if row['id'] not in set(identifiers)]
    return dict(stored=len(identifiers), expected=len(source), missing_ids=missing,
                status='COMPLETED' if not missing else ('PARTIAL' if identifiers else 'EMPTY'))


def ingest(settings, dataset, store, embedder, *, limit=None, progress=print,
           max_estimated_cost_usd: float | None = None,
           cost_ceiling_per_1m: float = EMBEDDING_COST_CEILING_PER_1M):
    """Run under one writer lock; atomically report success or partial failure."""
    started = perf_counter()
    usage_start = len(embedder.usage)
    batch_in_progress = False
    report = dict(run_id=str(uuid.uuid4()), dataset=dataset.path.name, dataset_sha256=dataset.checksum,
                  collection=settings.collection_name, model=settings.embedding_model,
                  dimensions=settings.dimensions, start=utc_now(), end=None,
                  total_records=len(dataset.records), existing_records=0, skipped_records=0,
                  newly_embedded=0, newly_persisted=0, remaining_records=len(dataset.records),
                  failed_batches=0, logical_api_requests=0, http_attempts=0, usage=[], status='FAILED',
                  processing_seconds=0.0, database_write_seconds=0.0, error=None,
                  max_estimated_cost_usd=max_estimated_cost_usd,
                  cost_ceiling_per_1m=cost_ceiling_per_1m,
                  estimated_cost_ceiling_usd=0.0, estimated_cost_configured_usd=None)
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError('Pilot limit must be a positive integer')
    if max_estimated_cost_usd is not None and (
            not isinstance(max_estimated_cost_usd, (int, float)) or isinstance(max_estimated_cost_usd, bool)
            or max_estimated_cost_usd <= 0):
        raise ValueError('Embedding budget must be a positive number of USD')
    if not isinstance(cost_ceiling_per_1m, (int, float)) or isinstance(cost_ceiling_per_1m, bool) or cost_ceiling_per_1m <= 0:
        raise ValueError('Embedding cost ceiling must be a positive number')
    spend_path = settings.ingest_log_path / 'spend_ledger.json'
    spent = _read_spend(spend_path) if max_estimated_cost_usd is not None else 0.0
    with writer_lock(settings.chroma_path / '.ingest.lock'):
        try:
            store.initialize()
            state = verify_records(store, dataset, settings)
            report['existing_records'] = report['skipped_records'] = state['stored']
            pending = [row for row in dataset.records if row['id'] in set(state['missing_ids'])]
            selected = pending if limit is None else pending[:limit]
            progress(f"Total {len(dataset.records)}; existing/skipped {state['stored']}; missing {len(pending)}; selected {len(selected)}")
            batch_size = min(settings.ingest_batch_size, settings.batch_size)
            for start in range(0, len(selected), batch_size):
                batch = selected[start:start + batch_size]
                texts = [row['text'] for row in batch]
                if max_estimated_cost_usd is not None:
                    projected = spent + (_batch_token_upper(texts) / 1_000_000) * cost_ceiling_per_1m
                    if projected > max_estimated_cost_usd:
                        raise StoreError('Approved embedding budget would be exceeded')
                batch_in_progress = True
                tick = perf_counter()
                try:
                    vectors = embedder.embed_documents(texts)
                finally:
                    report['processing_seconds'] += perf_counter() - tick
                report['newly_embedded'] += len(vectors)
                if len(vectors) != len(batch):
                    raise StoreError('Incomplete embedding batch')
                for vector in vectors:
                    validate_vector(vector, settings.dimensions)
                ids = [row['id'] for row in batch]
                metadata = [adapt_metadata(row, dataset, settings.ingest_schema_version) for row in batch]
                tick = perf_counter()
                try:
                    store.upsert_records(ids, [row['text'] for row in batch], vectors, metadata)
                    written = store.get_records(ids)
                finally:
                    report['database_write_seconds'] += perf_counter() - tick
                if set(written) != set(ids) or any(written[i]['metadata'] != m or written[i]['document'] != row['text']
                                                  for i, m, row in zip(ids, metadata, batch)):
                    raise StoreError('Batch persistence verification failed')
                report['newly_persisted'] += len(batch)
                usage_entry = embedder.usage[-1] if embedder.usage else None
                tokens = _actual_batch_tokens(usage_entry, texts)
                batch_cost = (tokens / 1_000_000) * cost_ceiling_per_1m
                spent += batch_cost
                report['estimated_cost_ceiling_usd'] = round(spent, 8)
                if max_estimated_cost_usd is not None:
                    write_report(spend_path, dict(
                        estimated_cost_ceiling_usd=report['estimated_cost_ceiling_usd'],
                        cost_ceiling_per_1m=cost_ceiling_per_1m,
                        currency='USD',
                    ))
                    if spent > max_estimated_cost_usd:
                        raise StoreError('Approved embedding budget exceeded after the last persisted batch')
                report['remaining_records'] = len(dataset.records) - state['stored'] - report['newly_persisted']
                store.mark_successful_update()
                batch_in_progress = False
                report['status'] = 'PARTIAL'
                progress(f"Persisted {state['stored'] + report['newly_persisted']}/{len(dataset.records)}; remaining {report['remaining_records']}")
                report['usage'] = list(embedder.usage[usage_start:])
                report['logical_api_requests'] = len(report['usage'])
                write_report(settings.ingest_report_path, report)
            final = verify_records(store, dataset, settings)
            report['remaining_records'] = len(final['missing_ids'])
            report['status'] = 'COMPLETED' if not final['missing_ids'] else 'PARTIAL'
        except Exception as error:
            report['failed_batches'] += int(batch_in_progress)
            if isinstance(error, (StoreError, ProviderError)):
                # ProviderError and StoreError are already sanitized.
                report['error'] = str(error)
            else:
                report['error'] = (
                    f'{type(error).__name__}: ingestion stopped; '
                    'inspect collection integrity before resuming'
                )
            # A write may have succeeded before throwing. Reconcile from actual DB.
            try:
                final = verify_records(store, dataset, settings)
                report['newly_persisted'] = max(0, final['stored'] - report['existing_records'])
                report['remaining_records'] = len(final['missing_ids'])
            except Exception:
                report['persistence_state_unknown'] = True
            report['status'] = 'FAILED'
        except KeyboardInterrupt:
            report['error'] = 'Interrupted by operator; resume checks actual database records'
            report['failed_batches'] += int(batch_in_progress)
            raise
        finally:
            report['usage'] = list(embedder.usage[usage_start:])
            report['logical_api_requests'] = len(report['usage'])
            attempts = [entry.get('http_attempts') for entry in report['usage'] if type(entry.get('http_attempts')) is int]
            report['http_attempts'] = sum(attempts) if attempts else None
            report['max_retries'] = settings.max_retries
            report['max_http_attempts_per_request'] = settings.max_retries + 1
            report['available_prompt_tokens'] = _available_token_total(report['usage'], 'prompt_tokens')
            prompt_tokens = report['available_prompt_tokens']
            if prompt_tokens is None:
                report['estimated_cost_configured_usd'] = None
            else:
                report['estimated_cost_configured_usd'] = round(
                    (prompt_tokens / 1_000_000) * settings.cost_embedding_input_per_1m, 8)
            if max_estimated_cost_usd is not None:
                report['estimated_cost_ceiling_usd'] = round(spent, 8)
            elif prompt_tokens is not None:
                report['estimated_cost_ceiling_usd'] = round((prompt_tokens / 1_000_000) * cost_ceiling_per_1m, 8)
            report['available_total_tokens'] = _available_token_total(report['usage'], 'total_tokens')
            report['usage_complete'] = bool(report['usage']) and all(
                u.get('total_tokens') is not None for u in report['usage']
            )
            report['end'] = utc_now()
            report['duration_seconds'] = perf_counter() - started
            write_report(settings.ingest_report_path, report)
            write_report(settings.ingest_log_path / f"{report['run_id']}.json", report)
    return report
