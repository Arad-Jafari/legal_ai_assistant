"""Strict UTF-8 JSONL loading and canonical, lossless record fingerprints."""
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from ai.latency import timed


def canonical(value) -> str:
    """UTF-8 JSON, sorted keys, compact separators, Unicode literal, no NaN."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def fingerprint(value) -> str:
    return hashlib.sha256(canonical(value).encode('utf-8')).hexdigest()


def validate_json(value):
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float and math.isfinite(value):
        return
    if isinstance(value, list):
        for item in value:
            validate_json(item)
        return
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        for item in value.values():
            validate_json(item)
        return
    raise ValueError('Unsupported or nonfinite metadata value')


@dataclass(frozen=True)
class Dataset:
    path: Path
    checksum: str
    records: list[dict]
    hashes: dict[str, str]


@timed('dataset_validation_fingerprinting')
def load_dataset(path: Path, expected: int | None = None) -> Dataset:
    raw = Path(path).read_bytes()
    try:
        lines = raw.decode('utf-8').splitlines()
    except UnicodeError:
        raise ValueError('Dataset is not valid UTF-8') from None
    records, hashes = [], {}
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError('Record must be an object')
            identifier, text, metadata = row.get('id'), row.get('text'), row.get('metadata')
            if not isinstance(identifier, str) or not identifier.strip():
                raise ValueError('ID must be nonempty text')
            if not isinstance(text, str) or not text.strip() or not isinstance(metadata, dict):
                raise ValueError('Nonempty text and metadata object required')
            if identifier in hashes:
                raise ValueError('Duplicate ID')
            validate_json(metadata)
            if any(k.startswith('_ingest_') for k in metadata):
                raise ValueError('Metadata collides with reserved _ingest_ namespace')
            for key in ('page_start', 'page_end'):
                if key in metadata and metadata[key] is not None:
                    if type(metadata[key]) is not int or metadata[key] < 1:
                        raise ValueError('Page numbers must be positive integers')
            if metadata.get('page_start') is not None and metadata.get('page_end') is not None:
                if metadata['page_start'] > metadata['page_end']:
                    raise ValueError('Invalid source page range')
            hashes[identifier] = fingerprint({'id': identifier, 'text': text, 'metadata': metadata})
            records.append(row)
        except (ValueError, TypeError):
            raise ValueError(f'Invalid dataset record at line {line_number}; check syntax, fields, IDs, metadata, or pages') from None
    if not records or (expected is not None and len(records) != expected):
        raise ValueError(f'Dataset count mismatch: expected {expected}, found {len(records)}')
    return Dataset(Path(path).resolve(), hashlib.sha256(raw).hexdigest(), records, hashes)


def adapt_metadata(row: dict, dataset: Dataset, schema: int) -> dict:
    original = row['metadata']
    result = {key: value for key, value in original.items()
              if type(value) in (str, bool, float) or
              (type(value) is int and -(2**63) <= value < 2**63)}
    result.update(_ingest_original_metadata=canonical(original),
                  _ingest_record_hash=dataset.hashes[row['id']],
                  _ingest_dataset_hash=dataset.checksum, _ingest_schema_version=schema)
    return result
