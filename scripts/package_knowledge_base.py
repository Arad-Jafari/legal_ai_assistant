"""Package a closed Chroma directory into a checksummed deployment snapshot."""
from __future__ import annotations

import hashlib
import json
import tarfile
from pathlib import Path

from rag.knowledge_base import (
    V2_COLLECTION,
    V2_DATASET_FILENAME,
    V2_DATASET_SHA256,
    V2_DIMENSIONS,
    V2_DISTANCE,
    V2_EMBEDDING_MODEL,
    V2_RECORDS,
    V2_VERSION,
    inspect_chroma_directory,
    sha256_file,
)

ROOT = Path(__file__).resolve().parents[1]
PART_BYTES = 45 * 1024 * 1024
# GitHub warns above 50 MiB and rejects files above 100 MiB.
SINGLE_FILE_LIMIT = 50 * 1024 * 1024


def _sha256(path: Path) -> str:
    return sha256_file(path)


def package_knowledge_base(source: Path, destination: Path) -> dict:
    source = Path(source)
    destination = Path(destination)
    inspected = inspect_chroma_directory(source)
    manifest_row = inspected.get('manifest') or {}
    if not inspected.get('ok') or inspected.get('records') != V2_RECORDS:
        raise RuntimeError('Refusing to package an incomplete knowledge base')
    if manifest_row.get('dataset_sha256') != V2_DATASET_SHA256 or inspected.get('collection') != V2_COLLECTION:
        raise RuntimeError('Refusing to package a knowledge base that is not the approved V2 dataset')
    destination.mkdir(parents=True, exist_ok=True)
    build = ROOT / 'storage' / 'knowledge_build'
    build.mkdir(parents=True, exist_ok=True)
    archive = build / 'chroma_v2.tar.gz'
    if archive.exists():
        archive.unlink()
    with tarfile.open(archive, 'w:gz') as handle:
        for path in sorted(source.rglob('*')):
            if not path.is_file() or path.is_symlink():
                continue
            if path.name in {'.ingest.lock', 'activation.json'}:
                continue
            handle.add(path, arcname=path.relative_to(source).as_posix())
    digest = _sha256(archive)
    size = archive.stat().st_size
    parts = []
    if size > SINGLE_FILE_LIMIT:
        with archive.open('rb') as handle:
            index = 0
            while True:
                chunk = handle.read(PART_BYTES)
                if not chunk:
                    break
                name = f'chroma_v2.tar.gz.part-{index:03d}'
                part_path = destination / name
                part_path.write_bytes(chunk)
                parts.append({'name': name, 'sha256': hashlib.sha256(chunk).hexdigest(), 'bytes': len(chunk)})
                index += 1
        archive_name = 'chroma_v2.tar.gz'
    else:
        target = destination / 'chroma_v2.tar.gz'
        target.write_bytes(archive.read_bytes())
        archive_name = target.name
    payload = {
        'version': V2_VERSION,
        'collection': V2_COLLECTION,
        'dataset_filename': V2_DATASET_FILENAME,
        'dataset_sha256': V2_DATASET_SHA256,
        'records': V2_RECORDS,
        'embedding_model': V2_EMBEDDING_MODEL,
        'dimensions': V2_DIMENSIONS,
        'distance_metric': V2_DISTANCE,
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
    return payload
