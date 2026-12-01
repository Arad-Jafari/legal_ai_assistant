"""Response parser validation tests."""
import json
import unittest
from ai.response_parser import parse_model_answer


def _payload(**overrides):
    base = {
        'answer_status': 'answered',
        'answer': 'پاسخ [S1]',
        'cited_source_ids': ['S1'],
        'limitations': [],
        'clarification_question': None,
    }
    base.update(overrides)
    return json.dumps(base, ensure_ascii=False)


class ResponseParserTests(unittest.TestCase):
    def test_valid_and_fence(self):
        payload = '''```json
{"answer_status":"answered","answer":"پاسخ [S1]","cited_source_ids":["S1"],"limitations":["a"],"clarification_question":null}
```'''
        parsed = parse_model_answer(payload)
        self.assertEqual(parsed.answer_status, 'answered')
        self.assertEqual(parsed.cited_source_ids, ['S1'])

    def test_clarification_null_and_empty_answer_normalization(self):
        parsed = parse_model_answer(_payload(
            answer_status='clarification_required',
            answer=None,
            cited_source_ids=[],
            clarification_question='کدام قانون؟',
        ))
        self.assertIsNone(parsed.answer)
        self.assertEqual(parsed.clarification_question, 'کدام قانون؟')

        normalized = parse_model_answer(_payload(
            answer_status='clarification_required',
            answer='',
            cited_source_ids=[],
            clarification_question='کدام قانون؟',
        ))
        self.assertIsNone(normalized.answer)

        insufficient = parse_model_answer(_payload(
            answer_status='insufficient_evidence',
            answer='',
            cited_source_ids=[],
            clarification_question=None,
        ))
        self.assertIsNone(insufficient.answer)

    def test_answered_and_partial_reject_empty_answer(self):
        with self.assertRaises(ValueError):
            parse_model_answer(_payload(answer_status='answered', answer=''))
        with self.assertRaises(ValueError):
            parse_model_answer(_payload(answer_status='partial_evidence', answer=''))
        with self.assertRaises(ValueError):
            parse_model_answer(_payload(answer_status='answered', answer=None))

    def test_missing_clarification_rejected(self):
        with self.assertRaises(ValueError):
            parse_model_answer(_payload(
                answer_status='clarification_required',
                answer=None,
                cited_source_ids=[],
                clarification_question=None,
            ))

    def test_clarification_rejects_nonnull_answer(self):
        with self.assertRaises(ValueError):
            parse_model_answer(_payload(
                answer_status='clarification_required',
                answer='متن توضیحی',
                cited_source_ids=[],
                clarification_question='کدام قانون؟',
            ))

    def test_invalid_cases(self):
        with self.assertRaises(ValueError):
            parse_model_answer('not-json')
        with self.assertRaises(ValueError):
            parse_model_answer(
                '{"answer_status":"nope","answer":"x","cited_source_ids":[],'
                '"limitations":[],"clarification_question":null}'
            )
        with self.assertRaises(ValueError):
            parse_model_answer(_payload(answer_status='answered', answer=None))
        with self.assertRaises(ValueError):
            parse_model_answer(
                '{"answer_status":"answered","answer":"x","cited_source_ids":["S1"],'
                '"limitations":[],"clarification_question":"why?","extra":1}'
            )
