"""Offline DeepSeek compatibility: shared transport, parser and citation policy."""
from dataclasses import replace
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch
from config import Settings, load_settings
from ai.api_client import APIClient, ProviderError
from ai.llm_client import LLMClient
from ai.generator import LegalGenerator
from ai.generation_types import GenerationRequest
from tests.test_phase1_generation_reliability import _context

MODEL = 'gapgpt-deepseek-v4.1-flash'


class DeepSeekTests(unittest.TestCase):
    def test_hosted_alias_keeps_json_citations_and_truncation_strict(self):
        settings = Settings(api_key='', llm_model=MODEL)
        api = Mock()
        generator = LegalGenerator(settings, LLMClient(settings, api))
        for marker, finish, expected in (
            ('[S1]', 'stop', 'ANSWERED'),
            ('[S999]', 'stop', 'INVALID_CITATIONS'),
            ('[S1]', 'length', 'INCOMPLETE_GENERATION'),
        ):
            payload = dict(answer_status='answered', answer='پاسخ مستند ' + marker,
                           cited_source_ids=[marker[1:-1]], limitations=[], clarification_question=None)
            api.chat_completions.return_value = NS(model='deepseek-ai/DeepSeek-V4.1-Flash', usage=None,
                choices=[NS(finish_reason=finish, message=NS(content=json.dumps(payload)))])
            result = generator.generate(GenerationRequest(question='پرسش', context=_context(multi=True),
                evidence_status='CANDIDATE_EVIDENCE_AVAILABLE', allow_generation=True))
            self.assertEqual(result.status, expected)

    def test_selection_and_default(self):
        self.assertEqual(Settings(api_key='').llm_model, 'qwen3.6-35b-a3b')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / '.env'
            path.write_text('LLM_MODEL=' + MODEL, encoding='utf-8')
            with patch.dict(os.environ, {}, clear=True):
                settings = load_settings(path)
        self.assertEqual(settings.llm_model, MODEL)
        self.assertEqual(settings.embedding_model, 'gemini-embedding-001')
        self.assertEqual(settings.dimensions, 3072)
        with self.assertRaises(ValueError):
            replace(settings, llm_model='unknown')

    def test_transport_json_citations_and_failures(self):
        settings = Settings(api_key='', llm_model=MODEL)
        sdk = Mock()
        generator = LegalGenerator(settings, LLMClient(settings, APIClient(settings, sdk)))
        for marker, ids, finish, expected in (
            ('[S1]', ['S1'], 'stop', 'ANSWERED'),
            ('[S1]', [], 'stop', 'INVALID_CITATIONS'),
            ('[S999]', ['S999'], 'stop', 'INVALID_CITATIONS'),
            ('[S1]', ['S2'], 'stop', 'INVALID_CITATIONS'),
            ('[S1]', ['S1'], 'length', 'INCOMPLETE_GENERATION'),
        ):
            payload = dict(answer_status='answered', answer='پاسخ مستند ' + marker,
                           cited_source_ids=ids, limitations=[], clarification_question=None)
            sdk.chat.completions.create.return_value = NS(model=MODEL, usage=None,
                choices=[NS(finish_reason=finish, message=NS(content=json.dumps(payload)))])
            result = generator.generate(GenerationRequest(question='پرسش', context=_context(multi=True),
                evidence_status='CANDIDATE_EVIDENCE_AVAILABLE', allow_generation=True))
            self.assertEqual(result.status, expected)
            kwargs = sdk.chat.completions.create.call_args.kwargs
            self.assertEqual(kwargs['model'], MODEL)
            self.assertEqual(kwargs['max_tokens'], 4096)
            self.assertEqual(kwargs['response_format'], {'type': 'json_object'})
            self.assertEqual(set(kwargs), {'model','messages','temperature','top_p','max_tokens','response_format'})

    def test_empty_invalid_json_and_wrong_model(self):
        settings = Settings(api_key='', llm_model=MODEL)
        api = Mock()
        generator = LegalGenerator(settings, LLMClient(settings, api))
        for model, content, expected in ((MODEL, '', 'PROVIDER_ERROR'),
                                         (MODEL, '{invalid', 'INVALID_RESPONSE'),
                                         ('other', '{}', 'PROVIDER_ERROR')):
            api.chat_completions.return_value = NS(model=model, usage=None,
                choices=[NS(finish_reason='stop', message=NS(content=content))])
            result = generator.generate(GenerationRequest(question='پرسش', context=_context(),
                evidence_status='CANDIDATE_EVIDENCE_AVAILABLE', allow_generation=True))
            self.assertEqual(result.status, expected)

    def test_evaluation_config_matches_settings_and_is_disabled(self):
        from config import ROOT
        spec = json.loads((ROOT / 'evaluation/deepseek_comparison.json').read_text(encoding='utf-8'))
        for name in (spec['baseline_model'], spec['candidate_model']):
            settings = Settings(api_key='', llm_model=name)
            self.assertEqual(settings.llm_max_output_tokens, spec['generation']['max_tokens'])
            self.assertEqual(settings.llm_timeout, spec['generation']['timeout_seconds'])
            self.assertEqual(settings.llm_max_retries, spec['generation']['max_retries'])
        self.assertFalse(spec['execution']['enabled'])
        self.assertIsNone(spec['execution']['authorized_spend_usd'])
