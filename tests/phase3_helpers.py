"""Synthetic offline fixtures; never use project storage or paid services."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
from unittest.mock import Mock
from config import Settings
from rag.dataset_loader import load_dataset
from rag.manifest import build_manifest
from rag.vector_store import VectorStore


def vector(index=0):
    result = [0.0] * 3072
    result[index] = 1.0
    return result


class DatabaseFixture:
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / 'sample.jsonl'
        self.rows = [dict(id=str(i), text=f'Original legal fixture {i}',
                          metadata=dict(law_name='test', page_start=1, page_end=2,
                                        legal_status='unverified', requires_review=True,
                                        nested={'a': [None, 1]}, optional=None)) for i in range(5)]
        self.source.write_text('\n'.join(json.dumps(r) for r in self.rows), encoding='utf-8')
        self.settings = replace(Settings(api_key=''), chroma_path=self.root / 'db',
                                ingest_log_path=self.root / 'reports',
                                ingest_report_path=self.root / 'reports/report.json',
                                ingest_batch_size=2, batch_size=2)
        self.dataset = load_dataset(self.source, 5)
        self.store = VectorStore(self.settings, build_manifest(self.settings, self.dataset))
        self.embedder = Mock()
        self.embedder.usage = []
        def embed(texts):
            self.embedder.usage.append(dict(prompt_tokens=None, total_tokens=None, success=True))
            return [vector(int(text.rsplit(' ', 1)[1])) for text in texts]
        self.embedder.embed_documents.side_effect = embed
