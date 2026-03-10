"""
MLOps Safety Metric Validation Pipeline
=========================================
Main orchestrator that ties together all pipeline components:
1. Load configuration
2. Initialize models
3. Run safety metric validation
4. Report false negatives to Jira
5. Generate multi-format reports
6. Exit with appropriate status code (0=pass, 1=fail)

This module is designed to be invoked:
- Directly: python -m src.pipeline.runner
- Via Git hooks: .git/hooks/pre-push
- Via CI/CD: GitHub Actions, Jenkins, GitLab CI
"""

import argparse
import sys
import os
from pathlib import Path
from typing import Optional

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.models.data_loader import EdgeCaseDataLoader
from src.models.safety_model import BaselineSafetyModel, CandidateSafetyModel
from src.reporters.jira_reporter import FalseNegativeReporter
from src.reporters.report_generator import ReportGenerator
from src.utils.config_loader import PipelineConfig
from src.utils.logger import get_logger, setup_logger
from src.validators.safety_validator import SafetyMetricValidator

logger = get_logger(__name__)


def run_pipeline(
    config_path: str = "configs/pipeline_config.yaml",
    candidate_model_path: Optional[str] = None,
    candidate_version: str = "candidate",
    run_id: Optional[str] = None,
    skip_jira: bool = False,
    dry_run: bool = False,
) -> int:
    """
    Execute the full validation pipeline.

    Args:
        config_path: Path to YAML configuration
        candidate_model_path: Path to candidate model file (optional)
        candidate_version: Version string for the candidate model
        run_id: Override auto-generated run ID
        skip_jira: Skip Jira ticket creation
        dry_run: Run in dry-run mode (no external side effects)

    Returns:
        Exit code: 0 = validation passed, 1 = validation failed
    """
    logger.info("=" * 60)
    logger.info("MLOps Safety Metric Validation Pipeline — Starting")
    logger.info("=" * 60)

    # --- Load configuration ---
    config = PipelineConfig(config_path)
    logger.info(f"Pipeline: {config.get('pipeline.name')} v{config.get('pipeline.version')}")

    # --- Initialize models ---
    logger.info("Initializing models...")
    baseline_model = BaselineSafetyModel(
        model_path=config.get("model.baseline_path")
    )
    candidate_model = CandidateSafetyModel(
        model_path=candidate_model_path or config.get("model.candidate_path", "models/candidate/"),
        version=candidate_version,
    )

    # --- Initialize data loader ---
    data_loader = EdgeCaseDataLoader(
        data_path=config.get("edge_cases.data_path", "tests/fixtures/edge_case_videos/"),
        metadata_path=config.get("edge_cases.metadata_path", "tests/fixtures/edge_case_metadata.json"),
        use_synthetic=True,
        synthetic_count=200,
    )
    logger.info(f"Dataset: {data_loader.total_samples} samples across {len(data_loader.categories)} categories")

    # --- Run validation ---
    validator = SafetyMetricValidator(config)
    result = validator.validate(
        candidate_model=candidate_model,
        baseline_model=baseline_model,
        data_loader=data_loader,
        run_id=run_id,
    )

    # --- Log threshold results ---
    logger.info("\n--- Threshold Results ---")
    for check_name, check_result in result.threshold_results.items():
        logger.info(check_result["message"])

    # --- Edge case breakdown ---
    logger.info("\n--- Edge Case Category Breakdown ---")
    for cat, stats in result.edge_case_breakdown.items():
        logger.info(
            f"  {cat:<25} accuracy={stats['accuracy']:.4f} "
            f"FNR={stats['false_negative_rate']:.4f} "
            f"FN={stats['false_negatives']}"
        )

    # --- Jira reporting ---
    if result.false_negatives and not skip_jira:
        logger.info(f"\n--- Reporting {len(result.false_negatives)} False Negatives to Jira ---")
        reporter = FalseNegativeReporter(config)
        tickets = reporter.report_false_negatives(
            false_negatives=result.false_negatives,
            run_id=result.run_id,
            model_name=candidate_model.model_name,
            model_version=candidate_model.model_version,
        )
        logger.info(f"Created {len(tickets)} Jira tickets.")
        for ticket in tickets[:5]:  # Log first 5 to avoid spam
            logger.info(f"  → {ticket.issue_key}: {ticket.url}")
        if len(tickets) > 5:
            logger.info(f"  ... and {len(tickets) - 5} more.")

    # --- Generate reports ---
    logger.info("\n--- Generating Reports ---")
    report_gen = ReportGenerator(output_dir=config.get("reporting.output_dir", "reports/"))
    report_paths = report_gen.generate_all(result)
    for fmt, path in report_paths.items():
        logger.info(f"  {fmt}: {path}")

    # --- Final result ---
    logger.info("\n" + "=" * 60)
    logger.info(result.summary)
    logger.info("=" * 60)

    return 0 if result.passed else 1



def main():
    """CLI entry point for the validation pipeline."""
    parser = argparse.ArgumentParser(
        description="MLOps Safety Metric Validation Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run with defaults
  python -m src.pipeline.runner

  # Run with specific candidate model
  python -m src.pipeline.runner --candidate-model models/candidate/v2.pkl --version 2.0.0

  # Dry run (no Jira tickets)
  python -m src.pipeline.runner --skip-jira --dry-run

  # Custom config
  python -m src.pipeline.runner --config configs/production_config.yaml
        """,
    )
    parser.add_argument(
        "--config",
        default="configs/pipeline_config.yaml",
        help="Path to pipeline configuration file",
    )
    parser.add_argument(
        "--candidate-model",
        default=None,
        help="Path to candidate model file",
    )
    parser.add_argument(
        "--version",
        default="candidate",
        help="Version string for candidate model",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="Override auto-generated run ID",
    )
    parser.add_argument(
        "--skip-jira",
        action="store_true",
        help="Skip Jira ticket creation",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate run without external side effects",
    )

    args = parser.parse_args()

    exit_code = run_pipeline(
        config_path=args.config,
        candidate_model_path=args.candidate_model,
        candidate_version=args.version,
        run_id=args.run_id,
        skip_jira=args.skip_jira or args.dry_run,
        dry_run=args.dry_run,
    )

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
