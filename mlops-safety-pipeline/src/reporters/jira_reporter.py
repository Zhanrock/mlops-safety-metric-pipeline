"""
Jira Integration Module
========================
Automatically creates high-priority Jira tickets for false negative detections.

Each ticket includes:
- Structured description with forensic context
- Linked video clip metadata
- Safety severity classification
- Reproducibility information for the AI team

Designed for production Jira Cloud/Server via REST API v3.
"""

import base64
import json
from dataclasses import dataclass
from typing import Dict, List, Optional
from unittest.mock import MagicMock

from src.models.safety_model import DetectionResult
from src.utils.config_loader import PipelineConfig, get_config
from src.utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class JiraTicket:
    """Represents a created Jira issue."""
    issue_key: str
    issue_id: str
    summary: str
    url: str
    status: str = "created"


class JiraClientError(Exception):
    """Raised when Jira API interaction fails."""
    pass


class JiraClient:
    """
    HTTP client for Jira REST API v3.

    Handles authentication and issue creation.
    Falls back to dry-run mode if credentials are not configured.
    """

    def __init__(
        self,
        server_url: str,
        username: str,
        api_token: str,
        dry_run: bool = False,
    ):
        self._server_url = server_url.rstrip("/")
        self._username = username
        self._api_token = api_token
        self._dry_run = dry_run
        self._session = None

        if not dry_run:
            self._init_session()

    def _init_session(self) -> None:
        """Initialize authenticated HTTP session."""
        try:
            import requests
            from requests.adapters import HTTPAdapter
            from urllib3.util.retry import Retry

            session = requests.Session()
            credentials = f"{self._username}:{self._api_token}"
            encoded = base64.b64encode(credentials.encode()).decode()
            session.headers.update(
                {
                    "Authorization": f"Basic {encoded}",
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                }
            )

            # Retry on transient failures
            retry_strategy = Retry(
                total=3,
                backoff_factor=1,
                status_forcelist=[429, 500, 502, 503, 504],
            )
            adapter = HTTPAdapter(max_retries=retry_strategy)
            session.mount("https://", adapter)
            session.mount("http://", adapter)
            self._session = session

        except ImportError:
            logger.warning("requests library not available — switching to dry-run mode.")
            self._dry_run = True

    def create_issue(self, payload: Dict) -> JiraTicket:
        """
        Create a Jira issue via REST API.

        Args:
            payload: Jira issue fields dict

        Returns:
            JiraTicket with created issue details
        """
        if self._dry_run or not self._server_url:
            return self._dry_run_create(payload)

        url = f"{self._server_url}/rest/api/3/issue"
        response = self._session.post(url, json=payload, timeout=30)

        if response.status_code not in (200, 201):
            raise JiraClientError(
                f"Jira API error {response.status_code}: {response.text}"
            )

        data = response.json()
        issue_key = data["key"]
        issue_id = data["id"]
        issue_url = f"{self._server_url}/browse/{issue_key}"

        logger.info(f"Created Jira ticket: {issue_key} — {issue_url}")

        return JiraTicket(
            issue_key=issue_key,
            issue_id=issue_id,
            summary=payload["fields"]["summary"],
            url=issue_url,
        )

    def _dry_run_create(self, payload: Dict) -> JiraTicket:
        """Simulate ticket creation without hitting the API."""
        import uuid
        fake_key = f"DRY-{str(uuid.uuid4())[:6].upper()}"
        summary = payload.get("fields", {}).get("summary", "Unknown")
        logger.info(f"[DRY RUN] Would create Jira ticket: {fake_key} — {summary}")
        return JiraTicket(
            issue_key=fake_key,
            issue_id="dry-run",
            summary=summary,
            url=f"https://dry-run.jira.example.com/browse/{fake_key}",
            status="dry_run",
        )


