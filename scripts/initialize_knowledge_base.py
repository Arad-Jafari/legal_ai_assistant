"""Restore an immutable Chroma knowledge snapshot into a persistent runtime directory.

Default active version is V3 (GapGPT / gemini-embedding-001). V2 remains restorable
when KNOWLEDGE_VERSION=v2 and the V2 seed directory is provided. Existing databases
are never deleted.
"""
from __future__ import annotations

import json
import os
import shutil
import tarfile
from pathlib import Path

from rag.ingestion import writer_lock
from rag.knowledge_base import (
    ACTIVE_VERSION,
    RUNTIME_UID,
    VERSION_CONTRACTS,
    activation_matches,
    inspect_chroma_directory,
    sha256_file,
)
from rag.vector_store import StoreError

ROOT = Path(__file__).resolve().parents[1]


class KnowledgeInitError(RuntimeError):
    """Safe initialization failure. The existing database is left unchanged."""


def _contract(version: str) -> dict:
    if version not in VERSION_CONTRACTS:
        raise KnowledgeInitError(f'Unsupported knowledge version: {version}')
    return VERSION_CONTRACTS[version]


def _manifest(seed: Path, version: str) -> dict:
    contract = _contract(version)
    path = seed / 'manifest.json'
    if not path.is_file():
        raise KnowledgeInitError('Knowledge base manifest is missing')
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as error:
        raise KnowledgeInitError('Knowledge base manifest is unreadable') from error
    if payload.get('version') != contract['version'] or payload.get('dataset_sha256') != contract['dataset_sha256']:
        raise KnowledgeInitError('Knowledge base manifest does not match the approved dataset')
    if payload.get('records') != contract['records'] or payload.get('collection') != contract['collection']:
        raise KnowledgeInitError('Knowledge base manifest record count or collection is unexpected')
    if payload.get('embedding_model') != contract['embedding_model']:
        raise KnowledgeInitError('Knowledge base embedding model does not match the approved contract')
    if payload.get('dimensions') != contract['dimensions']:
        raise KnowledgeInitError('Knowledge base embedding dimensions do not match the approved contract')
    return payload


def _checksums(seed: Path) -> dict[str, str]:
    path = seed / 'SHA256SUMS'
    if not path.is_file():
        raise KnowledgeInitError('Knowledge base checksum file is missing')
    found = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        digest, name = line.split(None, 1)
        found[name.strip()] = digest.strip()
    return found


def _require_file(seed: Path, name: str, expected: str) -> Path:
    candidate = (seed / name).resolve()
    if candidate.parent != seed.resolve() or not candidate.is_file() or candidate.is_symlink():
        raise KnowledgeInitError('Knowledge base archive path is unsafe or missing')
    actual = sha256_file(candidate)
    if actual != expected:
        raise KnowledgeInitError('Knowledge base checksum mismatch')
    return candidate


def reconstruct_archive(seed: Path, manifest: dict, checksums: dict[str, str], work: Path) -> Path:
    archive_name = manifest.get('archive_name') or 'chroma.tar.gz'
    expected = checksums.get(archive_name) or manifest.get('archive_sha256')
    if not isinstance(expected, str) or len(expected) != 64:
        raise KnowledgeInitError('Archive checksum is missing')
    parts = manifest.get('parts') or []
    destination = work / archive_name
    if parts:
        with destination.open('wb') as output:
            for part in parts:
                name = part['name']
                if name not in checksums:
                    raise KnowledgeInitError('Archive part checksum is missing')
                _require_file(seed, name, checksums[name])
                output.write((seed / name).read_bytes())
    else:
        source = _require_file(seed, archive_name, expected)
        shutil.copyfile(source, destination)
    if sha256_file(destination) != expected:
        raise KnowledgeInitError('Reconstructed archive checksum mismatch')
    return destination


def _member_safe(member: tarfile.TarInfo) -> None:
    name = member.name.replace('\\', '/')
    if member.issym() or member.islnk() or member.isdev() or member.ischr() or member.isfifo():
        raise KnowledgeInitError('Archive contains a link or special file')
    path = Path(name)
    if path.is_absolute() or any(part == '..' for part in path.parts) or name.startswith('/'):
        raise KnowledgeInitError('Archive contains an unsafe path')


def extract_archive(archive: Path, staging: Path) -> None:
    staging.mkdir(parents=True, exist_ok=False)
    try:
        with tarfile.open(archive, 'r:gz') as handle:
            members = handle.getmembers()
            for member in members:
                _member_safe(member)
            handle.extractall(staging, members=members, filter='data')
    except tarfile.TarError as error:
        raise KnowledgeInitError('Knowledge base archive is unreadable') from error
    for path in staging.rglob('*'):
        if path.is_symlink():
            raise KnowledgeInitError('Extracted snapshot contains a symbolic link')


def _activation(inspected: dict, version: str) -> dict:
    contract = _contract(version)
    manifest = inspected['manifest']
    return {
        'version': contract['version'],
        'collection': contract['collection'],
        'records': contract['records'],
        'dataset_sha256': manifest['dataset_sha256'],
        'dataset_filename': manifest.get('dataset_filename'),
        'embedding_model': manifest.get('embedding_model'),
        'provider': manifest.get('provider') or contract.get('provider'),
        'dimensions': inspected['dimension'],
        'distance_metric': inspected['distance_metric'],
        'status': 'active',
    }


