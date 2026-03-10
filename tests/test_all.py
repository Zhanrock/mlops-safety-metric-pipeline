"""
Unit Tests — Complete Test Suite (unittest)
=============================================
All tests using Python's built-in unittest framework.
Covers: ConfigLoader, SafetyModel, DataLoader, Validator, JiraReporter, Reports
"""

import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

# Ensure project root on path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.utils.config_loader import PipelineConfig, ConfigurationError
from src.models.safety_model import (
    DetectionResult,
    ModelMetrics,
    BaselineSafetyModel,
    CandidateSafetyModel,
)
from src.models.data_loader import EdgeCaseDataLoader, VideoSample, EDGE_CASE_CATEGORIES
from src.validators.safety_validator import ThresholdValidator, SafetyMetricValidator
from src.reporters.jira_reporter import FalseNegativeReporter, JiraClient, JiraTicket
from src.reporters.report_generator import ReportGenerator

# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

MINIMAL_CONFIG_YAML = """
pipeline:
  name: "test-pipeline"
  version: "1.0.0"
  environment: "test"
model:
  baseline_path: ""
  candidate_path: ""
thresholds:
  min_accuracy: 0.50
  max_false_negative_rate: 0.50
  max_false_positive_rate: 0.60
  min_f1_score: 0.40
  min_precision: 0.40
  min_recall: 0.40
  regression_tolerance: 0.10
edge_cases:
  data_path: "tests/fixtures/"
  metadata_path: "tests/fixtures/nonexistent.json"
jira:
  server_url: ""
  project_key: "TEST"
  username: ""
  api_token: ""
  false_negative_issue_type: "Bug"
  false_negative_priority: "Highest"
  labels:
    - "false-negative"
    - "safety-critical"
  assignee: ""
reporting:
  output_dir: "/tmp/test_reports/"
logging:
  level: "WARNING"
  file: "/tmp/test_pipeline.log"
"""


def make_config() -> PipelineConfig:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(MINIMAL_CONFIG_YAML)
        path = f.name
    cfg = PipelineConfig(path)
    os.unlink(path)
    return cfg


def make_metrics(tp=80, tn=70, fp=5, fn=2) -> ModelMetrics:
    m = ModelMetrics("TestModel", "1.0", tp + tn + fp + fn)
    m.true_positives = tp
    m.true_negatives = tn
    m.false_positives = fp
    m.false_negatives = fn
    return m


