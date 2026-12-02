"""Write activation.json for an already-verified local Chroma directory."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from rag.knowledge_base import V2_COLLECTION, V2_RECORDS, V2_VERSION, activation_matches, inspect_chroma_directory


def write_activation(path: Path) -> dict:
    inspected = inspect_chroma_directory(path)
    if not inspected.get('ok') or inspected.get('records') != V2_RECORDS:
        raise SystemExit('Refusing to activate an incomplete database')
    payload = {
        'version': V2_VERSION,
        'collection': V2_COLLECTION,
        'records': V2_RECORDS,
        'dataset_sha256': inspected['manifest']['dataset_sha256'],
        'dataset_filename': inspected['manifest'].get('dataset_filename'),
        'embedding_model': inspected['manifest'].get('embedding_model'),
        'dimensions': inspected['dimension'],
        'distance_metric': inspected['distance_metric'],
        'status': 'active',
    }
    if not activation_matches(payload, inspected):
        raise SystemExit('Activation payload does not match the database')
    target = path / 'activation.json'
    temporary = path / 'activation.json.tmp'
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(target)
    return payload


def main(argv=None) -> int:
    path = Path((argv or sys.argv)[1] if argv or len(sys.argv) > 1 else 'storage/chroma_v2')
    print(json.dumps(write_activation(path), ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