def _write_activation(active: Path, inspected: dict, version: str) -> None:
    payload = _activation(inspected, version)
    target = active / 'activation.json'
    temporary = active / 'activation.json.tmp'
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temporary, target)


def _own(path: Path) -> None:
    if os.name == 'nt' or not hasattr(os, 'geteuid') or os.geteuid() != 0:
        return
    for current in [path, *path.rglob('*')]:
        os.chown(current, RUNTIME_UID, RUNTIME_UID)
        if current.is_dir():
            current.chmod(0o750)
        elif current.is_file():
            current.chmod(0o640)


def _enough_space(runtime: Path, archive: Path) -> None:
    usage = shutil.disk_usage(runtime if runtime.exists() else runtime.parent)
    needed = archive.stat().st_size * 3
    if usage.free < needed:
        raise KnowledgeInitError('Not enough free disk space to restore the knowledge base')


def _validate_tree(path: Path, version: str) -> dict:
    contract = _contract(version)
    inspected = inspect_chroma_directory(path)
    manifest = inspected.get('manifest') or {}
    if not inspected.get('ok'):
        raise KnowledgeInitError('Restored knowledge base failed validation')
    if inspected.get('collection') != contract['collection'] or inspected.get('records') != contract['records']:
        raise KnowledgeInitError('Restored collection does not match the knowledge contract')
    if inspected.get('dimension') != contract['dimensions'] or inspected.get('distance_metric') != contract['distance_metric']:
        raise KnowledgeInitError('Restored embedding configuration does not match the knowledge contract')
    if manifest.get('dataset_sha256') != contract['dataset_sha256'] or manifest.get('dataset_records') != contract['records']:
        raise KnowledgeInitError('Restored dataset fingerprint does not match the approved dataset')
    if manifest.get('embedding_model') != contract['embedding_model']:
        raise KnowledgeInitError('Restored embedding model does not match the knowledge contract')
    if not inspected.get('hnsw'):
        raise KnowledgeInitError('Restored HNSW index is missing')
    return inspected


def initialize_knowledge_base(seed: Path, runtime: Path, *, version: str = ACTIVE_VERSION) -> dict:
    """Activate the requested knowledge version. Never deletes an existing database."""
    contract = _contract(version)
    seed = Path(seed).resolve()
    runtime = Path(runtime).resolve()
    runtime.mkdir(parents=True, exist_ok=True)
    active = runtime / version
    staging = runtime / f'{version}.staging'
    legacy = runtime / 'chroma.sqlite3'
    with writer_lock(runtime / '.kb-init.lock'):
        if active.exists():
            inspected = _validate_tree(active, version)
            activation = active / 'activation.json'
            if not activation.is_file():
                _write_activation(active, inspected, version)
            else:
                current = json.loads(activation.read_text(encoding='utf-8'))
                if not activation_matches(current, inspected, version=version):
                    raise KnowledgeInitError('Existing activation record does not match the approved dataset')
            return {
                'status': 'already_active',
                'version': version,
                'records': inspected['records'],
                'legacy_preserved': legacy.is_file(),
                'v2_preserved': (runtime / 'v2').exists(),
            }
        if staging.exists():
            raise KnowledgeInitError('A previous staging directory exists; it was not deleted')
        manifest = _manifest(seed, version)
        checksums = _checksums(seed)
        work = runtime / '.kb-work'
        if work.exists():
            raise KnowledgeInitError('A previous work directory exists; it was not deleted')
        work.mkdir()
        try:
            archive = reconstruct_archive(seed, manifest, checksums, work)
            _enough_space(runtime, archive)
            extract_archive(archive, staging)
            inspected = _validate_tree(staging, version)
            _write_activation(staging, inspected, version)
            _own(staging)
            os.rename(staging, active)
            return {
                'status': 'initialized',
                'version': version,
                'collection': contract['collection'],
                'records': inspected['records'],
                'legacy_preserved': legacy.is_file(),
                'v2_preserved': (runtime / 'v2').exists(),
            }
        except Exception:
            if staging.exists() and not active.exists():
                shutil.rmtree(staging, ignore_errors=True)
            raise
        finally:
            shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    version = os.environ.get('KNOWLEDGE_VERSION', ACTIVE_VERSION).strip() or ACTIVE_VERSION
    seed = Path(os.environ.get('KNOWLEDGE_SEED_DIR', ROOT / 'deployment' / 'knowledge' / version))
    chroma = Path(os.environ.get('CHROMA_PATH', ROOT / 'storage' / 'chroma' / version))
    runtime = Path(os.environ.get(
        'CHROMA_RUNTIME_ROOT',
        chroma.parent if chroma.name == version else chroma,
    ))
    try:
        result = initialize_knowledge_base(seed, runtime, version=version)
    except (KnowledgeInitError, StoreError, OSError, tarfile.TarError, json.JSONDecodeError) as error:
        print(f'KNOWLEDGE_INIT_FAILED: {error}')
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