def make_false_negative(frame_id: str = "frame_001", category: str = "low_light") -> DetectionResult:
    return DetectionResult(
        frame_id=frame_id,
        predicted_label=0,
        confidence=0.3,
        ground_truth=1,
        metadata={"category": category, "video_path": f"/evidence/{frame_id}.mp4"},
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. Configuration Loader Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestPipelineConfig(unittest.TestCase):

    def test_load_valid_config(self):
        config = make_config()
        self.assertEqual(config.get("pipeline.name"), "test-pipeline")

    def test_dot_notation_access(self):
        config = make_config()
        self.assertEqual(config.get("thresholds.min_accuracy"), 0.50)

    def test_missing_key_returns_default(self):
        config = make_config()
        self.assertEqual(config.get("nonexistent.key", default=42), 42)

    def test_env_var_substitution(self):
        os.environ["TEST_MY_VAR"] = "hello_jira"
        yaml_content = "jira:\n  server_url: \"${TEST_MY_VAR}\"\n"
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(yaml_content)
            path = f.name
        config = PipelineConfig(path)
        self.assertEqual(config.get("jira.server_url"), "hello_jira")
        os.unlink(path)
        del os.environ["TEST_MY_VAR"]

    def test_missing_env_var_empty_string(self):
        os.environ.pop("TEST_UNDEFINED_VAR_XYZ", None)
        yaml_content = "jira:\n  url: \"${TEST_UNDEFINED_VAR_XYZ}\"\n"
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write(yaml_content)
            path = f.name
        config = PipelineConfig(path)
        self.assertEqual(config.get("jira.url"), "")
        os.unlink(path)

    def test_file_not_found_raises(self):
        with self.assertRaises(ConfigurationError):
            PipelineConfig("/nonexistent/path/config.yaml")

    def test_get_section_returns_dict(self):
        config = make_config()
        thresholds = config.get_section("thresholds")
        self.assertIsInstance(thresholds, dict)
        self.assertIn("min_accuracy", thresholds)

    def test_thresholds_property(self):
        config = make_config()
        self.assertEqual(config.thresholds["min_accuracy"], 0.50)

    def test_invalid_yaml_raises(self):
        with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
            f.write("invalid: yaml: {{{")
            path = f.name
        with self.assertRaises(ConfigurationError):
            PipelineConfig(path)
        os.unlink(path)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Detection Result Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestDetectionResult(unittest.TestCase):

    def test_false_negative(self):
        r = DetectionResult("f001", predicted_label=0, confidence=0.3, ground_truth=1)
        self.assertTrue(r.is_false_negative)
        self.assertFalse(r.is_false_positive)
        self.assertFalse(r.is_correct)

    def test_false_positive(self):
        r = DetectionResult("f002", predicted_label=1, confidence=0.8, ground_truth=0)
        self.assertTrue(r.is_false_positive)
        self.assertFalse(r.is_false_negative)
        self.assertFalse(r.is_correct)

    def test_true_positive(self):
        r = DetectionResult("f003", predicted_label=1, confidence=0.9, ground_truth=1)
        self.assertTrue(r.is_correct)
        self.assertFalse(r.is_false_negative)
        self.assertFalse(r.is_false_positive)

    def test_true_negative(self):
        r = DetectionResult("f004", predicted_label=0, confidence=0.9, ground_truth=0)
        self.assertTrue(r.is_correct)

    def test_no_ground_truth(self):
        r = DetectionResult("f005", predicted_label=1, confidence=0.7)
        self.assertFalse(r.is_false_negative)
        self.assertFalse(r.is_false_positive)

    def test_to_dict_keys(self):
        r = DetectionResult("test", 1, 0.85, ground_truth=1)
        d = r.to_dict()
        self.assertIn("frame_id", d)
        self.assertIn("predicted_label", d)
        self.assertIn("confidence", d)


# ─────────────────────────────────────────────────────────────────────────────
# 3. Model Metrics Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestModelMetrics(unittest.TestCase):

    def test_accuracy(self):
        m = make_metrics(tp=80, tn=70, fp=10, fn=5)
        expected = 150 / 165
        self.assertAlmostEqual(m.accuracy, expected, places=6)

    def test_precision(self):
        m = make_metrics(tp=80, fp=10)
        self.assertAlmostEqual(m.precision, 80/90, places=6)

    def test_recall(self):
        m = make_metrics(tp=80, fn=5)
        self.assertAlmostEqual(m.recall, 80/85, places=6)

    def test_false_negative_rate(self):
        m = make_metrics(tp=80, fn=20)
        self.assertAlmostEqual(m.false_negative_rate, 20/100, places=6)

    def test_zero_division_safety(self):
        m = ModelMetrics("m", "1.0", 0)
        self.assertEqual(m.accuracy, 0.0)
        self.assertEqual(m.precision, 0.0)
        self.assertEqual(m.recall, 0.0)
        self.assertEqual(m.f1_score, 0.0)

    def test_to_dict_keys(self):
        m = make_metrics()
        d = m.to_dict()
        for key in ["accuracy", "precision", "recall", "f1_score",
                    "false_negative_rate", "false_positive_rate", "model_name"]:
            self.assertIn(key, d)


# ─────────────────────────────────────────────────────────────────────────────
# 4. Baseline Model Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestBaselineSafetyModel(unittest.TestCase):

    def setUp(self):
        self.model = BaselineSafetyModel()

    def test_predict_returns_detection_result(self):
        frame = np.random.randint(0, 255, (224, 224, 3), dtype=np.uint8)
        result = self.model.predict(frame, "test_frame_001")
        self.assertIsInstance(result, DetectionResult)
        self.assertEqual(result.frame_id, "test_frame_001")
        self.assertIn(result.predicted_label, [0, 1])
        self.assertGreaterEqual(result.confidence, 0.0)
        self.assertLessEqual(result.confidence, 1.0)

    def test_predict_deterministic(self):
        frame = np.ones((224, 224, 3), dtype=np.uint8) * 128
        r1 = self.model.predict(frame, "frame_A")
        r2 = self.model.predict(frame, "frame_A")
        self.assertEqual(r1.predicted_label, r2.predicted_label)
        self.assertEqual(r1.confidence, r2.confidence)

    def test_predict_batch(self):
        frames = [
            (np.random.randint(0, 255, (224, 224, 3), dtype=np.uint8), f"frame_{i}")
            for i in range(5)
        ]
        results = self.model.predict_batch(frames)
        self.assertEqual(len(results), 5)
        for r in results:
            self.assertIsInstance(r, DetectionResult)

    def test_model_name(self):
        self.assertEqual(self.model.model_name, "BaselineSafetyModel")

    def test_model_version(self):
        self.assertEqual(self.model.model_version, "1.0.0")

    def test_inference_time_recorded(self):
        frame = np.zeros((224, 224, 3), dtype=np.uint8)
        result = self.model.predict(frame, "timing_test")
        self.assertGreaterEqual(result.inference_time_ms, 0.0)


# ─────────────────────────────────────────────────────────────────────────────
# 5. Data Loader Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestEdgeCaseDataLoader(unittest.TestCase):

    def setUp(self):
        self.loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=60)

    def test_total_samples(self):
        self.assertEqual(self.loader.total_samples, 60)

    def test_get_samples_returns_video_samples(self):
        samples = self.loader.get_samples()
        self.assertGreater(len(samples), 0)
        for s in samples:
            self.assertIsInstance(s, VideoSample)

    def test_sample_frame_data_is_ndarray(self):
        samples = self.loader.get_samples()
        for s in samples[:5]:
            self.assertIsInstance(s.frame_data, np.ndarray)
            self.assertEqual(s.frame_data.ndim, 3)

    def test_ground_truth_binary(self):
        samples = self.loader.get_samples()
        for s in samples:
            self.assertIn(s.ground_truth, [0, 1])

    def test_filter_by_category(self):
        for category in EDGE_CASE_CATEGORIES:
            samples = self.loader.get_samples(category=category)
            for s in samples:
                self.assertEqual(s.category, category)

    def test_limit_parameter(self):
        samples = self.loader.get_samples(limit=10)
        self.assertEqual(len(samples), 10)

    def test_streaming(self):
        count = sum(1 for _ in self.loader.stream_samples())
        self.assertEqual(count, 60)

    def test_category_distribution(self):
        dist = self.loader.category_distribution()
        self.assertIsInstance(dist, dict)
        for cat, stats in dist.items():
            self.assertIn("total", stats)
            self.assertIn("positive_rate", stats)
            self.assertGreaterEqual(stats["positive_rate"], 0.0)
            self.assertLessEqual(stats["positive_rate"], 1.0)

    def test_deterministic(self):
        loader1 = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=20)
        loader2 = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=20)
        s1 = loader1.get_samples()
        s2 = loader2.get_samples()
        for a, b in zip(s1, s2):
            self.assertEqual(a.sample_id, b.sample_id)
            self.assertEqual(a.ground_truth, b.ground_truth)


