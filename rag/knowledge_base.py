"""Versioned legal knowledge-base contract. Indexing is not legal approval."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

# --- Legacy V2 (Qwen / OpenRouter) — preserved for rollback only ---
V2_VERSION = 'v2'
V2_COLLECTION = 'iranian_legal_qwen3_embedding_8b_v2'
V2_DATASET_FILENAME = 'legal_rag_all.jsonl'
V2_DATASET_SHA256 = '3776c0b5560e6d07c0a2469903ba9f8279f99954c61685e12d17cebdc10ad07b'
V2_DATASET_BYTES = 5766476
V2_RECORDS = 3856
V2_EMBEDDING_MODEL = 'qwen/qwen3-embedding-8b'
V2_DIMENSIONS = 4096
V2_DISTANCE = 'cosine'
V1_COLLECTION = 'iranian_legal_qwen3_embedding_8b_v1'

# --- Active V3 (Gemini Embedding via GapGPT) ---
V3_VERSION = 'v3'
V3_COLLECTION = 'iranian_legal_gemini_embedding_001_v3'
V3_DATASET_FILENAME = 'legal_rag_all.jsonl'
V3_DATASET_SHA256 = V2_DATASET_SHA256
V3_DATASET_BYTES = V2_DATASET_BYTES
V3_RECORDS = 3856
V3_EMBEDDING_MODEL = 'gemini-embedding-001'
V3_DIMENSIONS = 3072
V3_DISTANCE = 'cosine'
V3_PROVIDER = 'gapgpt'

ACTIVE_VERSION = V3_VERSION
ACTIVE_COLLECTION = V3_COLLECTION
ACTIVE_DATASET_SHA256 = V3_DATASET_SHA256
ACTIVE_RECORDS = V3_RECORDS
ACTIVE_EMBEDDING_MODEL = V3_EMBEDDING_MODEL
ACTIVE_DIMENSIONS = V3_DIMENSIONS
ACTIVE_DISTANCE = V3_DISTANCE
ACTIVE_PROVIDER = V3_PROVIDER

RUNTIME_UID = 10001

VERSION_CONTRACTS = {
    V2_VERSION: dict(
        version=V2_VERSION,
        collection=V2_COLLECTION,
        dataset_filename=V2_DATASET_FILENAME,
        dataset_sha256=V2_DATASET_SHA256,
        records=V2_RECORDS,
        embedding_model=V2_EMBEDDING_MODEL,
        dimensions=V2_DIMENSIONS,
        distance_metric=V2_DISTANCE,
        provider='openrouter',
        archive_name='chroma_v2.tar.gz',
    ),
    V3_VERSION: dict(
        version=V3_VERSION,
        collection=V3_COLLECTION,
        dataset_filename=V3_DATASET_FILENAME,
        dataset_sha256=V3_DATASET_SHA256,
        records=V3_RECORDS,
        embedding_model=V3_EMBEDDING_MODEL,
        dimensions=V3_DIMENSIONS,
        distance_metric=V3_DISTANCE,
        provider=V3_PROVIDER,
        archive_name='chroma_v3.tar.gz',
    ),
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _connect_readonly(database: Path) -> sqlite3.Connection:
    uri = f'file:{Path(database).resolve().as_posix()}?mode=ro'
    return sqlite3.connect(uri, uri=True)


def inspect_chroma_directory(path: Path) -> dict:
    """Lightweight collection facts from SQLite. Does not load vectors or call a model."""
    root = Path(path)
    database = root / 'chroma.sqlite3'
    if not database.is_file():
        return {'ok': False, 'reason': 'missing_database'}
    try:
        connection = _connect_readonly(database)
    except sqlite3.Error:
        return {'ok': False, 'reason': 'unreadable_database'}
    try:
        integrity = connection.execute('PRAGMA integrity_check').fetchone()
        if not integrity or integrity[0] != 'ok':
            return {'ok': False, 'reason': 'integrity_check_failed'}
        row = connection.execute(
            'SELECT id, name, dimension, schema_str FROM collections'
        ).fetchall()
        if len(row) != 1:
            return {'ok': False, 'reason': 'collection_count', 'collections': len(row)}
        collection_id, name, dimension, schema = row[0]
        manifest_row = connection.execute(
            "SELECT str_value FROM collection_metadata WHERE collection_id=? AND key='_ingest_manifest'",
            (collection_id,),
        ).fetchone()
        manifest = json.loads(manifest_row[0]) if manifest_row and manifest_row[0] else None
        vector_segments = connection.execute(
            "SELECT id FROM segments WHERE collection=? AND scope='VECTOR'",
            (collection_id,),
        ).fetchall()
        metadata_segments = connection.execute(
            "SELECT id FROM segments WHERE collection=? AND scope='METADATA'",
            (collection_id,),
        ).fetchall()
        if len(vector_segments) != 1 or len(metadata_segments) != 1:
            return {'ok': False, 'reason': 'segment_layout', 'collection': name}
        segment_id = vector_segments[0][0]
        metadata_segment_id = metadata_segments[0][0]
        records = connection.execute(
            'SELECT COUNT(*) FROM embeddings WHERE segment_id=?',
            (metadata_segment_id,),
        ).fetchone()[0]
        index_dir = root / segment_id
        index_ready = index_dir.is_dir() and (index_dir / 'header.bin').is_file() and not index_dir.is_symlink()
        distance_ok = isinstance(schema, str) and '"space":"cosine"' in schema.replace(' ', '')
        return {
            'ok': bool(index_ready and distance_ok and manifest and records > 0),
            'collection': name,
            'dimension': dimension,
            'records': records,
            'distance_metric': 'cosine' if distance_ok else 'other',
            'manifest': manifest,
            'hnsw': index_ready,
            'segment_id': segment_id,
        }
    except (sqlite3.Error, json.JSONDecodeError, TypeError, OSError):
        return {'ok': False, 'reason': 'inspection_failed'}
    finally:
        connection.close()


def activation_matches(payload: dict | None, inspected: dict, *, version: str = ACTIVE_VERSION) -> bool:
    contract = VERSION_CONTRACTS[version]
    if not payload or not inspected.get('ok'):
        return False
    manifest = inspected.get('manifest') or {}
    return (
        payload.get('version') == contract['version']
        and payload.get('collection') == contract['collection']
        and inspected.get('collection') == contract['collection']
        and inspected.get('records') == contract['records']
        and inspected.get('dimension') == contract['dimensions']
        and inspected.get('distance_metric') == contract['distance_metric']
        and manifest.get('dataset_sha256') == contract['dataset_sha256']
        and manifest.get('dataset_records') == contract['records']
        and manifest.get('embedding_model') == contract['embedding_model']
        and payload.get('dataset_sha256') == contract['dataset_sha256']
    )


def lightweight_readiness(chroma_path: Path, dataset_path: Path, *, collection: str, records: int,
                           embedding_model: str, dimensions: int) -> dict:
    """Cheap readiness probe. Full hashing happens at init time, not on every health check."""
    dataset = Path(dataset_path)
    root = Path(chroma_path)
    activation_path = root / 'activation.json'
    try:
        activation = json.loads(activation_path.read_text(encoding='utf-8')) if activation_path.is_file() else None
    except (OSError, json.JSONDecodeError):
        activation = None
    inspected = inspect_chroma_directory(root)
    manifest = inspected.get('manifest') or {}
    version = (activation or {}).get('version') or ACTIVE_VERSION
    dataset_ok = dataset.is_file() and (
        dataset.name == (manifest.get('dataset_filename') or dataset.name)
        and dataset.stat().st_size > 0
    )
    contract_ok = bool(
        inspected.get('ok')
        and inspected.get('collection') == collection
        and inspected.get('records') == records
        and inspected.get('dimension') == dimensions
        and inspected.get('distance_metric') == ACTIVE_DISTANCE
        and manifest.get('dataset_records') == records
        and manifest.get('embedding_model') == embedding_model
        and manifest.get('dimensions') == dimensions
        and manifest.get('distance_metric') == ACTIVE_DISTANCE
        and activation_matches(activation, inspected, version=version)
    )
    ready = dataset_ok and contract_ok
    return {
        'ready': ready,
        'dataset': dataset_ok,
        'collection': collection if ready else None,
        'records': records if ready else None,
        'embedding_model': embedding_model if ready else None,
        'dimensions': dimensions if ready else None,
        'version': version if ready else None,
    }
