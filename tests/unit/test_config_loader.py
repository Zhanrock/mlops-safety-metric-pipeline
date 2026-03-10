"""
Unit Tests — Configuration Loader
====================================
Tests for PipelineConfig: loading, env-var substitution, key access.

Pytest features used:
  - @pytest.mark.unit          (auto-applied by conftest hook)
  - tmp_path fixture           (pytest built-in temp directory)
  - monkeypatch fixture        (safe env-var mutation)
  - @pytest.mark.parametrize  (table-driven tests)
  - pytest.raises              (exception assertions)
"""

import pytest

from src.utils.config_loader import ConfigurationError, PipelineConfig


SAMPLE_YAML = """
pipeline:
  name: "test-pipeline"
  version: "1.0.0"
thresholds:
  min_accuracy: 0.95
  max_false_negative_rate: 0.02
jira:
  server_url: "${TEST_JIRA_URL}"
  project_key: "TEST"
"""


@pytest.fixture()
def config_path(tmp_path):
    p = tmp_path / "config.yaml"
    p.write_text(SAMPLE_YAML, encoding="utf-8")
    return str(p)


@pytest.fixture()
def loaded_config(config_path):
    return PipelineConfig(config_path)


class TestPipelineConfigLoading:

    def test_loads_without_error(self, config_path):
        PipelineConfig(config_path)

    def test_pipeline_name(self, loaded_config):
        assert loaded_config.get("pipeline.name") == "test-pipeline"

    def test_pipeline_version(self, loaded_config):
        assert loaded_config.get("pipeline.version") == "1.0.0"

    def test_file_not_found_raises(self):
        with pytest.raises(ConfigurationError, match="Config"):
            PipelineConfig("/nonexistent/path/config.yaml")

    def test_invalid_yaml_raises(self, tmp_path):
        bad = tmp_path / "bad.yaml"
        bad.write_text("key: {{{broken", encoding="utf-8")
        with pytest.raises(ConfigurationError):
            PipelineConfig(str(bad))


class TestDotNotationAccess:

    @pytest.mark.parametrize("key_path,expected", [
        ("thresholds.min_accuracy", 0.95),
        ("thresholds.max_false_negative_rate", 0.02),
        ("pipeline.name", "test-pipeline"),
        ("jira.project_key", "TEST"),
    ])
    def test_known_keys(self, loaded_config, key_path, expected):
        assert loaded_config.get(key_path) == expected

    @pytest.mark.parametrize("key_path,default", [
        ("nonexistent.key", None),
        ("deep.nested.missing", 42),
        ("thresholds.not_real", "fallback"),
    ])
    def test_missing_key_returns_default(self, loaded_config, key_path, default):
        assert loaded_config.get(key_path, default=default) == default

    def test_get_section_returns_dict(self, loaded_config):
        section = loaded_config.get_section("thresholds")
        assert isinstance(section, dict)
        assert "min_accuracy" in section

    def test_thresholds_property(self, loaded_config):
        t = loaded_config.thresholds
        assert t["min_accuracy"] == 0.95

    def test_empty_section_returns_empty_dict(self, loaded_config):
        assert loaded_config.get_section("nonexistent") == {}


class TestEnvironmentVariableSubstitution:

    def test_var_substituted(self, tmp_path, monkeypatch):
        monkeypatch.setenv("TEST_JIRA_URL", "https://myjira.example.com")
        cfg_file = tmp_path / "cfg.yaml"
        cfg_file.write_text(SAMPLE_YAML, encoding="utf-8")
        config = PipelineConfig(str(cfg_file))
        assert config.get("jira.server_url") == "https://myjira.example.com"

    def test_missing_var_empty_string(self, tmp_path, monkeypatch):
        monkeypatch.delenv("TEST_JIRA_URL", raising=False)
        cfg_file = tmp_path / "cfg.yaml"
        cfg_file.write_text(SAMPLE_YAML, encoding="utf-8")
        config = PipelineConfig(str(cfg_file))
        assert config.get("jira.server_url") == ""

    def test_multiple_vars_substituted(self, tmp_path, monkeypatch):
        monkeypatch.setenv("VAR_A", "alpha")
        monkeypatch.setenv("VAR_B", "beta")
        yaml_txt = "section:\n  a: '${VAR_A}'\n  b: '${VAR_B}'\n"
        f = tmp_path / "multi.yaml"
        f.write_text(yaml_txt, encoding="utf-8")
        config = PipelineConfig(str(f))
        assert config.get("section.a") == "alpha"
        assert config.get("section.b") == "beta"
