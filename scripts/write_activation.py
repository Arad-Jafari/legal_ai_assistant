"""Write activation.json for an already-verified local Chroma directory."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from rag.knowledge_base import (
    ACTIVE_VERSION,
    VERSION_CONTRACTS,
    activation_matches,
    inspect_chroma_directory,
)


def write_activation(path: Path, *, version: str = ACTIVE_VERSION) -> dict:
    contract = VERSION_CONTRACTS[version]
    inspected = inspect_chroma_directory(path)
    if not inspected.get('ok') or inspected.get('records') != contract['records']:
        raise SystemExit('Refusing to activate an incomplete database')
    if inspected.get('collection') != contract['collection']:
        raise SystemExit(f'Refusing to activate unexpected collection for {version}')
    if inspected.get('dimension') != contract['dimensions']:
        raise SystemExit(f'Refusing to activate unexpected dimensions for {version}')
    payload = {
        'version': contract['version'],
        'collection': contract['collection'],
        'records': contract['records'],
        'dataset_sha256': inspected['manifest']['dataset_sha256'],
        'dataset_filename': inspected['manifest'].get('dataset_filename'),
        'embedding_model': inspected['manifest'].get('embedding_model'),
        'dimensions': inspected['dimension'],
        'distance_metric': inspected['distance_metric'],
        'provider': inspected['manifest'].get('provider') or contract.get('provider'),
        'status': 'active',
    }
    if not activation_matches(payload, inspected, version=version):
        raise SystemExit('Activation payload does not match the database')
    target = path / 'activation.json'
    temporary = path / 'activation.json.tmp'
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(target)
    return payload


def main(argv=None) -> int:
    args = list(argv or sys.argv[1:])
    version = ACTIVE_VERSION
    if args and args[0] in VERSION_CONTRACTS:
        version = args.pop(0)
    path = Path(args[0] if args else f'storage/chroma/{version}')
    print(json.dumps(write_activation(path, version=version), ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
