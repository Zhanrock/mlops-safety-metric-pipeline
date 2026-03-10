"""
Configuration Management Module
================================
Loads, validates, and provides access to pipeline configuration.
Supports environment variable substitution for secrets.
"""

import os
import re
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

logger = logging.getLogger(__name__)


class ConfigurationError(Exception):
    """Raised when configuration is invalid or missing required keys."""
    pass


class PipelineConfig:
    """
    Central configuration manager for the MLOps Safety Pipeline.

    Loads YAML configuration and resolves environment variable references
    using the ${VAR_NAME} syntax.

    Example:
        config = PipelineConfig("configs/pipeline_config.yaml")
        threshold = config.get("thresholds.min_accuracy")
    """

    def __init__(self, config_path: str = "configs/pipeline_config.yaml"):
        self._config_path = Path(config_path)
        self._config: Dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        """Load and parse the YAML configuration file."""
        if not self._config_path.exists():
            raise ConfigurationError(
                f"Configuration file not found: {self._config_path}"
            )

        with open(self._config_path, "r") as f:
            raw_content = f.read()

        # Substitute environment variables
        resolved_content = self._resolve_env_vars(raw_content)

        try:
            self._config = yaml.safe_load(resolved_content)
        except yaml.YAMLError as e:
            raise ConfigurationError(f"Invalid YAML configuration: {e}") from e

        logger.info(f"Configuration loaded from {self._config_path}")

    def _resolve_env_vars(self, content: str) -> str:
        """Replace ${VAR_NAME} placeholders with environment variable values."""
        pattern = re.compile(r"\$\{([^}]+)\}")

        def replacer(match: re.Match) -> str:
            var_name = match.group(1)
            value = os.environ.get(var_name)
            if value is None:
                logger.warning(
                    f"Environment variable '{var_name}' not set; using empty string."
                )
                return ""
            return value

        return pattern.sub(replacer, content)

    def get(self, key_path: str, default: Any = None) -> Any:
        """
        Retrieve a configuration value using dot-notation path.

        Args:
            key_path: Dot-separated path e.g. "thresholds.min_accuracy"
            default: Value to return if path not found

        Returns:
            Configuration value or default
        """
        keys = key_path.split(".")
        value = self._config

        for key in keys:
            if not isinstance(value, dict):
                return default
            value = value.get(key, default)
            if value is default:
                return default

        return value

    def get_section(self, section: str) -> Dict[str, Any]:
        """Return an entire configuration section as a dict."""
        section_data = self._config.get(section, {})
        if not isinstance(section_data, dict):
            return {}
        return section_data

    @property
    def thresholds(self) -> Dict[str, float]:
        return self.get_section("thresholds")

    @property
    def jira(self) -> Dict[str, str]:
        return self.get_section("jira")

    @property
    def edge_cases(self) -> Dict[str, Any]:
        return self.get_section("edge_cases")

    @property
    def pipeline(self) -> Dict[str, str]:
        return self.get_section("pipeline")


# Singleton instance for application-wide use
_config_instance: Optional[PipelineConfig] = None


def get_config(config_path: str = "configs/pipeline_config.yaml") -> PipelineConfig:
    """Return the global configuration singleton."""
    global _config_instance
    if _config_instance is None:
        _config_instance = PipelineConfig(config_path)
    return _config_instance
