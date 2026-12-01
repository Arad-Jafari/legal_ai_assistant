"""Optional historical OpenRouter catalog cost estimates (not actual billing)."""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class CostRates:
    embedding_input_per_1m: float = 0.01
    llm_input_per_1m: float = 0.10
    llm_output_per_1m: float = 0.30
    currency: str = 'USD'
    source: str = 'historical_openrouter_catalog_observation'
    observation_date: str = 'unknown'

    def validated(self) -> 'CostRates':
        for name in ('embedding_input_per_1m', 'llm_input_per_1m', 'llm_output_per_1m'):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0 or value != value:
                raise ValueError(f'{name} must be a nonnegative finite number')
        return self


def estimate_cost(*, embedding_tokens: int | None, llm_input_tokens: int | None,
                  llm_output_tokens: int | None, rates: CostRates) -> dict:
    rates = rates.validated()
    parts = {}
    complete = True
    total = 0.0
    if embedding_tokens is None:
        complete = False
        parts['embedding_cost'] = None
    else:
        parts['embedding_cost'] = round((embedding_tokens / 1_000_000) * rates.embedding_input_per_1m, 8)
        total += parts['embedding_cost']
    if llm_input_tokens is None:
        complete = False
        parts['generation_input_cost'] = None
    else:
        parts['generation_input_cost'] = round((llm_input_tokens / 1_000_000) * rates.llm_input_per_1m, 8)
        total += parts['generation_input_cost']
    if llm_output_tokens is None:
        complete = False
        parts['generation_output_cost'] = None
    else:
        parts['generation_output_cost'] = round((llm_output_tokens / 1_000_000) * rates.llm_output_per_1m, 8)
        total += parts['generation_output_cost']
    return dict(
        currency=rates.currency,
        rates=asdict(rates),
        estimate_complete=complete and all(v is not None for v in parts.values()),
        partial_estimate=not complete,
        total_estimated_cost=None if not any(v is not None for v in parts.values()) else round(total, 8),
        **parts,
        disclaimer='Historical catalog estimate only; not actual billing and not a hard spend limit.',
    )


def scale_estimate(per_question: float | None, counts: tuple[int, ...] = (100, 1000, 10000)) -> dict:
    if per_question is None:
        return {f'estimated_cost_for_{n}': None for n in counts}
    return {f'estimated_cost_for_{n}': round(per_question * n, 8) for n in counts}
