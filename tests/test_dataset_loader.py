"""Strict data preflight and deterministic fingerprint tests."""
import json
import unittest
from tests.phase3_helpers import DatabaseFixture
from rag.dataset_loader import load_dataset, fingerprint, canonical, adapt_metadata


class LoaderTests(DatabaseFixture, unittest.TestCase):
    def test_valid_and_stable(self):
        other = load_dataset(self.source, 5)
        self.assertEqual(self.dataset, other)
        self.assertEqual(other.records, self.rows)
        self.assertEqual(fingerprint({'b': 1, 'a': 2}), fingerprint({'a': 2, 'b': 1}))
        changed = dict(self.rows[0], text='changed')
        self.assertNotEqual(fingerprint(changed), self.dataset.hashes['0'])

    def test_bad_json_utf8_and_count(self):
        for raw in (b'{invalid', b'\xff', b'', b'[]', b'{"id":"a"}',
                    b'{"id":"a","text":" ","metadata":{}}'):
            self.source.write_bytes(raw)
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                load_dataset(self.source)
        with self.assertRaises(ValueError):
            load_dataset(self.dataset.path, 7)

    def test_duplicate_and_metadata_validation(self):
        bad = [self.rows[0], self.rows[0]]
        self.source.write_text('\n'.join(json.dumps(r) for r in bad), encoding='utf-8')
        with self.assertRaises(ValueError):
            load_dataset(self.source)
        for metadata in ({'page_start': 3, 'page_end': 1}, {'page_start': 0},
                         {'page_end': True}, {'x': float('nan')}, {'_ingest_record_hash': 'collision'}):
            self.source.write_text(json.dumps(dict(self.rows[0], metadata=metadata)), encoding='utf-8')
            with self.subTest(metadata=metadata), self.assertRaises(ValueError):
                load_dataset(self.source)

    def test_lossless_metadata_adapter(self):
        adapted = adapt_metadata(self.rows[0], self.dataset, 1)
        self.assertIs(adapted['requires_review'], True)
        self.assertEqual(json.loads(adapted['_ingest_original_metadata']), self.rows[0]['metadata'])
        self.assertEqual(adapted['_ingest_record_hash'], self.dataset.hashes['0'])

    def test_phase3_settings(self):
        from dataclasses import replace
        for changes in (dict(distance_metric='l2'), dict(ingest_batch_size=0),
                        dict(ingest_schema_version=-1), dict(ingest_expected_records=0)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.settings, **changes)
