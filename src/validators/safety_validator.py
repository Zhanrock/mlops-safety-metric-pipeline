"""
Safety Metric Validator
========================
The heart of the pipeline. Evaluates model performance against the
Safety Gold Standard baseline and enforces threshold requirements.

Validation failures trigger automatic Jira ticket creation for
false negatives, ensuring the safety team is always alerted.
"""

import datetime
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from src.models.data_loader import EdgeCaseDataLoader, VideoSample
from src.models.safety_model import (
    DetectionResult,
    ModelMetrics,
    SafetyModelInterface,
)
from src.utils.config_loader import PipelineConfig, get_config
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ValidationResult:
    """
    Complete output of a validation run.

    Attributes:
        passed: Whether the candidate model passed all safety thresholds
        candidate_metrics: Metrics of the model under evaluation
        baseline_metrics: Metrics of the baseline for comparison
        threshold_results: Pass/fail per individual threshold
        false_negatives: List of missed safety events (for Jira reporting)
        summary: Human-readable summary string
        run_id: Unique identifier for this validation run
        duration_seconds: Total time taken for validation
    """

    passed: bool
    candidate_metrics: ModelMetrics
    baseline_metrics: Optional[ModelMetrics]
    threshold_results: Dict[str, Dict]
    false_negatives: List[DetectionResult]
    summary: str
    run_id: str
    duration_seconds: float = 0.0
    edge_case_breakdown: Dict[str, Dict] = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "run_id": self.run_id,
            "passed": self.passed,
            "duration_seconds": round(self.duration_seconds, 2),
            "summary": self.summary,
            "candidate_metrics": self.candidate_metrics.to_dict(),
            "baseline_metrics": self.baseline_metrics.to_dict() if self.baseline_metrics else None,
            "threshold_results": self.threshold_results,
            "false_negative_count": len(self.false_negatives),
            "edge_case_breakdown": self.edge_case_breakdown,
        }


class ThresholdValidator:
    """
    Validates model metrics against configured safety thresholds.

    Each threshold check returns a dict with:
    - passed: bool
    - metric_value: float (actual value)
    - threshold: float (required value)
    - message: str (human-readable result)
    """

    def __init__(self, thresholds: Dict[str, float]):
        self._thresholds = thresholds

    def validate_all(self, metrics: ModelMetrics) -> Tuple[bool, Dict[str, Dict]]:
        """
        Run all threshold checks against provided metrics.

        Returns:
            Tuple of (overall_pass: bool, results: Dict per threshold)
        """
        checks = {
            "accuracy": self._check(
                name="accuracy",
                value=metrics.accuracy,
                threshold=self._thresholds.get("min_accuracy", 0.95),
                mode="min",
            ),
            "false_negative_rate": self._check(
                name="false_negative_rate",
                value=metrics.false_negative_rate,
                threshold=self._thresholds.get("max_false_negative_rate", 0.02),
                mode="max",
            ),
            "false_positive_rate": self._check(
                name="false_positive_rate",
                value=metrics.false_positive_rate,
                threshold=self._thresholds.get("max_false_positive_rate", 0.10),
                mode="max",
            ),
            "f1_score": self._check(
                name="f1_score",
                value=metrics.f1_score,
                threshold=self._thresholds.get("min_f1_score", 0.93),
                mode="min",
            ),
            "precision": self._check(
                name="precision",
                value=metrics.precision,
                threshold=self._thresholds.get("min_precision", 0.90),
                mode="min",
            ),
            "recall": self._check(
                name="recall",
                value=metrics.recall,
                threshold=self._thresholds.get("min_recall", 0.98),
                mode="min",
            ),
        }

        overall_pass = all(r["passed"] for r in checks.values())
        return overall_pass, checks

    def validate_regression(
        self,
        candidate: ModelMetrics,
        baseline: ModelMetrics,
        tolerance: float,
    ) -> Dict[str, Dict]:
        """
        Ensure candidate does not regress more than `tolerance` below baseline.
        """
        regression_checks = {}
        metrics_to_check = ["accuracy", "f1_score", "recall", "precision"]

        for metric_name in metrics_to_check:
            candidate_val = getattr(candidate, metric_name)
            baseline_val = getattr(baseline, metric_name)
            min_allowed = baseline_val - tolerance

            regression_checks[f"regression_{metric_name}"] = {
                "passed": candidate_val >= min_allowed,
                "candidate_value": round(candidate_val, 4),
                "baseline_value": round(baseline_val, 4),
                "threshold": round(min_allowed, 4),
                "delta": round(candidate_val - baseline_val, 4),
                "message": (
                    f"✅ No regression on {metric_name} "
                    f"({candidate_val:.4f} vs baseline {baseline_val:.4f})"
                    if candidate_val >= min_allowed
                    else f"❌ Regression detected on {metric_name}: "
                    f"{candidate_val:.4f} < allowed {min_allowed:.4f} "
                    f"(baseline={baseline_val:.4f})"
                ),
            }

        return regression_checks

    @staticmethod
    def _check(
        name: str, value: float, threshold: float, mode: str
    ) -> Dict:
        """
        mode='min': value must be >= threshold
        mode='max': value must be <= threshold
        """
        if mode == "min":
            passed = value >= threshold
            direction = ">="
        else:
            passed = value <= threshold
            direction = "<="

        return {
            "passed": passed,
            "metric_value": round(value, 4),
            "threshold": threshold,
            "message": (
                f"✅ {name}: {value:.4f} {direction} {threshold}"
                if passed
                else f"❌ {name}: {value:.4f} FAILED (required {direction} {threshold})"
            ),
        }


