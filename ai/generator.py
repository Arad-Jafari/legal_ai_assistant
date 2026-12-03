"""Evidence-grounded legal answer generation; does not retrieve or embed."""
from __future__ import annotations

from ai.latency import timed

from time import perf_counter

from ai.api_client import ProviderError
from ai.citation_validator import (
    detect_unambiguous_article_attribution_mismatches,
    validate_citations,
    verification_warnings,
)
from ai.generation_types import GenerationError, GenerationRequest, GenerationResponse, GenerationUsage
from ai.legal_references import attach_legal_reference_section, strip_model_legal_reference_section
from ai.llm_client import LLMClient
from ai.prompt_builder import build_chat_messages, load_system_prompt
from ai.response_parser import parse_model_answer


INSUFFICIENT_ANSWER = (
    'بر اساس منابع حقوقی موجود، اطلاعات کافی برای پاسخ قطعی به این سؤال در دسترس نیست.'
)
CRIMINAL_COVERAGE_LIMITATION = (
    'پایگاه دانش فعلی منابع قانون مجازات و آیین دادرسی کیفری را در بر ندارد؛ '
    'بنابراین عنوان اتهام، مجازات یا مسیر شکایت از شواهد موجود قابل تعیین نیست.'
)
AMBIGUOUS_CONFLICT_CLARIFICATION = (
    'منظورتان درگیری فیزیکی، تهدید یا توهین، یا اختلاف مدنی/مالی است؟'
)


def _preview(text: str | None, limit: int = 400) -> str | None:
    if not text:
        return None
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + '…'


def _is_ambiguous_conflict_question(question: str) -> bool:
    normalized = question.replace('\u064a', '\u06cc').replace('\u0643', '\u06a9')
    conflict_terms = ('دعوا', 'درگیری', 'اختلاف')
    specified_types = ('فیزیکی', 'ضرب و جرح', 'تهدید', 'توهین', 'مالی', 'قرارداد', 'بدهی')
    action_terms = ('شکایت', 'پیگیری', 'چه کار کنم', 'چطور')
    return (any(term in normalized for term in conflict_terms)
            and any(term in normalized for term in action_terms)
            and not any(term in normalized for term in specified_types))


