"""Offline restore tests for the versioned knowledge-base snapshot."""
import hashlib
import io
import json
import sqlite3
import tarfile
import tempfile
import unittest
from pathlib import Path

from rag.knowledge_base import V2_COLLECTION, V2_DATASET_SHA256, V2_RECORDS
from scripts.initialize_knowledge_base import KnowledgeInitError, initialize_knowledge_base


def _database(root: Path, *, dataset_sha=V2_DATASET_SHA256, records=V2_RECORDS, collection=V2_COLLECTION):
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
        'embedding_model': 'qwen/qwen3-embedding-8b',
        'dimensions': 4096,
        'distance_metric': 'cosine',
    }
    connection.execute(
        'INSERT INTO collections VALUES (?,?,?,?,?,?)',
        ('col', collection, 4096, 'db', '{}', '{"vector_index":{"config":{"space":"cosine"}}}'),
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


def _seed(directory: Path, payload: bytes, *, parts=False, dataset_sha=V2_DATASET_SHA256, corrupt=False):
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
            name = f'chroma_v2.tar.gz.part-{index:03d}'
            (directory / name).write_bytes(chunk)
            part_rows.append((hashlib.sha256(chunk).hexdigest(), name))
    else:
        (directory / 'chroma_v2.tar.gz').write_bytes(data)
    manifest = {
        'version': 'v2',
        'collection': V2_COLLECTION,
        'dataset_sha256': dataset_sha,
        'records': V2_RECORDS,
        'archive_name': 'chroma_v2.tar.gz',
        'archive_sha256': digest,
        'parts': [{'name': name} for _, name in part_rows],
    }
    (directory / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    lines = [f'{digest}  chroma_v2.tar.gz', *[f'{digest_}  {name}' for digest_, name in part_rows]]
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
        _seed(seed, self.payload, parts=True)
        first = initialize_knowledge_base(seed, runtime)
        second = initialize_knowledge_base(seed, runtime)
        self.assertEqual(first['status'], 'initialized')
        self.assertEqual(first['records'], V2_RECORDS)
        self.assertTrue(first['legacy_preserved'])
        self.assertEqual(second['status'], 'already_active')
        self.assertEqual(legacy.read_bytes(), b'v1-database')
        self.assertTrue((runtime / 'v2' / 'activation.json').is_file())

    def test_corrupt_missing_and_bad_fingerprint(self):
        runtime = self.root / 'volume'
        runtime.mkdir()
        with self.assertRaises(KnowledgeInitError):
            _seed(self.root / 'corrupt', self.payload, corrupt=True)
            initialize_knowledge_base(self.root / 'corrupt', runtime)
        self.assertFalse((runtime / 'v2').exists())
        with self.assertRaises(KnowledgeInitError):
            _seed(self.root / 'missing', self.payload, parts=True)
            (self.root / 'missing' / 'chroma_v2.tar.gz.part-001').unlink()
            initialize_knowledge_base(self.root / 'missing', runtime)
        bad = self.root / 'badsource'
        _database(bad, dataset_sha='0' * 64)
        _seed(self.root / 'bad', _archive_bytes(bad))
        with self.assertRaises(KnowledgeInitError):
            initialize_knowledge_base(self.root / 'bad', runtime)
        self.assertFalse((runtime / 'v2').exists())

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
            initialize_knowledge_base(seed, self.root / 'unsafe-volume')
