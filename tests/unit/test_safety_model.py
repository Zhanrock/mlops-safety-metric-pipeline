"""
Unit Tests — Safety Model
===========================
Tests for DetectionResult, ModelMetrics, BaselineSafetyModel, CandidateSafetyModel.
"""

import pytest
import numpy as np

from src.models.safety_model import (
    DetectionResult,
    ModelMetrics,
    BaselineSafetyModel,
    CandidateSafetyModel,
)


class TestDetectionResult:

    def test_false_negative_detection(self):
        result = DetectionResult(
            frame_id="frame_001",
            predicted_label=0,
            confidence=0.3,
            ground_truth=1,
        )
        assert result.is_false_negative is True
        assert result.is_false_positive is False
        assert result.is_correct is False

    def test_false_positive_detection(self):
        result = DetectionResult(
            frame_id="frame_002",
            predicted_label=1,
            confidence=0.8,
            ground_truth=0,
        )
        assert result.is_false_positive is True
        assert result.is_false_negative is False
        assert result.is_correct is False

    def test_correct_positive(self):
        result = DetectionResult(
            frame_id="frame_003",
            predicted_label=1,
            confidence=0.9,
            ground_truth=1,
        )
        assert result.is_correct is True
        assert result.is_false_negative is False
        assert result.is_false_positive is False

    def test_correct_negative(self):
        result = DetectionResult(
            frame_id="frame_004",
            predicted_label=0,
            confidence=0.9,
            ground_truth=0,
        )
        assert result.is_correct is True

    def test_no_ground_truth(self):
        result = DetectionResult(
            frame_id="frame_005",
            predicted_label=1,
            confidence=0.7,
        )
        assert result.is_false_negative is False
        assert result.is_false_positive is False
        assert result.is_correct is False

    def test_to_dict(self):
        result = DetectionResult(
            frame_id="test_frame",
            predicted_label=1,
            confidence=0.85,
            ground_truth=1,
        )
        d = result.to_dict()
        assert d["frame_id"] == "test_frame"
        assert d["predicted_label"] == 1
        assert d["confidence"] == 0.85


class TestModelMetrics:

    def _make_metrics(self, tp=80, tn=70, fp=10, fn=5) -> ModelMetrics:
        m = ModelMetrics(
            model_name="TestModel",
            model_version="1.0",
            total_samples=tp + tn + fp + fn,
        )
        m.true_positives = tp
        m.true_negatives = tn
        m.false_positives = fp
        m.false_negatives = fn
        return m

    def test_accuracy(self):
        m = self._make_metrics(tp=80, tn=70, fp=10, fn=5)
        expected = (80 + 70) / 165
        assert abs(m.accuracy - expected) < 1e-6

    def test_precision(self):
        m = self._make_metrics(tp=80, fp=10)
        expected = 80 / 90
        assert abs(m.precision - expected) < 1e-6

    def test_recall(self):
        m = self._make_metrics(tp=80, fn=5)
        expected = 80 / 85
        assert abs(m.recall - expected) < 1e-6

    def test_f1_score(self):
        m = self._make_metrics(tp=80, tn=70, fp=10, fn=5)
        p = m.precision
        r = m.recall
        expected = 2 * p * r / (p + r)
        assert abs(m.f1_score - expected) < 1e-6

    def test_false_negative_rate(self):
        m = self._make_metrics(tp=80, fn=20)
        expected = 20 / 100
        assert abs(m.false_negative_rate - expected) < 1e-6

    def test_zero_division_safety(self):
        m = ModelMetrics("m", "1.0", 0)
        assert m.accuracy == 0.0
        assert m.precision == 0.0
        assert m.recall == 0.0
        assert m.f1_score == 0.0
        assert m.false_negative_rate == 0.0

    def test_to_dict_has_required_keys(self):
        m = self._make_metrics()
        d = m.to_dict()
        required = ["accuracy", "precision", "recall", "f1_score",
                    "false_negative_rate", "false_positive_rate", "model_name"]
        for key in required:
            assert key in d, f"Missing key: {key}"


class TestBaselineSafetyModel:

    def test_predict_returns_detection_result(self):
        model = BaselineSafetyModel()
        frame = np.random.randint(0, 255, (224, 224, 3), dtype=np.uint8)
        result = model.predict(frame, "test_frame_001")
        assert isinstance(result, DetectionResult)
        assert result.frame_id == "test_frame_001"
        assert result.predicted_label in (0, 1)
        assert 0.0 <= result.confidence <= 1.0

    def test_predict_deterministic(self):
        """Same input must produce same output (deterministic)."""
        model = BaselineSafetyModel()
        frame = np.ones((224, 224, 3), dtype=np.uint8) * 128
        r1 = model.predict(frame, "frame_A")
        r2 = model.predict(frame, "frame_A")
        assert r1.predicted_label == r2.predicted_label
        assert r1.confidence == r2.confidence

    def test_predict_batch(self):
        model = BaselineSafetyModel()
        frames = [
            (np.random.randint(0, 255, (224, 224, 3), dtype=np.uint8), f"frame_{i}")
            for i in range(5)
        ]
        results = model.predict_batch(frames)
        assert len(results) == 5
        for r in results:
            assert isinstance(r, DetectionResult)

    def test_model_name(self):
        model = BaselineSafetyModel()
        assert model.model_name == "BaselineSafetyModel"

    def test_model_version(self):
        model = BaselineSafetyModel()
        assert model.model_version == "1.0.0"

    def test_inference_time_recorded(self):
        model = BaselineSafetyModel()
        frame = np.zeros((224, 224, 3), dtype=np.uint8)
        result = model.predict(frame, "timing_test")
        assert result.inference_time_ms >= 0.0