# ─────────────────────────────────────────────────────────────────────────────
# 6. Threshold Validator Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestThresholdValidator(unittest.TestCase):

    def setUp(self):
        self.thresholds = {
            "min_accuracy": 0.60,
            "max_false_negative_rate": 0.40,
            "max_false_positive_rate": 0.50,
            "min_f1_score": 0.50,
            "min_precision": 0.50,
            "min_recall": 0.50,
        }
        self.validator = ThresholdValidator(self.thresholds)

    def test_passing_metrics(self):
        m = make_metrics(tp=90, tn=90, fp=5, fn=1)
        passed, results = self.validator.validate_all(m)
        self.assertTrue(passed)

    def test_threshold_result_structure(self):
        m = make_metrics()
        _, results = self.validator.validate_all(m)
        for key, val in results.items():
            self.assertIn("passed", val)
            self.assertIn("message", val)

    def test_regression_no_regression(self):
        candidate = make_metrics(tp=85, tn=85, fp=5, fn=2)
        baseline = make_metrics(tp=80, tn=80, fp=5, fn=3)
        results = self.validator.validate_regression(candidate, baseline, tolerance=0.10)
        for r in results.values():
            self.assertTrue(r["passed"])

    def test_regression_detects_big_drop(self):
        candidate = make_metrics(tp=30, tn=30, fp=40, fn=30)
        baseline = make_metrics(tp=90, tn=90, fp=3, fn=1)
        results = self.validator.validate_regression(candidate, baseline, tolerance=0.02)
        any_failed = any(not r["passed"] for r in results.values())
        self.assertTrue(any_failed)