class FalseNegativeReporter:
    """
    Orchestrates Jira ticket creation for false negative detections.

    Each false negative represents a safety event that the AI model
    missed — the most dangerous type of error. These are automatically
    logged as high-priority bugs for immediate AI team review.

    Ticket content includes:
    - Frame ID and video clip reference
    - Edge case category
    - Model confidence score
    - Reproduction steps
    - Links to forensic evidence
    """

    def __init__(self, config: Optional[PipelineConfig] = None):
        self._config = config or get_config()
        jira_cfg = self._config.jira

        # Determine dry-run mode: activate if Jira config is incomplete
        is_configured = bool(
            jira_cfg.get("server_url")
            and jira_cfg.get("username")
            and jira_cfg.get("api_token")
            and jira_cfg.get("project_key")
        )

        self._client = JiraClient(
            server_url=jira_cfg.get("server_url", ""),
            username=jira_cfg.get("username", ""),
            api_token=jira_cfg.get("api_token", ""),
            dry_run=not is_configured,
        )
        self._project_key = jira_cfg.get("project_key", "SAFETY")
        self._issue_type = jira_cfg.get("false_negative_issue_type", "Bug")
        self._priority = jira_cfg.get("false_negative_priority", "Highest")
        self._labels = jira_cfg.get("labels", ["false-negative", "safety-critical"])
        self._assignee = jira_cfg.get("assignee", "")

        logger.info(
            f"FalseNegativeReporter initialized "
            f"(project={self._project_key}, dry_run={not is_configured})"
        )

    def report_false_negatives(
        self,
        false_negatives: List[DetectionResult],
        run_id: str,
        model_name: str,
        model_version: str,
    ) -> List[JiraTicket]:
        """
        Create Jira tickets for a list of false negative detections.

        Args:
            false_negatives: List of missed safety events
            run_id: Validation run identifier
            model_name: Name of the model that missed these events
            model_version: Version of the model

        Returns:
            List of created JiraTicket objects
        """
        if not false_negatives:
            logger.info("No false negatives to report.")
            return []

        logger.warning(
            f"Reporting {len(false_negatives)} false negatives to Jira "
            f"for model {model_name} v{model_version}..."
        )

        tickets: List[JiraTicket] = []

        for fn in false_negatives:
            try:
                payload = self._build_issue_payload(fn, run_id, model_name, model_version)
                ticket = self._client.create_issue(payload)
                tickets.append(ticket)
            except JiraClientError as e:
                logger.error(f"Failed to create Jira ticket for frame {fn.frame_id}: {e}")

        logger.info(f"Created {len(tickets)} Jira tickets for false negatives.")
        return tickets

    def _build_issue_payload(
        self,
        fn: DetectionResult,
        run_id: str,
        model_name: str,
        model_version: str,
    ) -> Dict:
        """Build the Jira REST API payload for a false negative ticket."""
        category = fn.metadata.get("category", "unknown")
        summary = (
            f"[FALSE NEGATIVE] Safety event missed — "
            f"Frame {fn.frame_id} | Category: {category} | Run: {run_id}"
        )

        description_text = self._build_description(fn, run_id, model_name, model_version)

        payload = {
            "fields": {
                "project": {"key": self._project_key},
                "summary": summary,
                "description": {
                    "type": "doc",
                    "version": 1,
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [{"type": "text", "text": description_text}],
                        }
                    ],
                },
                "issuetype": {"name": self._issue_type},
                "priority": {"name": self._priority},
                "labels": self._labels,
            }
        }

        if self._assignee:
            payload["fields"]["assignee"] = {"accountId": self._assignee}

        return payload

    def _build_description(
        self,
        fn: DetectionResult,
        run_id: str,
        model_name: str,
        model_version: str,
    ) -> str:
        """Build a structured ticket description with forensic context."""
        category = fn.metadata.get("category", "unknown")
        video_path = fn.metadata.get("video_path", "N/A")

        lines = [
            "=== AUTOMATED FALSE NEGATIVE REPORT ===",
            "",
            f"Run ID:          {run_id}",
            f"Model:           {model_name} v{model_version}",
            f"Frame ID:        {fn.frame_id}",
            f"Edge Case Type:  {category}",
            f"Confidence:      {fn.confidence:.4f}",
            f"Predicted Label: {fn.predicted_label} (SAFE — INCORRECT)",
            f"Ground Truth:    {fn.ground_truth} (SAFETY EVENT)",
            f"Inference Time:  {fn.inference_time_ms:.2f}ms",
            "",
            "=== FORENSIC EVIDENCE ===",
            f"Video Clip: {video_path}",
            "",
            "=== IMPACT ===",
            "The model failed to detect a real safety event. This is a",
            "CRITICAL safety gap that must be reviewed before deployment.",
            "",
            "=== REPRODUCTION ===",
            f"1. Load model: {model_name} v{model_version}",
            f"2. Run inference on frame: {fn.frame_id}",
            f"3. Edge case category: {category}",
            "4. Expected: predicted_label=1 (SAFETY EVENT)",
            f"5. Actual:   predicted_label={fn.predicted_label} (SAFE)",
            "",
            "=== NEXT STEPS ===",
            "1. Review the attached video clip for context",
            "2. Investigate model behavior on this edge case category",
            "3. Add this sample to the training set if not present",
            "4. Re-evaluate after model update",
            "",
            "This ticket was automatically generated by the MLOps Safety Pipeline.",
        ]

        return "\n".join(lines)
