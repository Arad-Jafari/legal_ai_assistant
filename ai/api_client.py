"""GapGPT OpenAI-compatible transport. Constructing a client makes no network requests."""
from __future__ import annotations

from ai.latency import timed, metrics

import logging
import uuid
from time import perf_counter
from openai import OpenAI, OpenAIError, APIStatusError, APITimeoutError, APIConnectionError
from config import Settings, ALLOWED_BASE_URLS

logger = logging.getLogger(__name__)


class ProviderError(RuntimeError):
    """Sanitized provider failure; raw responses may contain confidential data."""


def sanitized_error(error: OpenAIError) -> ProviderError:
    if isinstance(error, APITimeoutError):
        return ProviderError('Provider request timed out')
    if isinstance(error, APIConnectionError):
        return ProviderError('Provider connection failed')
    code = getattr(error, 'status_code', None)
    message = {401: 'Authentication failed', 402: 'Insufficient provider credits',
               403: 'Provider access denied', 429: 'Provider rate limit reached'}.get(code, 'Provider request failed')
    return ProviderError(message)


class APIClient:
    def __init__(self, settings: Settings, client=None, *, timeout: float | None = None,
                 max_retries: int | None = None):
        self.settings = settings
        self._client = client
        self._http = None
        self.http_attempts = 0
        self._timeout = settings.timeout if timeout is None else timeout
        self._max_retries = settings.max_retries if max_retries is None else max_retries
        if settings.base_url.rstrip('/') not in {url.rstrip('/') for url in ALLOWED_BASE_URLS}:
            raise ValueError('Unsupported AI base URL for GapGPT production path')
        if settings.provider != 'gapgpt':
            raise ValueError('Only the GapGPT provider is supported')

    def _count_request(self, _request) -> None:
        self.http_attempts += 1
        _request.extensions['taxyar_request_started'] = perf_counter()
        metrics(http_attempt_started=True)

    def _response_headers(self, response) -> None:
        started = response.request.extensions.get('taxyar_request_started')
        if started is not None:
            metrics(http_status=response.status_code, http_headers_seconds=perf_counter() - started)

    @property
    def client(self):
        if self._client is None:
            if not self.settings.api_key.strip():
                raise ValueError('GAPGPT_API_KEY is required for live access')
            import httpx
            self._http = httpx.Client(event_hooks={'request': [self._count_request],
                                                 'response': [self._response_headers]}, timeout=self._timeout,
                                      follow_redirects=True)
            self._client = OpenAI(api_key=self.settings.api_key, base_url=self.settings.base_url,
                                  timeout=self._timeout, max_retries=self._max_retries, http_client=self._http)
        return self._client

    @timed('embedding_provider_request')
    def embeddings(self, texts: list[str]):
        correlation = str(uuid.uuid4())
        logger.info('gapgpt_embeddings_request correlation_id=%s input_texts=%s model=%s',
                    correlation, len(texts), self.settings.embedding_model)
        try:
            # Default Gemini Embedding 001 dimensionality is 3072. Do not pass a
            # dimensions parameter unless GapGPT documents OpenAI-style truncation.
            return self.client.embeddings.create(
                model=self.settings.embedding_model, input=texts, encoding_format='float',
            )
        except OpenAIError as error:
            logger.warning('gapgpt_embeddings_failed correlation_id=%s error=%s',
                           correlation, type(error).__name__)
            raise sanitized_error(error) from None

    @timed('chat_provider_request')
    def chat_completions(self, messages: list[dict], *, temperature: float, top_p: float, max_tokens: int):
        correlation = str(uuid.uuid4())
        logger.info('gapgpt_chat_request correlation_id=%s messages=%s model=%s',
                    correlation, len(messages), self.settings.llm_model)
        try:
            return self.client.chat.completions.create(
                model=self.settings.llm_model,
                messages=messages,
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
                response_format={'type': 'json_object'},
            )
        except OpenAIError as error:
            # Some GapGPT models may reject response_format; retry once without it.
            if getattr(error, 'status_code', None) in {400, 422}:
                try:
                    return self.client.chat.completions.create(
                        model=self.settings.llm_model,
                        messages=messages,
                        temperature=temperature,
                        top_p=top_p,
                        max_tokens=max_tokens,
                    )
                except OpenAIError as retry_error:
                    logger.warning('gapgpt_chat_failed correlation_id=%s error=%s',
                                   correlation, type(retry_error).__name__)
                    raise sanitized_error(retry_error) from None
            logger.warning('gapgpt_chat_failed correlation_id=%s error=%s',
                           correlation, type(error).__name__)
            raise sanitized_error(error) from None

    def verify_provider(self) -> dict:
        """Authenticate and confirm configured models via GET /models. No generation."""
        try:
            catalog = self.client.get('/models', cast_to=dict)
            ids = {row['id'] for row in catalog['data']}
            if self.settings.llm_model not in ids:
                raise ProviderError('Configured LLM is absent from the GapGPT model catalog')
            if self.settings.embedding_model not in ids:
                raise ProviderError('Configured embedding model is absent from the GapGPT model catalog')
            return {
                'provider': 'gapgpt',
                'base_url': self.settings.base_url,
                'llm': next((row for row in catalog['data'] if row['id'] == self.settings.llm_model), None),
                'embedding': next((row for row in catalog['data'] if row['id'] == self.settings.embedding_model), None),
            }
        except OpenAIError as error:
            raise sanitized_error(error) from None
        except (KeyError, TypeError):
            raise ProviderError('Unexpected GapGPT catalog response') from None

    def close(self):
        if self._client is not None:
            self._client.close()
        if self._http is not None:
            self._http.close()
            self._http = None
