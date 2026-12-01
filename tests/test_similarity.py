"""Offline cosine similarity edge cases."""
import unittest
from rag.similarity import cosine_similarity, validate_vector


class SimilarityTests(unittest.TestCase):
    def test_identical(self):
        self.assertAlmostEqual(cosine_similarity([1, 2], [1, 2]), 1)

    def test_orthogonal(self):
        self.assertEqual(cosine_similarity([1, 0], [0, 1]), 0)

    def test_opposite(self):
        self.assertEqual(cosine_similarity([1, 0], [-1, 0]), -1)

    def test_large_finite(self):
        self.assertAlmostEqual(cosine_similarity([1e308, 1e308], [1e308, 1e308]), 1)

    def test_invalid_vectors(self):
        for vector in ([], [0, 0], [float('nan')], [float('inf')], ['x'], [True]):
            with self.subTest(vector=vector), self.assertRaises(ValueError):
                validate_vector(vector)

    def test_dimension_mismatch(self):
        with self.assertRaises(ValueError):
            cosine_similarity([1, 0], [1])
