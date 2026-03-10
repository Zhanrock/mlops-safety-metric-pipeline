"""
Unit Tests — Safety Metric Validator
========================================
Tests for ThresholdValidator and SafetyMetricValidator.
"""

import pytest
import tempfile
import os

from src.models.safety_model import ModelMetrics
from src.validators.safety_validator import ThresholdValidator, SafetyMetricValidator
from src.models.safety_model import BaselineSafetyModel, CandidateSafetyModel
from src.utils.config_loader import PipelineConfig

MINIMAL_CONFIG = """
pipeline:
  name: "test"
  version: "1.0.0"
model:
  baseline_path: ""
  candidate_path: ""
thresholds:
  min_accuracy: 0.85
  max_false_negative_rate: 0.10
  max_false_positive_rate: 0.20
  min_f1_score: 0.80
  min_precision: 0.80
  min_recall: 0.85
  regression_tolerance: 0.05
edge_cases:
  data_path: "tests/fixtures/"
  metadata_path: "tests/fixtures/edge_case_metadata.json"
jira:
  server_url: ""
  project_key: "TEST"
  username: ""
  api_token: ""
reporting:
  output_dir: "/tmp/test_reports/"
logging:
  level: "WARNING"
  file: "/tmp/test_pipeline.log"
"""


def make_config() -> PipelineConfig:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(MINIMAL_CONFIG)
        path = f.name
    config = PipelineConfig(path)
    os.unlink(path)
    return config


def make_metrics(accuracy=0.95, tp=80, tn=70, fp=5, fn=2) -> ModelMetrics:
    m = ModelMetrics("TestModel", "1.0", tp + tn + fp + fn)
    m.true_positives = tp
    m.true_negatives = tn
    m.false_positives = fp
    m.false_negatives = fn
    return m


class TestThresholdValidator:

    def setup_method(self):
        self.thresholds = {
            "min_accuracy": 0.85,
            "max_false_negative_rate": 0.10,
            "max_false_positive_rate": 0.20,
            "min_f1_score": 0.80,
            "min_precision": 0.80,
            "min_recall": 0.85,
        }
        self.validator = ThresholdValidator(self.thresholds)

    def test_passing_metrics(self):
        metrics = make_metrics(tp=90, tn=90, fp=5, fn=1)
        passed, results = self.validator.validate_all(metrics)
        assert passed is True

    def test_failing_accuracy(self):
        # Low accuracy: many FP and FN
        metrics = make_metrics(tp=50, tn=50, fp=30, fn=20)
        passed, results = self.validator.validate_all(metrics)
        # Should fail some checks
        assert "accuracy" in results

    def test_threshold_result_structure(self):
        metrics = make_metrics()
        _, results = self.validator.validate_all(metrics)
        for key, val in results.items():
            assert "passed" in val
            assert "message" in val

    def test_regression_no_regression(self):
        candidate = make_metrics(tp=85, tn=85, fp=5, fn=2)
        baseline = make_metrics(tp=80, tn=80, fp=5, fn=3)
        results = self.validator.validate_regression(candidate, baseline, tolerance=0.05)
        assert all(r["passed"] for r in results.values())

    def test_regression_detects_regression(self):
        candidate = make_metrics(tp=50, tn=50, fp=30, fn=20)  # Much worse
        baseline = make_metrics(tp=90, tn=90, fp=3, fn=1)    # Strong baseline
        results = self.validator.validate_regression(candidate, baseline, tolerance=0.02)
        assert any(not r["passed"] for r in results.values())


class TestSafetyMetricValidator:

    def test_full_validation_run(self):
        """End-to-end: validator runs and returns a ValidationResult."""
        config = make_config()
        validator = SafetyMetricValidator(config)
        baseline = BaselineSafetyModel()
        candidate = CandidateSafetyModel(model_path="nonexistent", version="test-v1")

        result = validator.validate(
            candidate_model=candidate,
            baseline_model=baseline,
            run_id="unit-test-001",
        )

        assert result.run_id == "unit-test-001"
        assert isinstance(result.passed, bool)
        assert result.candidate_metrics is not None
        assert result.baseline_metrics is not None
        assert isinstance(result.threshold_results, dict)
        assert isinstance(result.false_negatives, list)

    def test_result_has_edge_case_breakdown(self):
        config = make_config()
        validator = SafetyMetricValidator(config)
        candidate = CandidateSafetyModel(model_path="nonexistent", version="test-v2")

        result = validator.validate(candidate_model=candidate)
        assert len(result.edge_case_breakdown) > 0

    def test_false_negatives_are_detection_results(self):
        config = make_config()
        validator = SafetyMetricValidator(config)
        candidate = CandidateSafetyModel(model_path="nonexistent", version="test-v3")

        result = validator.validate(candidate_model=candidate)
        for fn in result.false_negatives:
            assert fn.is_false_negative is True

    def test_result_to_dict(self):
        config = make_config()
        validator = SafetyMetricValidator(config)
        candidate = CandidateSafetyModel(model_path="nonexistent", version="test-v4")

        result = validator.validate(candidate_model=candidate)
        d = result.to_dict()
        required_keys = ["run_id", "passed", "candidate_metrics",
                         "threshold_results", "false_negative_count"]
        for key in required_keys:
            assert key in d, f"Missing key in result dict: {key}"

    def test_duration_recorded(self):
        config = make_config()
        validator = SafetyMetricValidator(config)
        candidate = CandidateSafetyModel(model_path="nonexistent", version="test-v5")

        result = validator.validate(candidate_model=candidate)
        assert result.duration_seconds > 0
