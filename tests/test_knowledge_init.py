"""Offline restore tests for versioned knowledge-base snapshots (V3 active, V2 rollback)."""
import hashlib
import io
import json
import sqlite3
import tarfile
import tempfile
import unittest
from pathlib import Path

from rag.knowledge_base import (
    V2_COLLECTION,
    V2_DATASET_SHA256,
    V2_EMBEDDING_MODEL,
    V2_RECORDS,
    V2_VERSION,
    V3_COLLECTION,
    V3_DATASET_SHA256,
    V3_EMBEDDING_MODEL,
    V3_RECORDS,
    V3_VERSION,
)
from scripts.initialize_knowledge_base import KnowledgeInitError, initialize_knowledge_base


def _database(
    root: Path,
    *,
    dataset_sha=V3_DATASET_SHA256,
    records=V3_RECORDS,
    collection=V3_COLLECTION,
    embedding_model=V3_EMBEDDING_MODEL,
    dimensions=3072,
    provider='gapgpt',
):
    root.mkdir(parents=True, exist_ok=True)
    database = root / 'chroma.sqlite3'
    connection = sqlite3.connect(database)
    connection.execute(
        'CREATE TABLE collections (id TEXT PRIMARY KEY, name TEXT, dimension INTEGER, '
        'database_id TEXT, config_json_str TEXT, schema_str TEXT)'
    )
    connection.execute(
        'CREATE TABLE collection_metadata (collection_id TEXT, key TEXT, str_value TEXT, '
        'int_value INTEGER, float_value REAL, bool_value INTEGER)'
    )
    connection.execute('CREATE TABLE segments (id TEXT PRIMARY KEY, type TEXT, scope TEXT, collection TEXT)')
    connection.execute(
        'CREATE TABLE embeddings (id INTEGER PRIMARY KEY, segment_id TEXT, embedding_id TEXT, '
        'seq_id BLOB, created_at TEXT)'
    )
    manifest = {
        'dataset_sha256': dataset_sha,
        'dataset_records': records,
        'dataset_filename': 'legal_rag_all.jsonl',
        'embedding_model': embedding_model,
        'dimensions': dimensions,
        'distance_metric': 'cosine',
        'provider': provider,
    }
    connection.execute(
        'INSERT INTO collections VALUES (?,?,?,?,?,?)',
        ('col', collection, dimensions, 'db', '{}', '{"vector_index":{"config":{"space":"cosine"}}}'),
    )
    connection.execute(
        'INSERT INTO collection_metadata (collection_id, key, str_value) VALUES (?,?,?)',
        ('col', '_ingest_manifest', json.dumps(manifest)),
    )
    connection.execute('INSERT INTO segments VALUES (?,?,?,?)', ('seg', 'vector', 'VECTOR', 'col'))
    connection.execute('INSERT INTO segments VALUES (?,?,?,?)', ('meta', 'metadata', 'METADATA', 'col'))
    connection.executemany(
        'INSERT INTO embeddings (segment_id, embedding_id, seq_id) VALUES (?,?,?)',
        [('meta', str(i), b'0') for i in range(records)],
    )
    connection.commit()
    connection.close()
    index = root / 'seg'
    index.mkdir()
    (index / 'header.bin').write_bytes(b'header')
    (index / 'data_level0.bin').write_bytes(b'vectors')


def _archive_bytes(root: Path) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w:gz') as handle:
        for path in root.rglob('*'):
            if path.is_file():
                handle.add(path, arcname=path.relative_to(root).as_posix())
    return buffer.getvalue()


