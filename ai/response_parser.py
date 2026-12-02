"""Strict local parser for model JSON answers."""
from __future__ import annotations

from ai.latency import timed

import json
import re

from ai.citation_validator import normalize_source_id
from ai.generation_types import MODEL_ANSWER_STATUSES, ParsedModelAnswer


_FENCE_RE = re.compile(r'^```(?:json)?\s*(.*?)\s*```$', re.DOTALL | re.IGNORECASE)

# Documented normalization: empty answer strings may become null only for these statuses.
_EMPTY_ANSWER_NORMALIZE_STATUSES = frozenset({'clarification_required', 'insufficient_evidence'})


def _strip_optional_fence(text: str) -> str:
    stripped = text.strip()
    match = _FENCE_RE.match(stripped)
    return match.group(1).strip() if match else stripped


@timed('json_parsing')
def parse_model_answer(content: str) -> ParsedModelAnswer:
    """Parse and validate the model JSON object.

    Status-specific rules:
    - answered / partial_evidence: nonempty answer; clarification_question must be null
    - clarification_required: answer must be null; nonempty clarification_question
    - insufficient_evidence: answer null or nonempty controlled text; clarification null

    Normalization: for clarification_required and insufficient_evidence only, an empty
    answer string ("") is treated as null when all other status rules are satisfied.
    This does not apply to answered or partial_evidence, and does not repair malformed JSON.
    """
    if not isinstance(content, str) or not content.strip():
        raise ValueError('Empty completion content')
    candidate = _strip_optional_fence(content)
    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError as error:
        raise ValueError('Malformed completion JSON') from error
    if not isinstance(payload, dict):
        raise ValueError('Completion JSON must be an object')
    required = {'answer_status', 'answer', 'cited_source_ids', 'limitations', 'clarification_question'}
    missing = required - set(payload)
    if missing:
        raise ValueError(f'Missing required fields: {sorted(missing)}')
    unexpected = set(payload) - required
    if unexpected:
        raise ValueError(f'Unexpected fields: {sorted(unexpected)}')
    status = payload['answer_status']
    if status not in MODEL_ANSWER_STATUSES:
        raise ValueError('Invalid answer_status')

    answer = payload['answer']
    if answer is not None and not isinstance(answer, str):
        raise ValueError('answer must be text or null')
    if isinstance(answer, str) and not answer.strip():
        if status in _EMPTY_ANSWER_NORMALIZE_STATUSES:
            answer = None
        else:
            raise ValueError('answer must be nonempty text or null')

    cited = payload['cited_source_ids']
    if not isinstance(cited, list) or any(not isinstance(item, str) or not item.strip() for item in cited):
        raise ValueError('cited_source_ids must be a list of nonempty strings')
    limitations = payload['limitations']
    if not isinstance(limitations, list) or any(not isinstance(item, str) for item in limitations):
        raise ValueError('limitations must be a list of strings')
    clarification = payload['clarification_question']
    if clarification is not None and (not isinstance(clarification, str) or not clarification.strip()):
        raise ValueError('clarification_question must be nonempty text or null')

    if status in {'answered', 'partial_evidence'}:
        if answer is None:
            raise ValueError('Substantive answers require nonempty answer text')
        if clarification is not None:
            raise ValueError('Substantive answers must not include clarification_question')
    elif status == 'clarification_required':
        if answer is not None:
            raise ValueError('clarification_required requires answer to be null')
        if clarification is None:
            raise ValueError('clarification_required requires clarification_question')
    elif status == 'insufficient_evidence':
        if clarification is not None:
            raise ValueError('insufficient_evidence must not include clarification_question')

    normalized_cited: list[str] = []
    for item in cited:
        token = item.strip()
        normalized = normalize_source_id(token)
        # Keep unrecognized tokens so citation validation can reject them explicitly.
        candidate = normalized if normalized is not None else token
        if candidate not in normalized_cited:
            normalized_cited.append(candidate)

    return ParsedModelAnswer(
        answer_status=status,
        answer=answer.strip() if isinstance(answer, str) else None,
        cited_source_ids=normalized_cited,
        limitations=[item.strip() for item in limitations if item.strip()],
        clarification_question=clarification.strip() if isinstance(clarification, str) else None,
    )
