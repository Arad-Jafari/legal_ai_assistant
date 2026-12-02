"""Startup wiring tests: config import is inert and preserves Gunicorn limits."""
import json
from pathlib import Path
import runpy
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


class GunicornWarmupTests(unittest.TestCase):
    def test_configuration_import_does_not_initialize(self):
        with patch('socket.socket.connect', side_effect=AssertionError('No network')):
            namespace = runpy.run_path(str(ROOT / 'backend/gunicorn_conf.py'))
        self.assertEqual(set(namespace) - {k for k in namespace if k.startswith('__')}, {'post_worker_init'})

    def test_hook_success_and_sanitized_failure(self):
        hook = runpy.run_path(str(ROOT / 'backend/gunicorn_conf.py'))['post_worker_init']
        service = ModuleType('apps.assistant.rag_service')
        service.warm_assistant = Mock()
        worker = SimpleNamespace(log=Mock())
        with patch.dict(sys.modules, {'apps.assistant.rag_service': service}):
            hook(worker)
            service.warm_assistant.assert_called_once_with()
            service.warm_assistant.side_effect = RuntimeError('private database details')
            hook(worker)  # Failure must not prevent worker startup.
        worker.log.warning.assert_called_once_with(
            'TaxYar warmup failed (%s); lazy initialization retained', 'RuntimeError')

    def test_docker_copies_correct_config_and_preserves_flags(self):
        text = (ROOT / 'backend/Dockerfile').read_text(encoding='utf-8')
        command = json.loads(next(line[4:] for line in text.splitlines() if line.startswith('CMD ')))
        self.assertEqual(command[:2], ['sh', '-c'])
        self.assertIn('COPY backend /app/backend', text)
        self.assertIn('WORKDIR /app/backend', text)
        self.assertIn('--config /app/backend/gunicorn_conf.py', command[2])
        for flag in ('--workers 1', '--threads 2', '--timeout 180', '--graceful-timeout 30',
                     '--access-logfile -', '--error-logfile -'):
            self.assertIn(flag, command[2])
        self.assertNotIn('--preload', command[2])

    def test_initialization_spans_with_real_temporary_store(self):
        from tests.phase3_helpers import DatabaseFixture
        from rag.dataset_loader import load_dataset
        from rag.manifest import build_manifest
        from rag.vector_store import VectorStore
        from ai.latency import traced
        case = type('Fixture', (DatabaseFixture, unittest.TestCase), {})()
        case.setUp()
        try:
            @traced('test_initialization')
            def initialize():
                dataset = load_dataset(case.source, 5)
                manifest = build_manifest(case.settings, dataset)
                VectorStore(case.settings, manifest).initialize()
            with self.assertLogs('ai.latency', 'INFO') as logs:
                initialize()
            rows = [json.loads(r.getMessage().removeprefix('latency ')) for r in logs.records]
            stages = {r['stage'] for r in rows if r['event'] == 'stage'}
            self.assertTrue({'dataset_validation_fingerprinting', 'manifest_construction',
                             'chromadb_initialization', 'collection_compatibility_validation'} <= stages)
        finally:
            case.doCleanups()
