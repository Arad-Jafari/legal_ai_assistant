"""Offline benchmark never bypasses authorization or certifies blocked cases."""
import unittest
from unittest.mock import patch
from scripts.benchmark_presentation import benchmark


class PresentationBenchmarkTests(unittest.TestCase):
    def test_paid_topic_query_is_reported_as_blocked_not_passed(self):
        with patch('socket.socket.connect', side_effect=AssertionError('No network')):
            rows = benchmark({'questions': [{'id': 'case', 'subject': 'civil',
                                              'question': 'شرایط مطالبه مهریه چیست؟'}]})
        self.assertEqual(rows[0]['execution'], 'BLOCKED_PAID_EMBEDDING')
        self.assertEqual(rows[0]['classification'], 'PARTIAL')
        self.assertIsNone(rows[0]['retrieved_sources'])
        self.assertEqual(rows[0]['citation_validity'], 'NOT_EXECUTED')
