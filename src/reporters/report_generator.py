"""
Report Generator Module
========================
Generates validation reports in multiple formats:
- JSON (machine-readable, for CI/CD ingestion)
- HTML (human-readable, for browser viewing)
- JUnit XML (for CI systems like GitHub Actions, Jenkins)
"""

import datetime
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

from src.validators.safety_validator import ValidationResult
from src.utils.logger import get_logger

logger = get_logger(__name__)


class ReportGenerator:
    """
    Generates multi-format validation reports from a ValidationResult.
    """

    def __init__(self, output_dir: str = "reports/"):
        self._output_dir = Path(output_dir)
        self._output_dir.mkdir(parents=True, exist_ok=True)

    def generate_all(self, result: ValidationResult) -> dict:
        """Generate all report formats and return file paths."""
        paths = {}
        paths["json"] = self.generate_json(result)
        paths["html"] = self.generate_html(result)
        paths["junit_xml"] = self.generate_junit_xml(result)
        logger.info(f"Reports generated in: {self._output_dir}")
        return paths

    def generate_json(self, result: ValidationResult) -> str:
        """Generate machine-readable JSON report."""
        path = self._output_dir / f"validation_{result.run_id}.json"
        with open(path, "w") as f:
            json.dump(result.to_dict(), f, indent=2, default=str)
        logger.info(f"JSON report: {path}")
        return str(path)

    def generate_junit_xml(self, result: ValidationResult) -> str:
        """Generate JUnit XML for CI systems."""
        suite = ET.Element("testsuite")
        suite.set("name", "SafetyMetricValidation")
        suite.set("tests", str(len(result.threshold_results)))
        suite.set("failures", str(sum(1 for r in result.threshold_results.values() if not r["passed"])))
        suite.set("time", str(round(result.duration_seconds, 2)))
        suite.set("timestamp", datetime.datetime.utcnow().isoformat())

        for check_name, check_result in result.threshold_results.items():
            testcase = ET.SubElement(suite, "testcase")
            testcase.set("name", check_name)
            testcase.set("classname", "safety_metric_validation")

            if not check_result["passed"]:
                failure = ET.SubElement(testcase, "failure")
                failure.set("type", "ThresholdFailure")
                failure.text = check_result["message"]

        path = self._output_dir / f"validation_{result.run_id}_junit.xml"
        tree = ET.ElementTree(suite)
        ET.indent(tree, space="  ")
        tree.write(str(path), encoding="unicode", xml_declaration=True)
        logger.info(f"JUnit XML report: {path}")
        return str(path)

    def generate_html(self, result: ValidationResult) -> str:
        """Generate a professional HTML validation report."""
        status_color = "#22c55e" if result.passed else "#ef4444"
        status_text = "PASSED ✅" if result.passed else "FAILED ❌"
        cm = result.candidate_metrics

        threshold_rows = ""
        for name, check in result.threshold_results.items():
            row_color = "#f0fdf4" if check["passed"] else "#fef2f2"
            icon = "✅" if check["passed"] else "❌"
            threshold_rows += f"""
            <tr style="background:{row_color}">
                <td>{name}</td>
                <td>{check.get('metric_value', check.get('candidate_value', 'N/A'))}</td>
                <td>{check.get('threshold', 'N/A')}</td>
                <td>{icon} {'PASS' if check['passed'] else 'FAIL'}</td>
            </tr>"""

        category_rows = ""
        for cat, stats in result.edge_case_breakdown.items():
            fn_pct = stats['false_negative_rate'] * 100
            fn_color = "#ef4444" if fn_pct > 2 else "#22c55e"
            category_rows += f"""
            <tr>
                <td>{cat}</td>
                <td>{stats['total']}</td>
                <td>{stats['accuracy'] * 100:.1f}%</td>
                <td style="color:{fn_color}">{fn_pct:.1f}%</td>
                <td>{stats['false_negatives']}</td>
            </tr>"""

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Safety Validation Report — Run {result.run_id}</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f8fafc; color: #1e293b; }}
  .container {{ max-width: 1100px; margin: 0 auto; padding: 32px 24px; }}
  .header {{ background: #0f172a; color: white; padding: 32px; border-radius: 12px; margin-bottom: 24px; }}
  .header h1 {{ font-size: 24px; margin-bottom: 8px; }}
  .badge {{ display: inline-block; background: {status_color}; color: white; padding: 6px 16px; border-radius: 20px; font-weight: 700; font-size: 16px; margin-top: 8px; }}
  .card {{ background: white; border-radius: 10px; padding: 24px; margin-bottom: 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
  .card h2 {{ font-size: 16px; font-weight: 600; margin-bottom: 16px; color: #475569; text-transform: uppercase; letter-spacing: 0.05em; }}
  .metrics-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; }}
  .metric {{ background: #f1f5f9; border-radius: 8px; padding: 16px; text-align: center; }}
  .metric .value {{ font-size: 28px; font-weight: 700; color: #0f172a; }}
  .metric .label {{ font-size: 12px; color: #64748b; margin-top: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  th {{ background: #f1f5f9; padding: 10px 12px; text-align: left; font-weight: 600; color: #475569; }}
  td {{ padding: 10px 12px; border-bottom: 1px solid #e2e8f0; }}
  .fn-warning {{ background: #fff7ed; border-left: 4px solid #f97316; padding: 16px; border-radius: 6px; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>🛡️ Safety Metric Validation Report</h1>
    <p style="color:#94a3b8; margin-top:4px;">Run ID: {result.run_id} &nbsp;|&nbsp; {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}</p>
    <div class="badge">{status_text}</div>
  </div>

  <div class="card">
    <h2>Model Performance Summary</h2>
    <div class="metrics-grid">
      <div class="metric"><div class="value">{cm.accuracy*100:.1f}%</div><div class="label">Accuracy</div></div>
      <div class="metric"><div class="value">{cm.f1_score:.3f}</div><div class="label">F1 Score</div></div>
      <div class="metric"><div class="value">{cm.recall*100:.1f}%</div><div class="label">Recall</div></div>
      <div class="metric"><div class="value">{cm.precision*100:.1f}%</div><div class="label">Precision</div></div>
      <div class="metric"><div class="value" style="color:#ef4444">{cm.false_negative_rate*100:.2f}%</div><div class="label">False Neg Rate</div></div>
      <div class="metric"><div class="value">{cm.false_positive_rate*100:.1f}%</div><div class="label">False Pos Rate</div></div>
      <div class="metric"><div class="value">{cm.total_samples}</div><div class="label">Samples</div></div>
      <div class="metric"><div class="value">{result.duration_seconds:.1f}s</div><div class="label">Duration</div></div>
    </div>
  </div>

  <div class="card">
    <h2>Threshold Validation Results</h2>
    <table>
      <thead><tr><th>Check</th><th>Value</th><th>Threshold</th><th>Status</th></tr></thead>
      <tbody>{threshold_rows}</tbody>
    </table>
  </div>

  <div class="card">
    <h2>Edge Case Category Breakdown</h2>
    <table>
      <thead><tr><th>Category</th><th>Samples</th><th>Accuracy</th><th>FNR</th><th>False Negatives</th></tr></thead>
      <tbody>{category_rows}</tbody>
    </table>
  </div>

  {"" if not result.false_negatives else f'''
  <div class="card">
    <h2>False Negative Alerts</h2>
    <div class="fn-warning">
      ⚠️ <strong>{len(result.false_negatives)} safety events were missed.</strong>
      High-priority Jira tickets have been automatically created for AI team review.
    </div>
  </div>'''}

  <p style="color:#94a3b8; font-size:12px; text-align:center; margin-top:24px;">
    Generated by MLOps Safety Metric Validation Pipeline v1.0.0
  </p>
</div>
</body>
</html>"""

        path = self._output_dir / f"validation_{result.run_id}.html"
        path.write_text(html, encoding="utf-8")
        logger.info(f"HTML report: {path}")
        return str(path)