# ─────────────────────────────────────────────────────────────────────────────
# 7. Safety Metric Validator Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestSafetyMetricValidator(unittest.TestCase):

    def setUp(self):
        self.config = make_config()
        self.validator = SafetyMetricValidator(self.config)

    def test_full_validation_run(self):
        candidate = CandidateSafetyModel("nonexistent", version="test-v1")
        baseline = BaselineSafetyModel()
        result = self.validator.validate(
            candidate_model=candidate,
            baseline_model=baseline,
            run_id="unit-test-001",
        )
        self.assertEqual(result.run_id, "unit-test-001")
        self.assertIsInstance(result.passed, bool)
        self.assertIsNotNone(result.candidate_metrics)
        self.assertIsNotNone(result.baseline_metrics)

    def test_false_negatives_correct(self):
        candidate = CandidateSafetyModel("nonexistent", version="fn-test")
        result = self.validator.validate(candidate_model=candidate)
        for fn in result.false_negatives:
            self.assertTrue(fn.is_false_negative)

    def test_edge_case_breakdown_populated(self):
        candidate = CandidateSafetyModel("nonexistent", version="breakdown")
        result = self.validator.validate(candidate_model=candidate)
        self.assertGreater(len(result.edge_case_breakdown), 0)

    def test_result_to_dict_complete(self):
        candidate = CandidateSafetyModel("nonexistent", version="dict-test")
        result = self.validator.validate(candidate_model=candidate)
        d = result.to_dict()
        for key in ["run_id", "passed", "candidate_metrics",
                    "threshold_results", "false_negative_count"]:
            self.assertIn(key, d)

    def test_duration_positive(self):
        candidate = CandidateSafetyModel("nonexistent", version="timing")
        result = self.validator.validate(candidate_model=candidate)
        self.assertGreater(result.duration_seconds, 0)

    def test_no_baseline_works(self):
        candidate = CandidateSafetyModel("nonexistent", version="no-bl")
        result = self.validator.validate(candidate_model=candidate, baseline_model=None)
        self.assertIsNone(result.baseline_metrics)
        self.assertIsInstance(result.passed, bool)


# ─────────────────────────────────────────────────────────────────────────────
# 8. Jira Reporter Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestJiraClientDryRun(unittest.TestCase):

    def test_dry_run_returns_ticket(self):
        client = JiraClient("", "", "", dry_run=True)
        payload = {"fields": {"summary": "Test FN", "project": {"key": "TEST"}}}
        ticket = client.create_issue(payload)
        self.assertIsInstance(ticket, JiraTicket)
        self.assertEqual(ticket.status, "dry_run")
        self.assertTrue(ticket.issue_key.startswith("DRY-"))

    def test_dry_run_has_url(self):
        client = JiraClient("", "", "", dry_run=True)
        payload = {"fields": {"summary": "Test", "project": {"key": "X"}}}
        ticket = client.create_issue(payload)
        self.assertIn("dry-run", ticket.url)


class TestFalseNegativeReporter(unittest.TestCase):

    def setUp(self):
        self.config = make_config()
        self.reporter = FalseNegativeReporter(self.config)

    def test_empty_list_returns_empty(self):
        tickets = self.reporter.report_false_negatives([], "run-001", "M", "1.0")
        self.assertEqual(tickets, [])

    def test_creates_one_ticket_per_fn(self):
        fns = [
            make_false_negative("f001", "low_light"),
            make_false_negative("f002", "occlusion"),
            make_false_negative("f003", "motion_blur"),
        ]
        tickets = self.reporter.report_false_negatives(fns, "run-abc", "TestModel", "2.0")
        self.assertEqual(len(tickets), 3)

    def test_ticket_summary_contains_frame_id(self):
        fns = [make_false_negative("special_frame_xyz")]
        tickets = self.reporter.report_false_negatives(fns, "run-001", "M", "1.0")
        self.assertIn("special_frame_xyz", tickets[0].summary)

    def test_description_contains_forensic_info(self):
        fn = make_false_negative("frame_forensic", "weather_conditions")
        payload = self.reporter._build_issue_payload(fn, "run-002", "SafetyNet", "3.1")
        desc = payload["fields"]["description"]["content"][0]["content"][0]["text"]
        self.assertIn("frame_forensic", desc)
        self.assertIn("weather_conditions", desc)
        self.assertIn("SafetyNet", desc)
        self.assertIn("CRITICAL", desc)


