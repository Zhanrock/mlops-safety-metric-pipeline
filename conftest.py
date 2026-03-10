"""
conftest.py — Root pytest configuration for MLOps Safety Pipeline
===================================================================
This file is auto-discovered by pytest. It provides:

  - PYTHONPATH fixup so `src.*` imports work without install
  - Shared fixtures available to ALL test modules (unit + integration)
  - Custom pytest hooks (collection, reporting)
  - Marker registration (redundant with pyproject.toml, but explicit)

Fixtures defined here are in the "session" or "function" scope
and are injected automatically by pytest into any test that
declares them as a parameter.
"""

import os
import sys
import tempfile
from pathlib import Path
from typing import Generator

import pytest

# ── PYTHONPATH: ensure `src` is importable without `pip install -e .` ──
_PROJECT_ROOT = Path(__file__).parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


# ─────────────────────────────────────────────────────────────────────────────
# Pytest hooks
# ─────────────────────────────────────────────────────────────────────────────

def pytest_configure(config: pytest.Config) -> None:
    """Register custom markers to avoid PytestUnknownMarkWarning."""
    config.addinivalue_line("markers", "unit: fast, no external deps")
    config.addinivalue_line("markers", "integration: multi-component tests")
    config.addinivalue_line("markers", "slow: takes > 5 seconds")
    config.addinivalue_line("markers", "smoke: minimal sanity subset")


def pytest_collection_modifyitems(
    config: pytest.Config, items: list
) -> None:
    """
    Auto-mark tests in tests/unit/ with @pytest.mark.unit
    and tests in tests/integration/ with @pytest.mark.integration
    if they don't already have a marker.
    """
    for item in items:
        path = str(item.fspath)
        if "/unit/" in path and not any(
            m.name in ("unit", "integration", "slow") for m in item.iter_markers()
        ):
            item.add_marker(pytest.mark.unit)
        elif "/integration/" in path and not any(
            m.name in ("unit", "integration", "slow") for m in item.iter_markers()
        ):
            item.add_marker(pytest.mark.integration)


# ─────────────────────────────────────────────────────────────────────────────
# Session-scoped fixtures (created once per pytest run)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def project_root() -> Path:
    """Absolute path to the repository root."""
    return _PROJECT_ROOT


@pytest.fixture(scope="session")
def sample_config_yaml() -> str:
    """Minimal valid pipeline config YAML string."""
    return """
pipeline:
  name: "pytest-pipeline"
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
  metadata_path: "tests/fixtures/edge_case_metadata.json"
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
  output_dir: "/tmp/pytest_reports/"
logging:
  level: "WARNING"
  file: "/tmp/pytest_pipeline.log"
"""


# ─────────────────────────────────────────────────────────────────────────────
# Function-scoped fixtures (fresh per test)
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture()
def config_file(sample_config_yaml: str, tmp_path: Path):
    """
    Write sample YAML to a temp file and return its Path.
    File is auto-cleaned up after each test by pytest's tmp_path fixture.
    """
    cfg_file = tmp_path / "test_config.yaml"
    cfg_file.write_text(sample_config_yaml, encoding="utf-8")
    return cfg_file


@pytest.fixture()
def pipeline_config(config_file):
    """
    A fully-loaded PipelineConfig instance backed by a temp file.
    Re-imported here to avoid circular import at module level.
    """
    from src.utils.config_loader import PipelineConfig, reset_config
    reset_config()
    return PipelineConfig(str(config_file))


@pytest.fixture()
def baseline_model():
    """A BaselineSafetyModel (no file on disk — uses mock)."""
    from src.models.safety_model import BaselineSafetyModel
    return BaselineSafetyModel()


@pytest.fixture()
def candidate_model():
    """A CandidateSafetyModel (no file on disk — uses mock)."""
    from src.models.safety_model import CandidateSafetyModel
    return CandidateSafetyModel(model_path="nonexistent", version="pytest-candidate")


@pytest.fixture()
def small_data_loader():
    """EdgeCaseDataLoader with 60 synthetic samples — fast for unit tests."""
    from src.models.data_loader import EdgeCaseDataLoader
    return EdgeCaseDataLoader(use_synthetic=True, synthetic_count=60)


@pytest.fixture()
def medium_data_loader():
    """EdgeCaseDataLoader with 120 synthetic samples — for integration tests."""
    from src.models.data_loader import EdgeCaseDataLoader
    return EdgeCaseDataLoader(use_synthetic=True, synthetic_count=120)


@pytest.fixture()
def sample_frame():
    """A 224×224×3 uint8 numpy array simulating a video frame."""
    import numpy as np
    rng = np.random.default_rng(seed=0)
    return rng.integers(0, 255, (224, 224, 3), dtype=np.uint8)


@pytest.fixture()
def sample_false_negative():
    """A DetectionResult that is a false negative."""
    from src.models.safety_model import DetectionResult
    return DetectionResult(
        frame_id="pytest_fn_frame_001",
        predicted_label=0,
        confidence=0.25,
        ground_truth=1,
        metadata={"category": "low_light"},
    )


@pytest.fixture()
def report_output_dir(tmp_path: Path) -> Path:
    """A temporary directory for report output."""
    out = tmp_path / "reports"
    out.mkdir()
    return out


@pytest.fixture()
def safety_validator(pipeline_config):
    """A SafetyMetricValidator configured with test thresholds."""
    from src.validators.safety_validator import SafetyMetricValidator
    return SafetyMetricValidator(pipeline_config)


@pytest.fixture()
def jira_reporter(pipeline_config):
    """A FalseNegativeReporter in dry-run mode (no API calls)."""
    from src.reporters.jira_reporter import FalseNegativeReporter
    return FalseNegativeReporter(pipeline_config)


@pytest.fixture()
def report_generator(report_output_dir):
    """A ReportGenerator writing to a temp directory."""
    from src.reporters.report_generator import ReportGenerator
    return ReportGenerator(output_dir=str(report_output_dir))
