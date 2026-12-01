"""Collection compatibility contract independent of storage APIs."""
from datetime import datetime, timezone
from rag.dataset_loader import fingerprint


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def build_manifest(settings, dataset):
    return dict(embedding_model=settings.embedding_model, dimensions=settings.dimensions,
                distance_metric=settings.distance_metric, dataset_filename=dataset.path.name,
                dataset_sha256=dataset.checksum, dataset_records=len(dataset.records),
                schema_version=settings.ingest_schema_version,
                document_configuration='original-text;encoding_format=float;native-dimensions;v1',
                query_instruction_hash=fingerprint(settings.query_instruction))