class SafetyMetricValidator:
    """
    Orchestrates full model validation against Safety Gold Standards.

    Workflow:
    1. Load edge case test data
    2. Run inference with candidate model
    3. Optionally run baseline for regression comparison
    4. Evaluate all safety thresholds
    5. Collect false negatives for Jira reporting
    6. Return structured ValidationResult
    """

    def __init__(self, config: Optional[PipelineConfig] = None):
        self._config = config or get_config()
        self._threshold_validator = ThresholdValidator(self._config.thresholds)
        logger.info("SafetyMetricValidator initialized.")

    def validate(
        self,
        candidate_model: SafetyModelInterface,
        baseline_model: Optional[SafetyModelInterface] = None,
        data_loader: Optional[EdgeCaseDataLoader] = None,
        run_id: Optional[str] = None,
    ) -> ValidationResult:
        """
        Execute full validation pipeline.

        Args:
            candidate_model: Model to validate
            baseline_model: Baseline for regression comparison (optional)
            data_loader: Data source for evaluation
            run_id: Unique run identifier (auto-generated if None)

        Returns:
            ValidationResult with all metrics and pass/fail status
        """
        import time
        import uuid

        run_id = run_id or str(uuid.uuid4())[:8]
        start_time = time.perf_counter()

        logger.info(f"Starting validation run {run_id} for model: {candidate_model.model_name}")

        # Initialize data loader with synthetic data for reliability
        if data_loader is None:
            data_loader = EdgeCaseDataLoader(
                data_path=self._config.get("edge_cases.data_path", "tests/fixtures/edge_case_videos/"),
                metadata_path=self._config.get("edge_cases.metadata_path", "tests/fixtures/edge_case_metadata.json"),
                use_synthetic=True,
                synthetic_count=200,
            )

        # --- Run inference on all samples ---
        candidate_results: List[DetectionResult] = []
        baseline_results: List[DetectionResult] = []
        category_results: Dict[str, List[DetectionResult]] = {}

        samples = data_loader.get_samples()
        logger.info(f"Evaluating on {len(samples)} edge case samples...")

        for sample in samples:
            c_result = candidate_model.predict(sample.frame_data, sample.sample_id)
            c_result.ground_truth = sample.ground_truth
            c_result.metadata["category"] = sample.category
            candidate_results.append(c_result)

            # Track by category
            cat = sample.category
            if cat not in category_results:
                category_results[cat] = []
            category_results[cat].append(c_result)

            if baseline_model:
                b_result = baseline_model.predict(sample.frame_data, sample.sample_id)
                b_result.ground_truth = sample.ground_truth
                baseline_results.append(b_result)

        # --- Compute metrics ---
        timestamp = datetime.datetime.utcnow().isoformat()
        candidate_metrics = self._compute_metrics(
            candidate_results,
            candidate_model.model_name,
            candidate_model.model_version,
            timestamp,
        )

        baseline_metrics = None
        if baseline_model and baseline_results:
            baseline_metrics = self._compute_metrics(
                baseline_results,
                baseline_model.model_name,
                baseline_model.model_version,
                timestamp,
            )

        # --- Threshold validation ---
        threshold_pass, threshold_results = self._threshold_validator.validate_all(
            candidate_metrics
        )

        # --- Regression check ---
        if baseline_metrics:
            tolerance = self._config.get("thresholds.regression_tolerance", 0.02)
            regression_results = self._threshold_validator.validate_regression(
                candidate_metrics, baseline_metrics, tolerance
            )
            threshold_results.update(regression_results)
            regression_pass = all(r["passed"] for r in regression_results.values())
            overall_pass = threshold_pass and regression_pass
        else:
            overall_pass = threshold_pass

        # --- Collect false negatives ---
        false_negatives = [r for r in candidate_results if r.is_false_negative]
        logger.warning(f"Found {len(false_negatives)} false negatives.")

        # --- Per-category breakdown ---
        edge_case_breakdown = self._compute_category_breakdown(category_results)

        # --- Build summary ---
        duration = time.perf_counter() - start_time
        status_icon = "✅ PASSED" if overall_pass else "❌ FAILED"
        summary = (
            f"[Run {run_id}] {status_icon} | "
            f"Accuracy={candidate_metrics.accuracy:.4f} | "
            f"FNR={candidate_metrics.false_negative_rate:.4f} | "
            f"F1={candidate_metrics.f1_score:.4f} | "
            f"False Negatives={len(false_negatives)} | "
            f"Duration={duration:.1f}s"
        )

        logger.info(summary)

        return ValidationResult(
            passed=overall_pass,
            candidate_metrics=candidate_metrics,
            baseline_metrics=baseline_metrics,
            threshold_results=threshold_results,
            false_negatives=false_negatives,
            summary=summary,
            run_id=run_id,
            duration_seconds=duration,
            edge_case_breakdown=edge_case_breakdown,
        )

    def _compute_metrics(
        self,
        results: List[DetectionResult],
        model_name: str,
        model_version: str,
        timestamp: str,
    ) -> ModelMetrics:
        """Aggregate detection results into ModelMetrics."""
        metrics = ModelMetrics(
            model_name=model_name,
            model_version=model_version,
            total_samples=len(results),
            evaluated_at=timestamp,
        )

        for r in results:
            metrics.total_inference_time_ms += r.inference_time_ms
            if r.ground_truth is None:
                continue
            if r.ground_truth == 1 and r.predicted_label == 1:
                metrics.true_positives += 1
            elif r.ground_truth == 0 and r.predicted_label == 0:
                metrics.true_negatives += 1
            elif r.ground_truth == 0 and r.predicted_label == 1:
                metrics.false_positives += 1
            elif r.ground_truth == 1 and r.predicted_label == 0:
                metrics.false_negatives += 1

        return metrics

    def _compute_category_breakdown(
        self, category_results: Dict[str, List[DetectionResult]]
    ) -> Dict[str, Dict]:
        """Compute per-edge-case-category performance metrics."""
        breakdown = {}
        for category, results in category_results.items():
            tp = sum(1 for r in results if r.ground_truth == 1 and r.predicted_label == 1)
            tn = sum(1 for r in results if r.ground_truth == 0 and r.predicted_label == 0)
            fp = sum(1 for r in results if r.ground_truth == 0 and r.predicted_label == 1)
            fn = sum(1 for r in results if r.ground_truth == 1 and r.predicted_label == 0)
            total = len(results)

            accuracy = (tp + tn) / total if total > 0 else 0.0
            fnr = fn / (tp + fn) if (tp + fn) > 0 else 0.0

            breakdown[category] = {
                "total": total,
                "true_positives": tp,
                "true_negatives": tn,
                "false_positives": fp,
                "false_negatives": fn,
                "accuracy": round(accuracy, 4),
                "false_negative_rate": round(fnr, 4),
            }
        return breakdown
