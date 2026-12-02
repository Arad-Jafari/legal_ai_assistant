"""OpenRouter transport. Constructing a client makes no network requests."""
from openai import OpenAI, OpenAIError, APIStatusError, APITimeoutError, APIConnectionError
from config import Settings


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

    def _count_request(self, _request) -> None:
        self.http_attempts += 1

    @property
    def client(self):
        if self._client is None:
            if not self.settings.api_key.strip():
                raise ValueError('OPENAI_API_KEY is required for live access')
            import httpx
            self._http = httpx.Client(event_hooks={'request': [self._count_request]}, timeout=self._timeout,
                                      follow_redirects=True)
            self._client = OpenAI(api_key=self.settings.api_key, base_url=self.settings.base_url,
                                  timeout=self._timeout, max_retries=self._max_retries, http_client=self._http)
        return self._client

    def embeddings(self, texts: list[str]):
        try:
            return self.client.embeddings.create(
                model=self.settings.embedding_model, input=texts, encoding_format='float',
            )
        except OpenAIError as error:
            raise sanitized_error(error) from None

    def chat_completions(self, messages: list[dict], *, temperature: float, top_p: float, max_tokens: int):
        try:
            # OpenAI-compatible JSON object mode (not JSON Schema). Helps enforce structured replies.
            return self.client.chat.completions.create(
                model=self.settings.llm_model,
                messages=messages,
                temperature=temperature,
                top_p=top_p,
                max_tokens=max_tokens,
                response_format={'type': 'json_object'},
            )
        except OpenAIError as error:
            raise sanitized_error(error) from None

    def verify_provider(self) -> dict:
        """Check authentication and both catalogs, without generating tokens."""
        try:
            self.client.get('/key', cast_to=dict)
            chat = self.client.get('/models', cast_to=dict)
            embeddings = self.client.get('/embeddings/models', cast_to=dict)
            if self.settings.llm_model not in {row['id'] for row in chat['data']}:
                raise ProviderError('Configured LLM is absent from the model catalog')
            if self.settings.embedding_model not in {row['id'] for row in embeddings['data']}:
                raise ProviderError('Configured embedding model is absent from the embedding catalog')
            return {kind: {key: row.get(key) for key in ('id', 'pricing', 'context_length')}
                    for kind, catalog, model in (('llm', chat, self.settings.llm_model),
                                                 ('embedding', embeddings, self.settings.embedding_model))
                    for row in catalog['data'] if row['id'] == model}
        except OpenAIError as error:
            raise sanitized_error(error) from None
        except (KeyError, TypeError):
            raise ProviderError('Unexpected provider catalog response') from None

    def close(self):
        if self._client is not None:
            self._client.close()
        if self._http is not None:
            self._http.close()
            self._http = None
