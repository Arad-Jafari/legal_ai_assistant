"""Check the local Phase 1 environment without network calls or ingestion."""

import importlib
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FAILURES = 0


def report(status: str, message: str) -> None:
    """Print a status without exposing configuration values or legal text."""
    global FAILURES
    FAILURES += status == "FAIL"
    print(f"[{status}] {message}")


def validate_dataset(path: Path, expected: int | None = None) -> None:
    """Validate UTF-8 JSONL structure and uniqueness without editing records."""
    if not path.is_file():
        report("PENDING", f"Dataset missing: {path.name}")
        return
    count = invalid = duplicates = 0
    seen: set[str] = set()
    try:
        with path.open(encoding="utf-8") as source:
            for line in source:
                if not line.strip():
                    continue
                count += 1
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    invalid += 1
                    continue
                if not isinstance(record, dict):
                    invalid += 1
                    continue
                identifier = record.get("id")
                text = record.get("text")
                valid_id = isinstance(identifier, str) and bool(identifier.strip())
                if (not valid_id or not isinstance(text, str) or not text.strip()
                        or not isinstance(record.get("metadata"), dict)):
                    invalid += 1
                if valid_id:
                    duplicates += identifier in seen
                    seen.add(identifier)
    except (UnicodeError, OSError):
        report("FAIL", f"{path.name}: cannot read as UTF-8")
        return
    report("FAIL" if invalid or duplicates or not count else "PASS",
           f"{path.name}: records={count}, invalid={invalid}, duplicate IDs={duplicates}; UTF-8 readable")
    if expected is not None:
        report("PASS" if count == expected else "WARNING",
               f"{path.name}: expected {expected} records, found {count}")


def main() -> int:
    """Run local checks and return nonzero only for failed checks."""
    report("PASS" if sys.version_info[:2] in {(3, 11), (3, 12)} else "FAIL",
           f"Python {sys.version.split()[0]} (requires 3.11 or 3.12)")
    report("PASS" if Path(sys.prefix).resolve() == (ROOT / ".venv").resolve()
           and sys.prefix != sys.base_prefix else "FAIL", "Project .venv interpreter")
    for module in ("openai", "chromadb", "dotenv"):
        try:
            importlib.import_module(module)
            report("PASS", f"Import {module}")
        except Exception:
            report("FAIL", f"Import {module} failed; inspect installation")
    for directory in ("data/raw", "data/processed", "storage/chroma", "rag",
                      "ai", "prompts", "tests", "scripts"):
        report("PASS" if (ROOT / directory).is_dir() else "FAIL", directory)
    for filename in (".env", ".env.example"):
        report("PASS" if (ROOT / filename).is_file() else "PENDING", filename)
    values: dict = {}
    try:
        from dotenv import dotenv_values
        values = dotenv_values(ROOT / ".env", interpolate=False)
        configured = bool(os.environ.get("OPENAI_API_KEY") or values.get("OPENAI_API_KEY"))
        report("PASS" if configured else "PENDING", "API key configured (value hidden; not authenticated)")
    except (ImportError, OSError):
        report("FAIL", "Could not inspect local environment configuration")
    dataset = Path(os.environ.get("DATA_PATH") or values.get("DATA_PATH")
                   or "data/processed/legal_rag_demo_candidates.jsonl")
    if not dataset.is_absolute():
        dataset = ROOT / dataset
    validate_dataset(dataset, 2661 if dataset.name == "legal_rag_demo_candidates.jsonl" else None)
    complete = ROOT / "data/processed/legal_rag_all.jsonl"
    if complete != dataset:
        validate_dataset(complete, 3856)
    try:
        with tempfile.TemporaryFile(dir=ROOT / "storage/chroma") as probe:
            probe.write(b"setup-check")
            probe.flush()
        report("PASS", "Local storage is writable")
    except OSError:
        report("FAIL", "Local storage is not writable")
    print(f"[{'FAIL' if FAILURES else 'PASS'}] Local checks finished: {FAILURES} failures; "
          "no API calls, embeddings, or collections created")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
