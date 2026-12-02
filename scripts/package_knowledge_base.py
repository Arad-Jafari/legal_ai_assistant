"""Package a closed Chroma directory into a checksummed deployment snapshot."""
from __future__ import annotations

import argparse
import hashlib
import json
import tarfile
from pathlib import Path

from rag.knowledge_base import (
    ACTIVE_VERSION,
    VERSION_CONTRACTS,
    inspect_chroma_directory,
    sha256_file,
)

ROOT = Path(__file__).resolve().parents[1]
PART_BYTES = 45 * 1024 * 1024
SINGLE_FILE_LIMIT = 50 * 1024 * 1024


def package_knowledge_base(source: Path, destination: Path, *, version: str = ACTIVE_VERSION) -> dict:
    contract = VERSION_CONTRACTS[version]
    source = Path(source)
    destination = Path(destination)
    inspected = inspect_chroma_directory(source)
    manifest_row = inspected.get('manifest') or {}
    if not inspected.get('ok') or inspected.get('records') != contract['records']:
        raise RuntimeError('Refusing to package an incomplete knowledge base')
    if (manifest_row.get('dataset_sha256') != contract['dataset_sha256']
            or inspected.get('collection') != contract['collection']):
        raise RuntimeError('Refusing to package a knowledge base that is not the approved dataset')
    if inspected.get('dimension') != contract['dimensions']:
        raise RuntimeError('Refusing to package a knowledge base with unexpected dimensions')
    if manifest_row.get('embedding_model') != contract['embedding_model']:
        raise RuntimeError('Refusing to package a knowledge base with unexpected embedding model')
    destination.mkdir(parents=True, exist_ok=True)
    build = ROOT / 'storage' / 'knowledge_build'
    build.mkdir(parents=True, exist_ok=True)
    archive_name = contract['archive_name']
    archive = build / archive_name
    if archive.exists():
        archive.unlink()
    with tarfile.open(archive, 'w:gz') as handle:
        for path in sorted(source.rglob('*')):
            if not path.is_file() or path.is_symlink():
                continue
            if path.name in {'.ingest.lock', 'activation.json'}:
                continue
            handle.add(path, arcname=path.relative_to(source).as_posix())
    digest = sha256_file(archive)
    size = archive.stat().st_size
    parts = []
    if size > SINGLE_FILE_LIMIT:
        with archive.open('rb') as handle:
            index = 0
            while True:
                chunk = handle.read(PART_BYTES)
                if not chunk:
                    break
                name = f'{archive_name}.part-{index:03d}'
                part_path = destination / name
                part_path.write_bytes(chunk)
                parts.append({'name': name, 'sha256': hashlib.sha256(chunk).hexdigest(), 'bytes': len(chunk)})
                index += 1
    else:
        target = destination / archive_name
        target.write_bytes(archive.read_bytes())
    payload = {
        'version': contract['version'],
        'provider': contract['provider'],
        'collection': contract['collection'],
        'dataset_filename': contract['dataset_filename'],
        'dataset_sha256': contract['dataset_sha256'],
        'records': contract['records'],
        'embedding_model': contract['embedding_model'],
        'dimensions': contract['dimensions'],
        'distance_metric': contract['distance_metric'],
        'chromadb_version': '1.5.9',
        'archive_name': archive_name,
        'archive_sha256': digest,
        'archive_bytes': size,
        'parts': parts,
    }
    (destination / 'manifest.json').write_text(json.dumps(payload, indent=2), encoding='utf-8')
    lines = [f'{digest}  {archive_name}']
    for part in parts:
        lines.append(f"{part['sha256']}  {part['name']}")
    (destination / 'SHA256SUMS').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    (destination / 'README.md').write_text(
        f"TaxYar knowledge base {version}: {contract['collection']} "
        f"({contract['records']} records, {contract['embedding_model']}, "
        f"{contract['dimensions']}-d, cosine).\n",
        encoding='utf-8',
    )
    return payload


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--destination', required=True)
    parser.add_argument('--version', default=ACTIVE_VERSION, choices=sorted(VERSION_CONTRACTS))
    args = parser.parse_args(argv)
    payload = package_knowledge_base(Path(args.source), Path(args.destination), version=args.version)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