def _seed(
    directory: Path,
    payload: bytes,
    *,
    version=V3_VERSION,
    archive_name='chroma_v3.tar.gz',
    collection=V3_COLLECTION,
    embedding_model=V3_EMBEDDING_MODEL,
    dimensions=3072,
    records=V3_RECORDS,
    dataset_sha=V3_DATASET_SHA256,
    parts=False,
    corrupt=False,
):
    directory.mkdir(parents=True, exist_ok=True)
    data = bytearray(payload)
    if corrupt:
        data[20] ^= 0xFF
    digest = hashlib.sha256(data).hexdigest()
    part_rows = []
    if parts:
        midpoint = max(1, len(data) // 2)
        chunks = [bytes(data[:midpoint]), bytes(data[midpoint:])]
        for index, chunk in enumerate(chunks):
            name = f'{archive_name}.part-{index:03d}'
            (directory / name).write_bytes(chunk)
            part_rows.append((hashlib.sha256(chunk).hexdigest(), name))
    else:
        (directory / archive_name).write_bytes(data)
    manifest = {
        'version': version,
        'collection': collection,
        'dataset_sha256': dataset_sha,
        'records': records,
        'embedding_model': embedding_model,
        'dimensions': dimensions,
        'archive_name': archive_name,
        'archive_sha256': digest,
        'parts': [{'name': name} for _, name in part_rows],
    }
    (directory / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    lines = [f'{digest}  {archive_name}', *[f'{digest_}  {name}' for digest_, name in part_rows]]
    (directory / 'SHA256SUMS').write_text('\n'.join(lines) + '\n', encoding='utf-8')


class KnowledgeInitTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        source = self.root / 'source'
        _database(source)
        self.payload = _archive_bytes(source)

    def test_restore_repeat_and_preserve_legacy(self):
        seed = self.root / 'seed'
        runtime = self.root / 'volume'
        runtime.mkdir()
        legacy = runtime / 'chroma.sqlite3'
        legacy.write_bytes(b'v1-database')
        v2_marker = runtime / 'v2'
        v2_marker.mkdir()
        (v2_marker / 'kept.txt').write_text('v2-preserved', encoding='utf-8')
        _seed(seed, self.payload, parts=True)
        first = initialize_knowledge_base(seed, runtime, version=V3_VERSION)
        second = initialize_knowledge_base(seed, runtime, version=V3_VERSION)
        self.assertEqual(first['status'], 'initialized')
        self.assertEqual(first['records'], V3_RECORDS)
        self.assertTrue(first['legacy_preserved'])
        self.assertTrue(first['v2_preserved'])
        self.assertEqual(second['status'], 'already_active')
        self.assertEqual(legacy.read_bytes(), b'v1-database')
        self.assertTrue((runtime / 'v3' / 'activation.json').is_file())
        self.assertEqual((v2_marker / 'kept.txt').read_text(encoding='utf-8'), 'v2-preserved')

    def test_v2_rollback_seed_still_restores(self):
        source = self.root / 'v2source'
        _database(
            source,
            collection=V2_COLLECTION,
            embedding_model=V2_EMBEDDING_MODEL,
            dimensions=4096,
            provider='openrouter',
        )
        payload = _archive_bytes(source)
        seed = self.root / 'v2seed'
        _seed(
            seed,
            payload,
            version=V2_VERSION,
            archive_name='chroma_v2.tar.gz',
            collection=V2_COLLECTION,
            embedding_model=V2_EMBEDDING_MODEL,
            dimensions=4096,
            records=V2_RECORDS,
            dataset_sha=V2_DATASET_SHA256,
        )
        runtime = self.root / 'v2runtime'
        runtime.mkdir()
        result = initialize_knowledge_base(seed, runtime, version=V2_VERSION)
        self.assertEqual(result['status'], 'initialized')
        self.assertEqual(result['version'], V2_VERSION)
        self.assertTrue((runtime / 'v2' / 'activation.json').is_file())

    def test_corrupt_missing_and_bad_fingerprint(self):
        runtime = self.root / 'volume'
        runtime.mkdir()
        with self.assertRaises(KnowledgeInitError):
            _seed(self.root / 'corrupt', self.payload, corrupt=True)
            initialize_knowledge_base(self.root / 'corrupt', runtime, version=V3_VERSION)
        self.assertFalse((runtime / 'v3').exists())
        with self.assertRaises(KnowledgeInitError):
            _seed(self.root / 'missing', self.payload, parts=True)
            (self.root / 'missing' / 'chroma_v3.tar.gz.part-001').unlink()
            initialize_knowledge_base(self.root / 'missing', runtime, version=V3_VERSION)
        bad = self.root / 'badsource'
        _database(bad, dataset_sha='0' * 64)
        _seed(self.root / 'bad', _archive_bytes(bad))
        with self.assertRaises(KnowledgeInitError):
            initialize_knowledge_base(self.root / 'bad', runtime, version=V3_VERSION)
        self.assertFalse((runtime / 'v3').exists())

    def test_unsafe_path_rejected(self):
        seed = self.root / 'unsafe'
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w:gz') as handle:
            info = tarfile.TarInfo('../escape.txt')
            content = b'nope'
            info.size = len(content)
            handle.addfile(info, io.BytesIO(content))
        _seed(seed, buffer.getvalue())
        with self.assertRaises(KnowledgeInitError):
            initialize_knowledge_base(seed, self.root / 'unsafe-volume', version=V3_VERSION)
