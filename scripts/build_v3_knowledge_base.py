"""Build and package Chroma V3 (GapGPT / gemini-embedding-001) for deployment.

Requires GAPGPT_API_KEY (or OPENAI_API_KEY alias pointing at GapGPT). Does not
modify V2. Does not commit or deploy.

Usage (from repo root, with project venv):

  set GAPGPT_API_KEY=...
  set CHROMA_PATH=storage/chroma/v3
  set COLLECTION_NAME=iranian_legal_gemini_embedding_001_v3
  set EMBEDDING_MODEL=gemini-embedding-001
  set EMBEDDING_DIMENSIONS=3072
  set AI_PROVIDER=gapgpt
  set GAPGPT_BASE_URL=https://api.gapgpt.ir/v1
  set INGEST_EXPECTED_RECORDS=3856
  set DATA_PATH=data/processed/legal_rag_all.jsonl
  set FULL_DATA_PATH=data/processed/legal_rag_all.jsonl
  set KNOWLEDGE_VERSION=v3

  python ingest.py --dry-run
  python ingest.py --live
  python scripts/write_activation.py v3 storage/chroma/v3
  python scripts/package_knowledge_base.py --version v3 --source storage/chroma/v3 --destination deployment/knowledge/v3
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    steps = [
        [sys.executable, str(ROOT / 'ingest.py'), '--dry-run'],
        [sys.executable, str(ROOT / 'ingest.py'), '--live'],
        [sys.executable, str(ROOT / 'scripts' / 'write_activation.py'), 'v3', str(ROOT / 'storage' / 'chroma' / 'v3')],
        [
            sys.executable,
            str(ROOT / 'scripts' / 'package_knowledge_base.py'),
            '--version', 'v3',
            '--source', str(ROOT / 'storage' / 'chroma' / 'v3'),
            '--destination', str(ROOT / 'deployment' / 'knowledge' / 'v3'),
        ],
    ]
    for command in steps:
        print('RUN:', ' '.join(command))
        completed = subprocess.run(command, cwd=ROOT)
        if completed.returncode != 0:
            print(f'FAILED at step: {command}')
            return completed.returncode
    print('V3 build and packaging completed')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
