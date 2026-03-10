"""
Integration Tests — Full Pipeline End-to-End
==============================================
Tests the complete validation pipeline from model loading
through validation, Jira reporting, and report generation.
"""

import json
import os
import tempfile
import pytest
from pathlib import Path

from src.models.safety_model import BaselineSafetyModel, CandidateSafetyModel
from src.models.data_loader import EdgeCaseDataLoader
from src.reporters.jira_reporter import FalseNegativeReporter
from src.reporters.report_generator import ReportGenerator
from src.utils.config_loader import PipelineConfig
from src.validators.safety_validator import SafetyMetricValidator

INTEGRATION_CONFIG = """
pipeline:
  name: "integration-test-pipeline"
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
  project_key: "INTTEST"
  username: ""
  api_token: ""
  false_negative_issue_type: "Bug"
  false_negative_priority: "Highest"
  labels:
    - "false-negative"
  assignee: ""
reporting:
  output_dir: "{output_dir}"
  formats:
    - json
    - html
    - junit_xml
logging:
  level: "WARNING"
  file: "/tmp/integration_test.log"
"""


@pytest.fixture
def tmp_output_dir():
    with tempfile.TemporaryDirectory() as d:
        yield d


@pytest.fixture
def config(tmp_output_dir) -> PipelineConfig:
    config_content = INTEGRATION_CONFIG.replace("{output_dir}", tmp_output_dir)
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(config_content)
        path = f.name
    cfg = PipelineConfig(path)
    os.unlink(path)
    return cfg


class TestFullPipelineIntegration:

    def test_complete_pipeline_run(self, config, tmp_output_dir):
        """Full integration: validate → report FNs → generate reports."""
        baseline = BaselineSafetyModel()
        candidate = CandidateSafetyModel("nonexistent", version="integration-v1")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=100)

        # 1. Validate
        validator = SafetyMetricValidator(config)
        result = validator.validate(
            candidate_model=candidate,
            baseline_model=baseline,
            data_loader=data_loader,
            run_id="integration-001",
        )

        assert result.run_id == "integration-001"
        assert result.candidate_metrics.total_samples == 100
        assert result.baseline_metrics is not None

        # 2. Report false negatives (dry run)
        reporter = FalseNegativeReporter(config)
        tickets = reporter.report_false_negatives(
            result.false_negatives,
            result.run_id,
            candidate.model_name,
            candidate.model_version,
        )
        assert len(tickets) == len(result.false_negatives)

        # 3. Generate reports
        report_gen = ReportGenerator(output_dir=tmp_output_dir)
        paths = report_gen.generate_all(result)

        assert Path(paths["json"]).exists()
        assert Path(paths["html"]).exists()
        assert Path(paths["junit_xml"]).exists()

    def test_json_report_is_valid(self, config, tmp_output_dir):
        """JSON report must be valid JSON with required structure."""
        candidate = CandidateSafetyModel("nonexistent", version="json-test")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=50)

        validator = SafetyMetricValidator(config)
        result = validator.validate(candidate_model=candidate, data_loader=data_loader)

        report_gen = ReportGenerator(output_dir=tmp_output_dir)
        paths = report_gen.generate_all(result)

        with open(paths["json"]) as f:
            report_data = json.load(f)

        assert "run_id" in report_data
        assert "passed" in report_data
        assert "candidate_metrics" in report_data
        assert "threshold_results" in report_data
        assert "false_negative_count" in report_data

    def test_html_report_is_valid_html(self, config, tmp_output_dir):
        """HTML report must be well-formed and contain key elements."""
        candidate = CandidateSafetyModel("nonexistent", version="html-test")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=50)

        validator = SafetyMetricValidator(config)
        result = validator.validate(candidate_model=candidate, data_loader=data_loader)

        report_gen = ReportGenerator(output_dir=tmp_output_dir)
        paths = report_gen.generate_all(result)

        html_content = Path(paths["html"]).read_text()
        assert "<!DOCTYPE html>" in html_content
        assert "Safety Metric Validation Report" in html_content
        assert result.run_id in html_content

    def test_junit_xml_is_valid(self, config, tmp_output_dir):
        """JUnit XML must be parseable and contain test cases."""
        import xml.etree.ElementTree as ET

        candidate = CandidateSafetyModel("nonexistent", version="xml-test")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=50)

        validator = SafetyMetricValidator(config)
        result = validator.validate(candidate_model=candidate, data_loader=data_loader)

        report_gen = ReportGenerator(output_dir=tmp_output_dir)
        paths = report_gen.generate_all(result)

        tree = ET.parse(paths["junit_xml"])
        root = tree.getroot()
        assert root.tag == "testsuite"
        assert len(root.findall("testcase")) > 0

    def test_edge_case_breakdown_covers_all_categories(self, config, tmp_output_dir):
        """All edge case categories must appear in breakdown."""
        from src.models.data_loader import EDGE_CASE_CATEGORIES

        candidate = CandidateSafetyModel("nonexistent", version="breakdown-test")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=120)

        validator = SafetyMetricValidator(config)
        result = validator.validate(candidate_model=candidate, data_loader=data_loader)

        for category in EDGE_CASE_CATEGORIES:
            assert category in result.edge_case_breakdown, \
                f"Category '{category}' missing from breakdown"

    def test_validation_with_no_baseline(self, config):
        """Validation should work without a baseline model."""
        candidate = CandidateSafetyModel("nonexistent", version="no-baseline")
        data_loader = EdgeCaseDataLoader(use_synthetic=True, synthetic_count=50)

        validator = SafetyMetricValidator(config)
        result = validator.validate(
            candidate_model=candidate,
            baseline_model=None,
            data_loader=data_loader,
        )

        assert result.baseline_metrics is None
        assert result.candidate_metrics is not None
        assert isinstance(result.passed, bool)
