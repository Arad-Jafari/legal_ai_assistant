"""Lazy persistent Chroma storage; explicit vectors only, no destructive API."""
from ai.latency import timed
import json
import warnings
from rag.dataset_loader import canonical
from rag.manifest import utc_now
from rag.similarity import validate_vector


class StoreError(RuntimeError):
    """Storage failure or collection integrity conflict."""


class VectorStore:
    def __init__(self, settings, manifest):
        self.settings, self.manifest = settings, manifest
        self.client = self.collection = None

    @timed('chromadb_initialization')
    def initialize(self, *, create=True):
        import chromadb
        from chromadb.config import Settings as ChromaSettings
        from chromadb.errors import NotFoundError
        if not create and not (self.settings.chroma_path / 'chroma.sqlite3').is_file():
            raise StoreError('Persistent database does not exist')
        try:
            self.client = chromadb.PersistentClient(path=str(self.settings.chroma_path),
                                                    settings=ChromaSettings(anonymized_telemetry=False))
            try:
                self.collection = self.client.get_collection(self.settings.collection_name, embedding_function=None)
            except NotFoundError:
                if not create:
                    raise StoreError('Expected collection does not exist') from None
                manifest = dict(self.manifest, created_at=utc_now(), last_successful_update='')
                self.collection = self.client.create_collection(
                    self.settings.collection_name, embedding_function=None,
                    configuration={'hnsw': {'space': self.settings.distance_metric}},
                    metadata={'_ingest_manifest': canonical(manifest)})
            self.check_compatibility()
            return self
        except StoreError:
            raise
        except Exception:
            raise StoreError('Could not open compatible persistent collection') from None

    @timed('collection_compatibility_validation')
    def check_compatibility(self):
        try:
            actual = json.loads(self.collection.metadata['_ingest_manifest'])
            for key, value in self.manifest.items():
                if key != 'query_instruction_hash' and actual.get(key) != value:
                    raise StoreError(f'Collection compatibility mismatch: {key}')
            if actual.get('query_instruction_hash') != self.manifest['query_instruction_hash']:
                warnings.warn('Query instruction changed; retrieval reevaluation required', stacklevel=2)
            if self.collection.configuration['hnsw']['space'] != self.settings.distance_metric:
                raise StoreError('Actual collection distance metric mismatch')
        except (KeyError, TypeError, ValueError):
            raise StoreError('Collection manifest/configuration missing or malformed') from None

    def count(self):
        return self.collection.count()

    def get_records(self, ids):
        if not ids:
            return {}
        result = self.collection.get(ids=ids, include=['documents', 'metadatas', 'embeddings'])
        return {identifier: dict(document=result['documents'][i], metadata=result['metadatas'][i],
                                 embedding=list(result['embeddings'][i]))
                for i, identifier in enumerate(result['ids'])}

    def get_existing_ids(self, ids):
        return set(self.get_records(ids))

    def all_ids(self):
        identifiers = []
        for offset in range(0, self.count(), 128):
            identifiers.extend(self.collection.get(limit=128, offset=offset, include=[])['ids'])
        return identifiers

    def upsert_records(self, ids, documents, embeddings, metadatas):
        self.check_compatibility()
        if not ids or len(set(ids)) != len(ids) or not (len(ids) == len(documents) == len(embeddings) == len(metadatas)):
            raise StoreError('Invalid batch lengths or duplicate IDs')
        vectors = [validate_vector(list(vector), self.settings.dimensions) for vector in embeddings]
        if any(not isinstance(text, str) or not text.strip() for text in documents):
            raise StoreError('Invalid document text')
        existing = self.get_records(ids)
        for identifier, document, metadata in zip(ids, documents, metadatas):
            if identifier in existing and (existing[identifier]['document'] != document or
                                          existing[identifier]['metadata'] != metadata):
                raise StoreError('Refusing to overwrite an existing conflicting record')
        try:
            self.collection.upsert(ids=ids, documents=documents, embeddings=vectors, metadatas=metadatas)
        except Exception:
            raise StoreError('Database batch write failed; verify persisted records before retrying') from None

    def mark_successful_update(self):
        manifest = json.loads(self.collection.metadata['_ingest_manifest'])
        manifest['last_successful_update'] = utc_now()
        self.collection.modify(metadata={'_ingest_manifest': canonical(manifest)})

    def collection_info(self):
        return dict(path=str(self.settings.chroma_path), collection=self.settings.collection_name,
                    count=self.count(), manifest=json.loads(self.collection.metadata['_ingest_manifest']),
                    configuration=self.collection.configuration)

    def iter_metadata_batches(self, batch_size: int = 128):
        """Read ids/documents/metadatas for indexing; does not return embeddings."""
        if type(batch_size) is not int or batch_size < 1:
            raise ValueError('Batch size must be a positive integer')
        total = self.count()
        for offset in range(0, total, batch_size):
            result = self.collection.get(limit=batch_size, offset=offset,
                                         include=['documents', 'metadatas'])
            for index, identifier in enumerate(result['ids']):
                yield dict(id=identifier, document=result['documents'][index],
                           metadata=result['metadatas'][index])

    @timed('chromadb_query')
    def query_by_vector(self, embedding, top_k: int, where: dict | None = None):
        """Nearest-neighbor search with an explicit query vector; no writes."""
        if self.collection is None:
            raise StoreError('Collection is not initialized')
        self.check_compatibility()
        if type(top_k) is not int or top_k < 1:
            raise ValueError('top_k must be a positive integer')
        vector = validate_vector(list(embedding), self.settings.dimensions)
        available = self.count()
        if available == 0:
            return []
        request_k = min(top_k, available)
        try:
            kwargs = dict(query_embeddings=[vector], n_results=request_k,
                          include=['documents', 'metadatas', 'distances'])
            if where is not None:
                kwargs['where'] = where
            raw = self.collection.query(**kwargs)
        except Exception:
            raise StoreError('Vector query failed') from None
        ids = (raw.get('ids') or [[]])[0] or []
        documents = (raw.get('documents') or [[]])[0] or []
        metadatas = (raw.get('metadatas') or [[]])[0] or []
        distances = (raw.get('distances') or [[]])[0] or []
        if not (len(ids) == len(documents) == len(metadatas) == len(distances)):
            raise StoreError('Inconsistent vector query payload')
        return [dict(id=identifier, document=document, metadata=metadata, distance=float(distance))
                for identifier, document, metadata, distance in zip(ids, documents, metadatas, distances)]
