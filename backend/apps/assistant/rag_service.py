"""Process-local serialized adapter around LegalAssistant."""
from __future__ import annotations

import logging
import threading
from contextlib import contextmanager
from ai.latency import traced, timed, span
from typing import Any, Callable

from django.conf import settings

logger = logging.getLogger('batax')

_lock = threading.Lock()
_assistant = None
_assistant_factory: Callable | None = None


def configure_assistant_factory(factory: Callable | None) -> None:
    """Tests inject mocked assistants via this hook."""
    global _assistant, _assistant_factory
    with _lock:
        if _assistant is not None and hasattr(_assistant, 'close'):
            try:
                _assistant.close()
            except Exception:  # noqa: BLE001
                pass
        _assistant = None
        _assistant_factory = factory


@timed('backend_assistant_initialization')
def _get_assistant():
    global _assistant
    if _assistant is not None:
        return _assistant
    if _assistant_factory is not None:
        _assistant = _assistant_factory()
        return _assistant
    from ai.orchestrator import LegalAssistant
    from apps.assistant.root_config import load_rag_settings
    _assistant = LegalAssistant.create(load_rag_settings())
    return _assistant


@contextmanager
def _timed_lock():
    with span('backend_lock_wait'):
        _lock.acquire()
    try:
        yield
    finally:
        _lock.release()


@traced('backend_rag_total')
def ask_legal_question(question: str) -> Any:
    """Serialize RAG calls within this process. Does not hold DB locks."""
    if not settings.RAG_LIVE_ENABLED and _assistant_factory is None:
        from ai.pipeline_types import AssistantResponse, PipelineUsage, PipelineTimings
        return AssistantResponse(
            request_id='offline',
            status='CONFIGURATION_ERROR',
            question=question,
            answer=None,
            limitations=['استنتاج زنده غیرفعال است. برای فعال‌سازی RAG_LIVE_ENABLED را تنظیم کنید.'],
            usage=PipelineUsage(),
            timings=PipelineTimings(),
        )
    with _timed_lock():
        assistant = _get_assistant()
        allow_live = bool(settings.RAG_LIVE_ENABLED) or _assistant_factory is not None
        if _assistant_factory is not None:
            # Mocked assistants accept a simple namespace-compatible object.
            from types import SimpleNamespace
            return assistant.ask(SimpleNamespace(question=question, allow_live=allow_live))
        from ai.pipeline_types import AssistantRequest
        return assistant.ask(AssistantRequest(question=question, allow_live=allow_live))


@traced('worker_warmup')
def warm_assistant() -> bool:
    """Prepare this worker's existing assistant without paid inference."""
    if not settings.RAG_LIVE_ENABLED:
        return False
    with _timed_lock():
        _get_assistant()
    return True
