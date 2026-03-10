"""
Unit Tests — Edge Case Data Loader
====================================
Tests for EdgeCaseDataLoader: synthetic generation, filtering, streaming.
"""

import pytest
import numpy as np

from src.models.data_loader import EdgeCaseDataLoader, VideoSample, EDGE_CASE_CATEGORIES


class TestEdgeCaseDataLoader:

    def _make_loader(self, count=50) -> EdgeCaseDataLoader:
        return EdgeCaseDataLoader(use_synthetic=True, synthetic_count=count)

    def test_synthetic_samples_generated(self):
        loader = self._make_loader(count=60)
        assert loader.total_samples == 60

    def test_get_samples_returns_video_samples(self):
        loader = self._make_loader()
        samples = loader.get_samples()
        assert len(samples) > 0
        for s in samples:
            assert isinstance(s, VideoSample)

    def test_sample_has_frame_data(self):
        loader = self._make_loader(count=10)
        samples = loader.get_samples()
        for s in samples:
            assert isinstance(s.frame_data, np.ndarray)
            assert s.frame_data.ndim == 3  # H x W x C

    def test_sample_has_valid_ground_truth(self):
        loader = self._make_loader()
        samples = loader.get_samples()
        for s in samples:
            assert s.ground_truth in (0, 1)

    def test_filter_by_category(self):
        loader = self._make_loader(count=120)
        for category in EDGE_CASE_CATEGORIES:
            samples = loader.get_samples(category=category)
            for s in samples:
                assert s.category == category

    def test_limit_parameter(self):
        loader = self._make_loader(count=100)
        samples = loader.get_samples(limit=10)
        assert len(samples) == 10

    def test_streaming_samples(self):
        loader = self._make_loader(count=30)
        count = 0
        for sample in loader.stream_samples():
            assert isinstance(sample, VideoSample)
            count += 1
        assert count == 30

    def test_streaming_with_category_filter(self):
        loader = self._make_loader(count=120)
        for sample in loader.stream_samples(category="low_light"):
            assert sample.category == "low_light"

    def test_categories_property(self):
        loader = self._make_loader(count=120)
        cats = loader.categories
        # Should have multiple categories
        assert len(cats) > 1

    def test_category_distribution(self):
        loader = self._make_loader(count=120)
        dist = loader.category_distribution()
        assert isinstance(dist, dict)
        for cat, stats in dist.items():
            assert "total" in stats
            assert "positives" in stats
            assert "positive_rate" in stats
            assert 0.0 <= stats["positive_rate"] <= 1.0

    def test_deterministic_with_same_seed(self):
        """Two loaders with same config should produce same samples."""
        loader1 = self._make_loader(count=20)
        loader2 = self._make_loader(count=20)
        samples1 = loader1.get_samples()
        samples2 = loader2.get_samples()
        assert len(samples1) == len(samples2)
        for s1, s2 in zip(samples1, samples2):
            assert s1.sample_id == s2.sample_id
            assert s1.ground_truth == s2.ground_truth
