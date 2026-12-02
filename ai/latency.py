"""Request-scoped monotonic timings; never serialize arguments or provider bodies."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
import json
import logging
from time import perf_counter
import uuid

logger = logging.getLogger(__name__)
_trace = ContextVar('taxyar_latency', default=None)
_parent = ContextVar('taxyar_latency_parent', default=None)


def request_id():
    trace = _trace.get()
    return trace['request_id'] if trace else str(uuid.uuid4())


def metrics(**values):
    """Only numeric/boolean/null measurements can reach the structured log."""
    trace = _trace.get()
    if trace is not None:
        safe = {k: v for k, v in values.items() if v is None or type(v) in (int, float, bool)}
        logger.info('latency %s', json.dumps(dict(event='metrics', request_id=trace['request_id'],
                                                span_id=_parent.get(),
                                                offset_seconds=perf_counter() - trace['started'], **safe)))


@contextmanager
def span(stage):
    trace = _trace.get()
    if trace is None:
        yield
        return
    parent = _parent.get()
    row = dict(span_id=len(trace['spans']), parent_span_id=parent, stage=stage,
               offset_seconds=perf_counter() - trace['started'], child_seconds=0.0)
    trace['spans'].append(row)
    token = _parent.set(row['span_id'])
    started = perf_counter()
    success = False
    try:
        yield
        success = True
    finally:
        elapsed = perf_counter() - started
        row.update(duration_seconds=elapsed, exclusive_seconds=max(0.0, elapsed - row.pop('child_seconds')),
                   success=success)
        if parent is not None:
            trace['spans'][parent]['child_seconds'] += elapsed
        _parent.reset(token)
        logger.info('latency %s', json.dumps(dict(event='stage', request_id=trace['request_id'], **row)))


def timed(stage):
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            with span(stage):
                return function(*args, **kwargs)
        return wrapped
    return decorate


def traced(stage):
    """Nested backend/pipeline scopes reuse one ID and reset context on failures."""
    def decorate(function):
        @wraps(function)
        def wrapped(*args, **kwargs):
            owner = _trace.get() is None
            token = None
            if owner:
                token = _trace.set(dict(request_id=str(uuid.uuid4()), started=perf_counter(), spans=[]))
            try:
                with span(stage):
                    return function(*args, **kwargs)
            finally:
                if owner:
                    trace = _trace.get()
                    logger.info('latency %s', json.dumps(dict(event='summary', request_id=trace['request_id'],
                                duration_seconds=perf_counter() - trace['started'], spans=trace['spans'])))
                    _trace.reset(token)
        return wrapped
    return decorate
