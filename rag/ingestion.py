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


def ingest(settings, dataset, store, embedder, *, limit=None, progress=print):
    """Run under one writer lock; atomically report success or partial failure."""
    started = perf_counter()
    usage_start = len(embedder.usage)
    batch_in_progress = False
    report = dict(run_id=str(uuid.uuid4()), dataset=dataset.path.name, dataset_sha256=dataset.checksum,
                  collection=settings.collection_name, model=settings.embedding_model,
                  dimensions=settings.dimensions, start=utc_now(), end=None,
                  total_records=len(dataset.records), existing_records=0, skipped_records=0,
                  newly_embedded=0, newly_persisted=0, remaining_records=len(dataset.records),
                  failed_batches=0, logical_api_requests=0, usage=[], status='FAILED',
                  processing_seconds=0.0, database_write_seconds=0.0, error=None)
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError('Pilot limit must be a positive integer')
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
                batch_in_progress = True
                tick = perf_counter()
                try:
                    vectors = embedder.embed_documents([row['text'] for row in batch])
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
            report['available_prompt_tokens'] = _available_token_total(report['usage'], 'prompt_tokens')
            report['available_total_tokens'] = _available_token_total(report['usage'], 'total_tokens')
            report['usage_complete'] = bool(report['usage']) and all(
                u.get('total_tokens') is not None for u in report['usage']
            )
            report['end'] = utc_now()
            report['duration_seconds'] = perf_counter() - started
            write_report(settings.ingest_report_path, report)
            write_report(settings.ingest_log_path / f"{report['run_id']}.json", report)
    return report
