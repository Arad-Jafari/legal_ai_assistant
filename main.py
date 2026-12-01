"""Iranian Legal AI Assistant CLI — Phase 6 end-to-end RAG entry point.

Paid embedding and LLM inference require explicit --live authorization.
Interactive sessions are independent single-question turns (no conversation memory).
Live inference sends the question and selected legal evidence to OpenRouter.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import TextIO

from ai.orchestrator import ConfigurationError, LegalAssistant
from ai.pipeline_types import AssistantRequest, AssistantResponse
from config import load_settings
from rag.retrieval_types import RetrievalFilters
from rag.vector_store import StoreError


SUCCESS_STATUSES = frozenset({
    'ANSWERED', 'PARTIAL_EVIDENCE', 'INSUFFICIENT_EVIDENCE', 'CLARIFICATION_REQUIRED',
})
AUTH_STATUSES = frozenset({'AUTHORIZATION_REQUIRED'})


def _configure_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description='Experimental Iranian legal RAG assistant (not professional legal advice).',
    )
    parser.add_argument('--query', help='Single Persian legal question')
    parser.add_argument('--mode', choices=['auto', 'semantic', 'exact'], default=None)
    parser.add_argument('--top-k', type=int)
    parser.add_argument('--category')
    parser.add_argument('--law-name')
    parser.add_argument('--article-number')
    parser.add_argument('--live', action='store_true', help='Authorize paid embedding and LLM requests')
    parser.add_argument('--json', action='store_true', help='Emit one JSON object on stdout')
    parser.add_argument('--show-diagnostics', action='store_true')
    parser.add_argument('--interactive', action='store_true', help='Interactive terminal session')
    return parser


def _filters_from_args(args) -> RetrievalFilters | None:
    active = {}
    if args.category:
        active['category'] = args.category
    if getattr(args, 'law_name', None):
        active['law_name'] = args.law_name
    if getattr(args, 'article_number', None):
        active['article_number'] = str(args.article_number)
    return RetrievalFilters(**active) if active else None


def format_human(response: AssistantResponse, *, stream: TextIO = sys.stdout) -> None:
    print(f'Request ID: {response.request_id}', file=stream)
    print(f'Status: {response.status}', file=stream)
    print(f'Question: {response.question}', file=stream)
    print('', file=stream)
    if response.status == 'CLARIFICATION_REQUIRED' and response.clarification_question:
        print('Clarification required:', file=stream)
        print(response.clarification_question, file=stream)
    elif response.answer:
        print('Answer:', file=stream)
        print(response.answer, file=stream)
    elif response.status == 'AUTHORIZATION_REQUIRED':
        print('Paid inference is not authorized. Re-run with --live to execute embeddings/generation.', file=stream)
    elif response.error:
        print(f'Error ({response.error.stage}/{response.error.code}): {response.error.message}', file=stream)
    else:
        print('No validated answer is available for this status.', file=stream)

    if response.clarification_question and response.status != 'CLARIFICATION_REQUIRED':
        print('', file=stream)
        print('Clarification question:', file=stream)
        print(response.clarification_question, file=stream)

    if response.sources:
        print('', file=stream)
        print('Cited sources:', file=stream)
        for src in response.sources:
            label = src.article_label or (f'ماده {src.article_number}' if src.article_number else 'article unavailable')
            print(f'[{src.source_id}] {src.law_name or "قانون نامشخص"} — {label}', file=stream)
            print(f'  Source: {src.source_file or "unavailable"}', file=stream)
            print(f'  PDF page: {src.page_start if src.page_start is not None else "unavailable"}', file=stream)
            print(f'  Legal status: {src.legal_status or "unavailable"}', file=stream)
            print(f'  Requires review: {src.requires_review}', file=stream)

    if response.warnings:
        print('', file=stream)
        print('Warnings:', file=stream)
        for item in response.warnings:
            print(f'  - {item}', file=stream)

    if response.limitations:
        print('', file=stream)
        print('Limitations:', file=stream)
        for item in response.limitations:
            print(f'  - {item}', file=stream)

    if response.validation_errors:
        print('', file=stream)
        print('Validation errors:', file=stream)
        for item in response.validation_errors:
            print(f'  - {item}', file=stream)

    print('', file=stream)
    print('Usage:', file=stream)
    print(f'  Logical API requests: {response.usage.total_logical_api_requests}', file=stream)
    if response.usage.embedding is not None:
        print(f'  Embedding requests: {response.usage.embedding.logical_api_requests}', file=stream)
        print(f'  Embedding tokens: {response.usage.available_embedding_tokens}', file=stream)
    if response.usage.generation is not None:
        print(f'  Generation requests: {response.usage.generation.logical_api_requests}', file=stream)
        print(f'  Generation input tokens: {response.usage.available_generation_input_tokens}', file=stream)
        print(f'  Generation output tokens: {response.usage.available_generation_output_tokens}', file=stream)
    print(f'  Usage complete: {response.usage.usage_complete}', file=stream)
    duration = response.timings.total_pipeline_seconds
    print(f'Total duration (s): {duration if duration is not None else "unavailable"}', file=stream)

    if response.diagnostics:
        print('', file=stream)
        print('Diagnostics:', file=stream)
        print(json.dumps(response.diagnostics, ensure_ascii=False, indent=2), file=stream)


def exit_code_for(response: AssistantResponse) -> int:
    if response.status in SUCCESS_STATUSES:
        return 0
    if response.status in AUTH_STATUSES:
        return 2
    return 1


def run_once(assistant: LegalAssistant, args) -> AssistantResponse:
    settings = assistant.settings
    request = AssistantRequest(
        question=args.query,
        mode=args.mode or settings.pipeline_default_mode,
        top_k=args.top_k,
        filters=_filters_from_args(args),
        allow_live=bool(args.live or settings.pipeline_default_live),
        include_diagnostics=bool(args.show_diagnostics or settings.pipeline_include_diagnostics),
    )
    if not args.json:
        print('Retrieving legal evidence...', file=sys.stderr)
        if request.allow_live:
            print('Generating grounded answer when required...', file=sys.stderr)
        else:
            print('Live inference disabled (planning / offline short-circuit only).', file=sys.stderr)
    return assistant.ask(request)


def run_interactive(assistant: LegalAssistant, args) -> int:
    settings = assistant.settings
    live = bool(args.live or settings.pipeline_default_live)
    limit = settings.pipeline_interactive_max_requests
    count = assistant.knowledge_base_count()
    print(f'{settings.app_name} v{settings.app_version}')
    print(f'Knowledge base: {count if count is not None else "unavailable"} legal records')
    print(f'Live inference: {"enabled" if live else "disabled"}')
    print('Each question is independent; follow-ups do not inherit prior context.')
    print(f'Session request limit: {limit}')
    print('Enter a legal question. Type /help for commands. Type /exit to quit.')
    print('')
    executed = 0
    while executed < limit:
        try:
            line = input('You:\n')
        except EOFError:
            print('\nEOF received; exiting.')
            return 0
        except KeyboardInterrupt:
            print('\nInterrupted; exiting.')
            return 130
        text = line.strip()
        if not text:
            print('Empty input ignored.')
            continue
        if text in {'/exit', '/quit'}:
            return 0
        if text == '/help':
            print('Commands: /help, /exit, /quit')
            print('Pass --live when starting to authorize paid inference.')
            print('Questions are processed independently (no conversation memory).')
            continue
        if not live:
            print('Live inference is disabled. Restart with --interactive --live for paid answers.')
            print('Offline short-circuits (exact missing/ambiguous) may still run.')
        try:
            response = assistant.ask(
                text,
                mode=args.mode or settings.pipeline_default_mode,
                top_k=args.top_k,
                filters=_filters_from_args(args),
                allow_live=live,
                include_diagnostics=bool(args.show_diagnostics),
            )
        except KeyboardInterrupt:
            print(
                '\nInterrupted during request. Remote calls already started may still incur charges.',
            )
            return 130
        except Exception as error:  # noqa: BLE001 - keep interactive session alive
            print(f'Recoverable failure: {type(error).__name__}: {error}')
            continue
        executed += 1
        print('')
        print('Assistant:')
        format_human(response)
        print('')
        print(f'Session questions used: {executed}/{limit}')
        print('')
    print('Interactive request limit reached; exiting.')
    return 0


def main(argv=None) -> int:
    _configure_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.interactive and not args.query:
        parser.error('Provide --query or --interactive')
    if args.interactive and args.query:
        parser.error('Use either --query or --interactive, not both')
    if args.json and args.interactive:
        parser.error('--json is not supported with --interactive')

    assistant = None
    try:
        settings = load_settings()
        assistant = LegalAssistant.create(settings)
        if args.interactive:
            return run_interactive(assistant, args)
        try:
            response = run_once(assistant, args)
        except KeyboardInterrupt:
            print(
                'Interrupted by user. Remote requests already in flight may still incur charges.',
                file=sys.stderr,
            )
            return 130
        if args.json:
            print(json.dumps(response.to_dict(), ensure_ascii=False, indent=2))
        else:
            format_human(response)
        return exit_code_for(response)
    except (ConfigurationError, StoreError, ValueError, OSError) as error:
        if args.json:
            print(json.dumps({
                'status': 'CONFIGURATION_ERROR',
                'error': {'stage': 'startup', 'code': type(error).__name__, 'message': str(error)},
            }, ensure_ascii=False, indent=2))
        else:
            print(f'FAIL: {type(error).__name__}: {error}', file=sys.stderr)
        return 1
    finally:
        if assistant is not None:
            assistant.close()


if __name__ == '__main__':
    raise SystemExit(main())
