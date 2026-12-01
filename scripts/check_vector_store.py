"""Inspect an existing database; no embedding requests or collection creation."""
import argparse
import json
from config import load_settings
from rag.dataset_loader import load_dataset
from rag.manifest import build_manifest
from rag.vector_store import VectorStore, StoreError
from rag.ingestion import verify_records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-complete', action='store_true')
    args = parser.parse_args(argv)
    try:
        settings = load_settings()
        dataset = load_dataset(settings.data_path, settings.ingest_expected_records)
        store = VectorStore(settings, build_manifest(settings, dataset)).initialize(create=False)
        state = verify_records(store, dataset, settings)
        print(json.dumps(dict(**store.collection_info(), integrity=state), ensure_ascii=True, indent=2))
        print('Existing client may write maintenance data; this is not a guaranteed read-only operation.')
        return 1 if args.require_complete and state['status'] != 'COMPLETED' else 0
    except Exception as error:
        print(f'FAILED/PENDING: {type(error).__name__}; database missing, incompatible, or invalid')
        if isinstance(error, StoreError):
            print(str(error))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
