"""On-demand single and bounded-batch embedding; never reads datasets."""
from config import Settings
from ai.api_client import APIClient, ProviderError
from ai.latency import metrics
from rag.similarity import validate_vector
import logging
from time import perf_counter

logger = logging.getLogger(__name__)


def format_query(query: str, *, use_instruction: bool = False) -> str:
    """Format a retrieval query. Gemini Embedding 001 uses raw text by default."""
    text = _text(query)
    if not use_instruction:
        return text
    from config import QUERY_INSTRUCTION
    return f'Instruct: {QUERY_INSTRUCTION}\nQuery: {text}'


def _text(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Input must be nonempty text')
    return value


def models_match(requested: str, returned: str | None) -> bool:
    """Accept identical identifiers ignoring capitalization only."""
    if returned is None:
        return True
    if not isinstance(returned, str):
        return False
    return requested.casefold() == returned.casefold()


def _capture_usage(entry: dict, response) -> None:
    usage = getattr(response, 'usage', None)
    if usage is None:
        entry['prompt_tokens'] = None
        entry['total_tokens'] = None
        return
    entry['prompt_tokens'] = getattr(usage, 'prompt_tokens', None)
    entry['total_tokens'] = getattr(usage, 'total_tokens', None)


def _parse_embedding_response(response, batch: list[str], settings: Settings, entry: dict) -> list[list[float]]:
    """Validate a provider embedding payload; never logs texts or vectors."""
    entry['returned_model'] = getattr(response, 'model', None)
    _capture_usage(entry, response)
    if not models_match(settings.embedding_model, entry['returned_model']):
        raise ValueError(
            f"Model identifier mismatch: requested {settings.embedding_model!r}, "
            f"returned {entry['returned_model']!r}"
        )
    try:
        rows = response.data
    except AttributeError as error:
        raise ValueError('Missing response vectors') from error
    if rows is None:
        raise ValueError('Missing response vectors')
    try:
        count = len(rows)
    except TypeError as error:
        raise ValueError('Missing response vectors') from error
    if count != len(batch):
        raise ValueError(f'Incorrect response count: expected {len(batch)}, received {count}')
    try:
        indexes = [row.index for row in rows]
    except AttributeError as error:
        raise ValueError('Invalid response indexes') from error
    if any(type(index) is not int for index in indexes) or set(indexes) != set(range(len(batch))):
        raise ValueError('Invalid response indexes')
    vectors = []
    for row in sorted(rows, key=lambda item: item.index):
        try:
            vectors.append(validate_vector(row.embedding, settings.dimensions))
        except AttributeError as error:
            raise ValueError('Missing response vectors') from error
        except ValueError as error:
            message = str(error)
            if 'invalid dimension' in message:
                raise ValueError('Embedding dimension mismatch') from error
            if 'finite numeric' in message or 'nonzero norm' in message:
                raise ValueError('Invalid numeric values') from error
            raise
    entry.update(returned_vectors=len(rows), dimensions=settings.dimensions, success=True)
    return vectors


class Embedder:
    def __init__(self, settings: Settings, api: APIClient | None = None):
        self.settings = settings
        self.api = api if api is not None else APIClient(settings)
        self.usage: list[dict] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not isinstance(texts, list):
            raise ValueError('Documents must be a list of strings')
        inputs = [_text(text) for text in texts]  # Validate all inputs before any request.
        vectors = []
        for start in range(0, len(inputs), self.settings.batch_size):
            batch = inputs[start:start + self.settings.batch_size]
            started = perf_counter()
            attempts_before = getattr(self.api, 'http_attempts', None)
            entry = dict(requested_model=self.settings.embedding_model, returned_model=None,
                         input_texts=len(batch), returned_vectors=0, dimensions=None,
                         prompt_tokens=None, total_tokens=None, success=False,
                         request_count=len(self.usage) + 1, http_attempts=None)
            try:
                response = self.api.embeddings(batch)
                vectors.extend(_parse_embedding_response(response, batch, self.settings, entry))
            except ProviderError as error:
                raise ProviderError(
                    f'{error}; operation failed after {start} successful inputs; no complete result returned'
                ) from error
            except ValueError as error:
                raise ProviderError(str(error)) from error
            except (AttributeError, TypeError) as error:
                raise ProviderError('Invalid embedding response structure') from error
            finally:
                attempts_after = getattr(self.api, 'http_attempts', None)
                if type(attempts_before) is int and type(attempts_after) is int:
                    entry['http_attempts'] = attempts_after - attempts_before
                entry['duration_seconds'] = perf_counter() - started
                self.usage.append(entry)
                metrics(embedding_http_attempts=entry['http_attempts'],
                        embedding_prompt_tokens=entry['prompt_tokens'], embedding_total_tokens=entry['total_tokens'])
                logger.info(
                    'Embedding request: requested_model=%s returned_model=%s input_texts=%s '
                    'returned_vectors=%s dimensions=%s success=%s prompt_tokens=%s total_tokens=%s',
                    entry.get('requested_model'), entry.get('returned_model'), entry.get('input_texts'),
                    entry.get('returned_vectors'), entry.get('dimensions'), entry.get('success'),
                    entry.get('prompt_tokens'), entry.get('total_tokens'),
                )
        return vectors

    def embed_text(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

    def embed_document(self, text: str) -> list[float]:
        return self.embed_text(text)

    def embed_query(self, query: str) -> list[float]:
        query = _text(query)
        return self.embed_text(format_query(
            query, use_instruction=self.settings.embedding_query_instruction_enabled))

    def close(self) -> None:
        self.api.close()
