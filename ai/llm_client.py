"""Qwen/DeepSeek chat completions with strict response validation; no retrieval imports."""
from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

from ai.api_client import APIClient, ProviderError
from config import Settings
from ai.latency import metrics


GENERATION_MAX_RETRIES = 0

# Observed GapGPT hosted route -> exact served model identity. No family/prefix matching.
RETURNED_MODEL_ALIASES = {
    'gapgpt-deepseek-v4.1-flash': frozenset({'deepseek-ai/deepseek-v4.1-flash'}),
}


def models_match(requested: str, returned: str | None) -> bool:
    if not isinstance(returned, str):
        return False
    requested_id, returned_id = requested.casefold(), returned.casefold()
    return (requested_id == returned_id
            or returned_id in RETURNED_MODEL_ALIASES.get(requested_id, ()))


@dataclass
class CompletionResult:
    content: str
    requested_model: str
    returned_model: str | None
    finish_reason: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    duration_seconds: float
    truncated: bool


class LLMClient:
    """Low-level chat completion client using generation-specific timeout/retries."""

    def __init__(self, settings: Settings, api: APIClient | None = None):
        self.settings = settings
        self.api = api if api is not None else APIClient(
            # Keep generation one-shot even if a legacy environment sets retries.
            settings, timeout=settings.llm_timeout, max_retries=GENERATION_MAX_RETRIES,
        )
        self.usage: list[dict] = []

    def complete(self, messages: list[dict]) -> CompletionResult:
        if not isinstance(messages, list) or not messages:
            raise ValueError('messages must be a nonempty list')
        for message in messages:
            if not isinstance(message, dict) or message.get('role') not in {'system', 'user', 'assistant'}:
                raise ValueError('Invalid chat message role or structure')
            if not isinstance(message.get('content'), str) or not message['content'].strip():
                raise ValueError('Chat message content must be nonempty text')

        entry = dict(
            requested_model=self.settings.llm_model, returned_model=None, success=False,
            prompt_tokens=None, completion_tokens=None, total_tokens=None, finish_reason=None,
            request_count=len(self.usage) + 1,
            reasoning_tokens=None, reasoning_present=False,
            prompt_characters=sum(len(message['content']) for message in messages),
            output_token_budget=self.settings.llm_max_output_tokens,
        )
        started = perf_counter()
        try:
            response = self.api.chat_completions(
                messages,
                temperature=self.settings.llm_temperature,
                top_p=self.settings.llm_top_p,
                max_tokens=self.settings.llm_max_output_tokens,
            )
            returned_model = getattr(response, 'model', None)
            entry['returned_model'] = returned_model
            usage = getattr(response, 'usage', None)
            if usage is not None:
                entry['prompt_tokens'] = getattr(usage, 'prompt_tokens', None)
                entry['completion_tokens'] = getattr(usage, 'completion_tokens', None)
                entry['total_tokens'] = getattr(usage, 'total_tokens', None)
                details = getattr(usage, 'completion_tokens_details', None)
                entry['reasoning_tokens'] = getattr(details, 'reasoning_tokens', None)
            if not models_match(self.settings.llm_model, returned_model):
                raise ProviderError(
                    f"Model identifier mismatch: requested {self.settings.llm_model!r}, "
                    f"returned {returned_model!r}"
                )
            choices = getattr(response, 'choices', None)
            if not choices:
                raise ProviderError('Missing response choices')
            choice = choices[0]
            finish_reason = getattr(choice, 'finish_reason', None)
            entry['finish_reason'] = finish_reason
            message = getattr(choice, 'message', None)
            content = getattr(message, 'content', None) if message is not None else None
            reasoning = (getattr(message, 'reasoning_content', None)
                         or getattr(message, 'reasoning', None)) if message is not None else None
            entry['reasoning_present'] = bool(reasoning)
            # qwen3.6-35b-a3b may emit reasoning_* fields before final content.
            if (not isinstance(content, str) or not content.strip()) and message is not None:
                reasoning = getattr(message, 'reasoning_content', None) or getattr(message, 'reasoning', None)
                if isinstance(reasoning, str) and reasoning.strip() and finish_reason == 'length':
                    raise ProviderError(
                        'Completion truncated during model reasoning; no final answer was produced'
                    )
            if not isinstance(content, str) or not content.strip():
                raise ProviderError('Empty completion content')
            truncated = finish_reason == 'length'
            entry['success'] = not truncated
            return CompletionResult(
                content=content,
                requested_model=self.settings.llm_model,
                returned_model=returned_model,
                finish_reason=finish_reason,
                prompt_tokens=entry['prompt_tokens'],
                completion_tokens=entry['completion_tokens'],
                total_tokens=entry['total_tokens'],
                duration_seconds=perf_counter() - started,
                truncated=truncated,
            )
        except ProviderError:
            raise
        finally:
            entry['duration_seconds'] = perf_counter() - started
            self.usage.append(entry)
            metrics(prompt_characters=entry['prompt_characters'],
                    prompt_token_estimate=(entry['prompt_characters'] + 3) // 4,
                    prompt_tokens=entry['prompt_tokens'], completion_tokens=entry['completion_tokens'],
                    reasoning_tokens=entry['reasoning_tokens'], total_tokens=entry['total_tokens'],
                    reasoning_present=entry['reasoning_present'], generation_success=entry['success'])

    def close(self):
        self.api.close()
