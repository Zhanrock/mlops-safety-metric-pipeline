"""
Unit Tests — Jira Reporter (False Negative Reporting)
=======================================================
Tests Jira ticket construction and dry-run mode.
"""

import os
import pytest
import tempfile

from src.models.safety_model import DetectionResult
from src.reporters.jira_reporter import (
    FalseNegativeReporter,
    JiraClient,
    JiraTicket,
)
from src.utils.config_loader import PipelineConfig

JIRA_CONFIG = """
pipeline:
  name: test
  version: 1.0.0
model:
  baseline_path: ""
  candidate_path: ""
thresholds:
  min_accuracy: 0.95
  max_false_negative_rate: 0.02
  max_false_positive_rate: 0.10
  min_f1_score: 0.93
  min_precision: 0.90
  min_recall: 0.98
  regression_tolerance: 0.02
edge_cases:
  data_path: ""
  metadata_path: ""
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
  output_dir: "/tmp/"
logging:
  level: "WARNING"
  file: "/tmp/test.log"
"""


def make_false_negative(frame_id: str = "frame_001", category: str = "low_light") -> DetectionResult:
    return DetectionResult(
        frame_id=frame_id,
        predicted_label=0,
        confidence=0.3,
        ground_truth=1,
        metadata={"category": category, "video_path": f"/evidence/{frame_id}.mp4"},
    )


def make_config() -> PipelineConfig:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(JIRA_CONFIG)
        path = f.name
    config = PipelineConfig(path)
    os.unlink(path)
    return config


class TestJiraClientDryRun:

    def test_dry_run_returns_ticket(self):
        client = JiraClient(server_url="", username="", api_token="", dry_run=True)
        payload = {
            "fields": {
                "summary": "Test false negative",
                "project": {"key": "TEST"},
            }
        }
        ticket = client.create_issue(payload)
        assert isinstance(ticket, JiraTicket)
        assert ticket.status == "dry_run"
        assert ticket.issue_key.startswith("DRY-")

    def test_dry_run_ticket_has_url(self):
        client = JiraClient(server_url="", username="", api_token="", dry_run=True)
        payload = {"fields": {"summary": "Test", "project": {"key": "X"}}}
        ticket = client.create_issue(payload)
        assert "dry-run" in ticket.url


class TestFalseNegativeReporter:

    def test_no_false_negatives_returns_empty(self):
        config = make_config()
        reporter = FalseNegativeReporter(config)
        tickets = reporter.report_false_negatives([], "run-001", "TestModel", "1.0")
        assert tickets == []

    def test_creates_ticket_per_false_negative(self):
        config = make_config()
        reporter = FalseNegativeReporter(config)
        fns = [
            make_false_negative("frame_001", "low_light"),
            make_false_negative("frame_002", "occlusion"),
            make_false_negative("frame_003", "motion_blur"),
        ]
        tickets = reporter.report_false_negatives(fns, "run-abc", "TestModel", "2.0")
        assert len(tickets) == 3

    def test_ticket_summary_contains_frame_id(self):
        config = make_config()
        reporter = FalseNegativeReporter(config)
        fns = [make_false_negative("my_special_frame_999")]
        tickets = reporter.report_false_negatives(fns, "run-001", "TestModel", "1.0")
        assert "my_special_frame_999" in tickets[0].summary

    def test_ticket_summary_contains_false_negative(self):
        config = make_config()
        reporter = FalseNegativeReporter(config)
        fns = [make_false_negative("frame_x")]
        tickets = reporter.report_false_negatives(fns, "run-001", "TestModel", "1.0")
        assert "FALSE NEGATIVE" in tickets[0].summary.upper()

    def test_description_contains_forensic_info(self):
        """Verify ticket description includes all required forensic context."""
        config = make_config()
        reporter = FalseNegativeReporter(config)
        fn = make_false_negative("frame_forensic", "weather_conditions")
        payload = reporter._build_issue_payload(fn, "run-002", "SafetyNet", "3.1")

        # Extract text from ADF description
        desc_text = payload["fields"]["description"]["content"][0]["content"][0]["text"]

        assert "frame_forensic" in desc_text
        assert "weather_conditions" in desc_text
        assert "SafetyNet" in desc_text
        assert "CRITICAL" in desc_text