class LegalGenerator:
    def __init__(self, settings, llm: LLMClient | None = None):
        self.settings = settings
        self.llm = llm if llm is not None else LLMClient(settings)
        self._system_prompt = None

    @property
    def system_prompt(self):
        if self._system_prompt is None:
            self._system_prompt = load_system_prompt(self.settings.llm_system_prompt_path)
        return self._system_prompt

    def _usage_from_completion(self, completion, logical_requests: int, duration: float) -> GenerationUsage:
        return GenerationUsage(
            requested_model=completion.requested_model,
            returned_model=completion.returned_model,
            prompt_tokens=completion.prompt_tokens,
            completion_tokens=completion.completion_tokens,
            total_tokens=completion.total_tokens,
            logical_api_requests=logical_requests,
            duration_seconds=duration,
            usage_complete=completion.total_tokens is not None,
            finish_reason=completion.finish_reason,
        )

    def _usage_from_entry(self, duration: float = 0.0) -> GenerationUsage | None:
        if not self.llm.usage:
            return GenerationUsage(
                requested_model=self.settings.llm_model, returned_model=None,
                prompt_tokens=None, completion_tokens=None, total_tokens=None,
                logical_api_requests=0, duration_seconds=duration, usage_complete=False,
            )
        entry = self.llm.usage[-1]
        return GenerationUsage(
            requested_model=entry.get('requested_model', self.settings.llm_model),
            returned_model=entry.get('returned_model'),
            prompt_tokens=entry.get('prompt_tokens'),
            completion_tokens=entry.get('completion_tokens'),
            total_tokens=entry.get('total_tokens'),
            logical_api_requests=1,
            duration_seconds=entry.get('duration_seconds', duration),
            usage_complete=entry.get('total_tokens') is not None,
            finish_reason=entry.get('finish_reason'),
        )

    def _available_ids(self, request: GenerationRequest) -> list[str]:
        return [block.source_id for block in request.context.blocks if block.included]

    def _deterministic_response(self, request: GenerationRequest, status: str, *,
                                answer: str | None = None, clarification: str | None = None,
                                limitations: list[str] | None = None,
                                warnings: list[str] | None = None,
                                timings: dict | None = None) -> GenerationResponse:
        return GenerationResponse(
            status=status,
            answer=answer,
            cited_source_ids=[],
            sources=[],
            limitations=list(limitations or []),
            warnings=list(dict.fromkeys([*(request.warnings or []), *(warnings or [])])),
            clarification_question=clarification,
            finish_reason=None,
            model=None,
            usage=GenerationUsage(
                requested_model=self.settings.llm_model, returned_model=None,
                prompt_tokens=None, completion_tokens=None, total_tokens=None,
                logical_api_requests=0, duration_seconds=0.0, usage_complete=False,
            ),
            timings=dict(timings or {}),
            system_prompt_fingerprint=self.system_prompt.fingerprint,
            system_prompt_file_sha256=self.system_prompt.file_sha256,
            available_source_ids=self._available_ids(request),
        )

    def assess_preconditions(self, request: GenerationRequest) -> GenerationResponse | None:
        if request.upstream_error:
            return self._deterministic_response(
                request, 'UPSTREAM_FAILURE',
                limitations=[f'Upstream failure: {request.upstream_error}'],
                warnings=['Generation skipped because retrieval/context construction failed'],
            )
        if request.evidence_status == 'AMBIGUOUS_REFERENCE' or request.ambiguous_references:
            names = []
            for ref in request.ambiguous_references:
                if ref.law_name:
                    names.append(ref.law_name)
            for block in request.context.blocks:
                label = block.source_reference.instrument_label or block.source_reference.law_name
                if label:
                    names.append(label)
            unique = list(dict.fromkeys(names))[:8]
            detail = '؛ '.join(unique) if unique else 'چند قانون یا سند حقوقی مختلف'
            article = None
            if request.ambiguous_references and request.ambiguous_references[0].article_number:
                article = request.ambiguous_references[0].article_number
            clarification = (
                f'منظور شما ماده {article} کدام قانون است؟ این شماره ماده در چند قانون مختلف وجود دارد '
                f'({detail}). لطفاً نام قانون مورد نظر را مشخص کنید.'
                if article else
                f'ارجاع حقوقی مبهم است و در چند قانون/سند مختلف وجود دارد ({detail}). '
                'لطفاً نام قانون مورد نظر را مشخص کنید.'
            )
            return self._deterministic_response(
                request, 'CLARIFICATION_REQUIRED',
                clarification=clarification,
                limitations=['Ambiguous legal reference; no single provision was selected'],
            )
        if request.evidence_status in {'NO_RESULTS', 'INSUFFICIENT_EVIDENCE'} or request.context.included_count == 0:
            if _is_ambiguous_conflict_question(request.question):
                return self._deterministic_response(
                    request, 'CLARIFICATION_REQUIRED',
                    clarification=AMBIGUOUS_CONFLICT_CLARIFICATION,
                    limitations=[CRIMINAL_COVERAGE_LIMITATION],
                )
            limitations = ['No complete legal passages were available in the supplied context']
            if any(term in request.question for term in ('ضرب و جرح', 'درگیری فیزیکی', 'تهدید', 'توهین')):
                limitations.append(CRIMINAL_COVERAGE_LIMITATION)
            return self._deterministic_response(
                request, 'INSUFFICIENT_EVIDENCE',
                answer=INSUFFICIENT_ANSWER,
                limitations=limitations,
            )
        return None

    @timed('generation')
    def generate(self, request: GenerationRequest) -> GenerationResponse:
        if not isinstance(request.question, str) or not request.question.strip():
            raise ValueError('Generation question must be nonempty text')
        started = perf_counter()
        timings: dict = {}
        early = self.assess_preconditions(request)
        if early is not None:
            early.timings['total_generation_seconds'] = perf_counter() - started
            return early
        if not request.allow_generation:
            raise GenerationError('Live generation requires explicit authorization')

        prompt_started = perf_counter()
        built = build_chat_messages(
            request.question, request.context, self.system_prompt,
            max_input_chars=self.settings.llm_max_input_chars,
            warnings=request.warnings,
            api_key=self.settings.api_key,
        )
        timings['prompt_construction_seconds'] = perf_counter() - prompt_started

        api_started = perf_counter()
        try:
            completion = self.llm.complete(built.messages)
        except ProviderError as error:
            timings['api_request_seconds'] = perf_counter() - api_started
            timings['total_generation_seconds'] = perf_counter() - started
            return GenerationResponse(
                status='PROVIDER_ERROR',
                answer=None,
                cited_source_ids=[],
                sources=[],
                limitations=[str(error)],
                warnings=list(request.warnings),
                usage=self._usage_from_entry(perf_counter() - api_started),
                timings=timings,
                system_prompt_fingerprint=built.system_prompt_fingerprint,
                system_prompt_file_sha256=built.system_prompt_file_sha256,
                available_source_ids=built.available_source_ids,
                validation_errors=[str(error)],
            )
        timings['api_request_seconds'] = perf_counter() - api_started
        usage = self._usage_from_completion(completion, 1, completion.duration_seconds)

        if completion.truncated:
            timings['total_generation_seconds'] = perf_counter() - started
            return GenerationResponse(
                status='INCOMPLETE_GENERATION',
                answer=None,
                cited_source_ids=[],
                sources=[],
                limitations=['Output truncated by token limit before a complete validated answer'],
                warnings=list(request.warnings),
                finish_reason=completion.finish_reason,
                model=completion.returned_model,
                usage=usage,
                timings=timings,
                system_prompt_fingerprint=built.system_prompt_fingerprint,
                system_prompt_file_sha256=built.system_prompt_file_sha256,
                raw_content=None,
                available_source_ids=built.available_source_ids,
                unvalidated_answer_preview=_preview(completion.content),
                validation_errors=['Incomplete generation due to token-limit truncation'],
            )

        parse_started = perf_counter()
        try:
            parsed = parse_model_answer(completion.content)
        except ValueError as error:
            timings['response_parsing_seconds'] = perf_counter() - parse_started
            timings['total_generation_seconds'] = perf_counter() - started
            return GenerationResponse(
                status='INVALID_RESPONSE',
                answer=None,
                cited_source_ids=[],
                sources=[],
                limitations=[str(error)],
                warnings=list(request.warnings),
                finish_reason=completion.finish_reason,
                model=completion.returned_model,
                usage=usage,
                timings=timings,
                system_prompt_fingerprint=built.system_prompt_fingerprint,
                system_prompt_file_sha256=built.system_prompt_file_sha256,
                raw_content=None,
                available_source_ids=built.available_source_ids,
                unvalidated_answer_preview=_preview(completion.content),
                validation_errors=[str(error)],
                outcome_class='invalid_structured_response',
            )
        timings['response_parsing_seconds'] = perf_counter() - parse_started

        allow_empty = parsed.answer_status in {'insufficient_evidence', 'clarification_required'}
        cite_started = perf_counter()
        citation = validate_citations(
            parsed.answer, parsed.cited_source_ids, request.context,
            require_citations=self.settings.llm_require_citations and parsed.answer_status in {
                'answered', 'partial_evidence',
            },
            allow_empty=allow_empty,
            clarification_question=parsed.clarification_question,
            limitations=parsed.limitations,
        )
        timings['citation_validation_seconds'] = perf_counter() - cite_started
        if not citation.valid:
            timings['total_generation_seconds'] = perf_counter() - started
            return GenerationResponse(
                status='INVALID_CITATIONS',
                answer=None,
                cited_source_ids=[],
                sources=[],
                limitations=list(citation.errors),
                warnings=list(request.warnings) + [
                    'Rejected model output is unvalidated diagnostic material only; not an approved legal answer'
                ],
                clarification_question=None,
                finish_reason=completion.finish_reason,
                model=completion.returned_model,
                usage=usage,
                timings=timings,
                system_prompt_fingerprint=built.system_prompt_fingerprint,
                system_prompt_file_sha256=built.system_prompt_file_sha256,
                raw_content=None,
                validation_errors=list(citation.errors),
                available_source_ids=citation.available_source_ids,
                extracted_source_ids=citation.answer_citations,
                declared_source_ids=citation.declared_citations,
                unvalidated_answer_preview=_preview(parsed.answer or parsed.clarification_question),
                outcome_class='application_rejection',
            )

        # Attribution check uses the substantive body only so a fabricated trailing
        # "مستندات و مواد قانونی" appendix cannot convert a valid answer into a rejection,
        # and cannot hide a body-level mismatch by being stripped later.
        substantive_answer = strip_model_legal_reference_section(parsed.answer or '')
        attribution_errors = detect_unambiguous_article_attribution_mismatches(
            substantive_answer, request.context,
        )
        if attribution_errors:
            timings['total_generation_seconds'] = perf_counter() - started
            return GenerationResponse(
                status='INVALID_CITATIONS',
                answer=None,
                cited_source_ids=[],
                sources=[],
                limitations=list(attribution_errors),
                warnings=list(request.warnings) + [
                    'Rejected model output is unvalidated diagnostic material only; not an approved legal answer'
                ],
                clarification_question=None,
                finish_reason=completion.finish_reason,
                model=completion.returned_model,
                usage=usage,
                timings=timings,
                system_prompt_fingerprint=built.system_prompt_fingerprint,
                system_prompt_file_sha256=built.system_prompt_file_sha256,
                raw_content=None,
                validation_errors=list(attribution_errors),
                available_source_ids=citation.available_source_ids,
                extracted_source_ids=citation.answer_citations,
                declared_source_ids=citation.declared_citations,
                unvalidated_answer_preview=_preview(parsed.answer or parsed.clarification_question),
                outcome_class='application_rejection',
            )

        status_map = {
            'answered': 'ANSWERED',
            'partial_evidence': 'PARTIAL_EVIDENCE',
            'insufficient_evidence': 'INSUFFICIENT_EVIDENCE',
            'clarification_required': 'CLARIFICATION_REQUIRED',
        }
        warnings = list(request.warnings) + verification_warnings(citation.sources)
        limitations = list(parsed.limitations)
        limitations.append(
            'Citation identifier validation does not establish factual entailment or legal correctness.'
        )
        final_answer = parsed.answer
        if parsed.answer_status in {'answered', 'partial_evidence'} and citation.cited_source_ids:
            final_answer = attach_legal_reference_section(
                parsed.answer, citation.cited_source_ids, citation.sources,
            )
        timings['total_generation_seconds'] = perf_counter() - started
        return GenerationResponse(
            status=status_map[parsed.answer_status],
            answer=final_answer,
            cited_source_ids=citation.cited_source_ids,
            sources=citation.sources,
            limitations=list(dict.fromkeys(limitations)),
            warnings=list(dict.fromkeys(warnings)),
            clarification_question=parsed.clarification_question,
            finish_reason=completion.finish_reason,
            model=completion.returned_model,
            usage=usage,
            timings=timings,
            system_prompt_fingerprint=built.system_prompt_fingerprint,
            system_prompt_file_sha256=built.system_prompt_file_sha256,
            raw_content=None,
            available_source_ids=citation.available_source_ids,
            extracted_source_ids=citation.answer_citations,
            declared_source_ids=citation.declared_citations,
        )

    def close(self):
        self.llm.close()
