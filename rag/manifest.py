"""Collection compatibility contract independent of storage APIs."""
from datetime import datetime, timezone
from rag.dataset_loader import fingerprint
from ai.latency import timed


def utc_now():
    return datetime.now(timezone.utc).isoformat()


@timed('manifest_construction')
def build_manifest(settings, dataset):
    return dict(
        provider=settings.provider,
        embedding_model=settings.embedding_model,
        dimensions=settings.dimensions,
        distance_metric=settings.distance_metric,
        dataset_filename=dataset.path.name,
        dataset_sha256=dataset.checksum,
        dataset_records=len(dataset.records),
        schema_version=settings.ingest_schema_version,
        knowledge_version=getattr(settings, 'knowledge_version', 'v3'),
        document_configuration='original-text;encoding_format=float;native-dimensions;gapgpt-v3',
        query_instruction_hash=fingerprint(settings.query_instruction),
        embedding_query_instruction_enabled=bool(
            getattr(settings, 'embedding_query_instruction_enabled', False)),
    )