# ─────────────────────────────────────────────────────────────────────────────
# 9. Report Generator Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestReportGenerator(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.gen = ReportGenerator(output_dir=self.tmpdir)
        self.config = make_config()
        self.validator = SafetyMetricValidator(self.config)
        self.candidate = CandidateSafetyModel("nonexistent", version="report-test")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=50)
        self.result = self.validator.validate(
            candidate_model=self.candidate,
            data_loader=data_loader,
            run_id="report-test-001",
        )

    def test_json_report_created(self):
        path = self.gen.generate_json(self.result)
        self.assertTrue(Path(path).exists())

    def test_json_report_valid(self):
        path = self.gen.generate_json(self.result)
        with open(path) as f:
            data = json.load(f)
        self.assertIn("run_id", data)
        self.assertIn("passed", data)
        self.assertIn("candidate_metrics", data)

    def test_html_report_created(self):
        path = self.gen.generate_html(self.result)
        self.assertTrue(Path(path).exists())

    def test_html_contains_doctype(self):
        path = self.gen.generate_html(self.result)
        html = Path(path).read_text()
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("Safety Metric Validation Report", html)
        self.assertIn("report-test-001", html)

    def test_junit_xml_created(self):
        path = self.gen.generate_junit_xml(self.result)
        self.assertTrue(Path(path).exists())

    def test_junit_xml_parseable(self):
        path = self.gen.generate_junit_xml(self.result)
        tree = ET.parse(path)
        root = tree.getroot()
        self.assertEqual(root.tag, "testsuite")
        self.assertGreater(len(root.findall("testcase")), 0)

    def test_generate_all_returns_all_formats(self):
        paths = self.gen.generate_all(self.result)
        for fmt in ["json", "html", "junit_xml"]:
            self.assertIn(fmt, paths)
            self.assertTrue(Path(paths[fmt]).exists())


# ─────────────────────────────────────────────────────────────────────────────
# 10. Integration Test — Full Pipeline
# ─────────────────────────────────────────────────────────────────────────────

class TestFullPipelineIntegration(unittest.TestCase):

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.config = make_config()

    def test_complete_pipeline_produces_valid_results(self):
        baseline = BaselineSafetyModel()
        candidate = CandidateSafetyModel("nonexistent", version="integration-v1")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=120)

        validator = SafetyMetricValidator(self.config)
        result = validator.validate(
            candidate_model=candidate,
            baseline_model=baseline,
            data_loader=data_loader,
            run_id="integration-001",
        )

        # Validate result
        self.assertEqual(result.run_id, "integration-001")
        self.assertEqual(result.candidate_metrics.total_samples, 120)
        self.assertIsNotNone(result.baseline_metrics)

        # Validate false negatives are correctly flagged
        for fn in result.false_negatives:
            self.assertEqual(fn.ground_truth, 1)
            self.assertEqual(fn.predicted_label, 0)

        # Validate reports
        gen = ReportGenerator(output_dir=self.tmpdir)
        paths = gen.generate_all(result)
        for fmt in ["json", "html", "junit_xml"]:
            self.assertTrue(Path(paths[fmt]).exists(), f"Missing report: {fmt}")

    def test_all_edge_case_categories_covered(self):
        candidate = CandidateSafetyModel("nonexistent", version="coverage")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=120)
        validator = SafetyMetricValidator(self.config)
        result = validator.validate(candidate_model=candidate, data_loader=data_loader)

        for category in EDGE_CASE_CATEGORIES:
            self.assertIn(category, result.edge_case_breakdown,
                          f"Category '{category}' missing from breakdown")

    def test_jira_reporting_dry_run(self):
        candidate = CandidateSafetyModel("nonexistent", version="jira-test")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=50)
        validator = SafetyMetricValidator(self.config)
        result = validator.validate(candidate_model=candidate, data_loader=data_loader)

        reporter = FalseNegativeReporter(self.config)
        tickets = reporter.report_false_negatives(
            result.false_negatives, result.run_id,
            candidate.model_name, candidate.model_version
        )
        self.assertEqual(len(tickets), len(result.false_negatives))
        for ticket in tickets:
            self.assertEqual(ticket.status, "dry_run")


if __name__ == "__main__":
    unittest.main(verbosity=2)
