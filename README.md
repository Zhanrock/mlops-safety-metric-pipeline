# 🛡️ MLOps Safety Metric Validation Pipeline

[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://img.shields.io/badge/tests-62%20passing-brightgreen.svg)](tests/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![CI/CD](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-2088FF.svg)](.github/workflows/safety-validation.yml)

An automated CI/CD pipeline that validates AI safety model versions against a **Safety Gold Standard baseline** — blocking unsafe model deployments before they reach production.

> **Designed for safety-critical AI systems** where a missed detection (false negative) can have real-world consequences.

---

## 🎯 Project Overview

| Attribute | Value |
|-----------|-------|
| **Purpose** | Automated safety metric validation for AI model releases |
| **Key Feature** | Git hook integration blocks pushes that fail safety thresholds |
| **Jira Integration** | Auto-creates high-priority tickets for every false negative |
| **Reports** | JSON, HTML, and JUnit XML per validation run |
| **Test Coverage** | 62 tests across unit and integration layers |

---

## 🏗️ Architecture

```
mlops-safety-pipeline/
│
├── src/
│   ├── pipeline/
│   │   └── runner.py            ← Main orchestrator (CLI entry point)
│   ├── models/
│   │   ├── safety_model.py      ← Model interfaces, DetectionResult, ModelMetrics
│   │   └── data_loader.py       ← Edge case video dataset loader
│   ├── validators/
│   │   └── safety_validator.py  ← Threshold checks & regression detection
│   ├── reporters/
│   │   ├── jira_reporter.py     ← Auto Jira ticket creation for false negatives
│   │   └── report_generator.py  ← JSON / HTML / JUnit XML reports
│   └── utils/
│       ├── config_loader.py     ← YAML config with env var substitution
│       └── logger.py            ← Structured rotating file logger
│
├── tests/
│   ├── test_all.py              ← Complete test suite (62 tests, unittest)
│   ├── unit/                    ← Pytest-compatible unit test files
│   └── integration/             ← End-to-end integration tests
│
├── hooks/
│   ├── pre-push                 ← Blocks git push on failed validation
│   └── pre-commit               ← Linting + quick tests on commit
│
├── configs/
│   └── pipeline_config.yaml    ← Central configuration
│
├── .github/
│   └── workflows/
│       └── safety-validation.yml ← Full CI/CD pipeline
│
└── scripts/
    ├── install_hooks.sh         ← One-command hook installation
    └── run_validation.sh        ← Quick-start run script
```

---

## 🚀 Quick Start

### 1. Clone & Install

```bash
git clone https://github.com/your-org/mlops-safety-pipeline.git
cd mlops-safety-pipeline

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Install as package (optional)
pip install -e .
```

### 2. Install Git Hooks

```bash
chmod +x scripts/install_hooks.sh
./scripts/install_hooks.sh
```

After installation, every `git push` automatically runs safety validation before the push is allowed.

### 3. Run Validation Pipeline

```bash
# Run with built-in mock models (great for testing the pipeline itself)
python -m src.pipeline.runner --skip-jira

# Run with a specific candidate model
python -m src.pipeline.runner \
  --candidate-model models/candidate/my_model_v2.pkl \
  --version 2.0.0

# Full run with Jira integration
export JIRA_SERVER_URL=https://yourcompany.atlassian.net
export JIRA_PROJECT_KEY=SAFETY
export JIRA_USERNAME=your@email.com
export JIRA_API_TOKEN=your-api-token
python -m src.pipeline.runner --version 2.0.0
```

---

## ⚙️ Configuration

All configuration lives in `configs/pipeline_config.yaml`. Secrets are loaded from environment variables using `${VAR_NAME}` syntax.

### Key Thresholds

```yaml
thresholds:
  min_accuracy: 0.95          # Minimum overall accuracy
  max_false_negative_rate: 0.02   # ← Most critical: missed safety events
  max_false_positive_rate: 0.10
  min_f1_score: 0.93
  min_precision: 0.90
  min_recall: 0.98            # High recall = few missed detections
  regression_tolerance: 0.02  # Max allowed drop vs baseline
```

> **Why is `max_false_negative_rate` so strict?** In safety-critical AI, a false negative means a real danger that was silently missed. Even a 2% FNR means 1 in 50 genuine threats go undetected — unacceptable for production safety systems.

### Environment Variables

| Variable | Description |
|----------|-------------|
| `JIRA_SERVER_URL` | Jira instance URL |
| `JIRA_PROJECT_KEY` | Target project key |
| `JIRA_USERNAME` | Jira account email |
| `JIRA_API_TOKEN` | Jira API token ([generate here](https://id.atlassian.com/manage-profile/security/api-tokens)) |
| `JIRA_ASSIGNEE` | Account ID to assign tickets |

---

## 🧪 Testing

```bash
# Run all 62 tests
PYTHONPATH=. python3 tests/test_all.py

# Run individual test classes
PYTHONPATH=. python3 -m unittest tests.test_all.TestSafetyMetricValidator -v
PYTHONPATH=. python3 -m unittest tests.test_all.TestFullPipelineIntegration -v

# With pytest (when available)
PYTHONPATH=. pytest tests/test_all.py -v
PYTHONPATH=. pytest tests/unit/ tests/integration/ -v --cov=src
```

### Test Results Summary

```
Ran 62 tests in 2.9s

✅ TestPipelineConfig         — 9 tests
✅ TestDetectionResult        — 6 tests
✅ TestModelMetrics           — 6 tests
✅ TestBaselineSafetyModel    — 6 tests
✅ TestEdgeCaseDataLoader     — 9 tests
✅ TestThresholdValidator     — 4 tests
✅ TestSafetyMetricValidator  — 6 tests
✅ TestJiraClientDryRun       — 2 tests
✅ TestFalseNegativeReporter  — 4 tests
✅ TestReportGenerator        — 7 tests
✅ TestFullPipelineIntegration — 3 tests

OK — 62 PASSED
```

---

## 🔄 Pipeline Workflow

```
Developer runs: git push
        ↓
[pre-push Git Hook]
        ↓
[Load Config + Models]
  ├─ Baseline Model (Gold Standard)
  └─ Candidate Model (new version)
        ↓
[Edge Case Evaluation]
  ├─ low_light          (33 samples)
  ├─ occlusion          (33 samples)
  ├─ motion_blur        (33 samples)
  ├─ weather_conditions (34 samples)
  ├─ crowded_scenes     (33 samples)
  └─ partial_visibility (34 samples)
        ↓
[Threshold Validation]
  ├─ accuracy          ≥ 0.95?
  ├─ false_neg_rate    ≤ 0.02?  ← Safety-critical
  ├─ false_pos_rate    ≤ 0.10?
  ├─ f1_score          ≥ 0.93?
  ├─ precision         ≥ 0.90?
  ├─ recall            ≥ 0.98?
  └─ regression vs baseline ≤ 2%?
        ↓
[False Negative Reporting] (if any FNs found)
  └─ Jira: HIGH-PRIORITY Bug ticket per FN
        ↓
[Report Generation]
  ├─ reports/validation_{run_id}.json
  ├─ reports/validation_{run_id}.html
  └─ reports/validation_{run_id}_junit.xml
        ↓
  PASS → Push allowed ✅
  FAIL → Push blocked ❌
```

---

## 📊 Sample Output

```
============================================================
MLOps Safety Metric Validation Pipeline — Starting
============================================================
Pipeline: safety-metric-validation v1.0.0
Dataset: 200 samples across 6 categories

--- Threshold Results ---
✅ accuracy: 0.9650 >= 0.95
✅ false_negative_rate: 0.0120 <= 0.02
✅ false_positive_rate: 0.0450 <= 0.10
✅ f1_score: 0.9480 >= 0.93
✅ precision: 0.9600 >= 0.90
✅ recall: 0.9880 >= 0.98

--- Edge Case Category Breakdown ---
  low_light             accuracy=0.9412 FNR=0.0000 FN=0
  occlusion             accuracy=0.9706 FNR=0.0000 FN=0
  motion_blur           accuracy=0.9394 FNR=0.0909 FN=1
  weather_conditions    accuracy=0.9697 FNR=0.0000 FN=0
  crowded_scenes        accuracy=0.9697 FNR=0.0000 FN=0
  partial_visibility    accuracy=0.9706 FNR=0.0000 FN=0

============================================================
✅ PASSED | Accuracy=0.9650 | FNR=0.0120 | F1=0.9480 | Duration=0.3s
============================================================
```

---

## 🔌 Jira Integration

When false negatives are detected, the pipeline automatically creates Jira tickets:

**Ticket structure:**
```
Summary: [FALSE NEGATIVE] Safety event missed — Frame frame_0123 | Category: occlusion | Run: abc12345

Priority: Highest
Type: Bug
Labels: false-negative, safety-critical, mlops-auto

Description:
=== AUTOMATED FALSE NEGATIVE REPORT ===
Run ID:          abc12345
Model:           CandidateSafetyModel v2.0.0
Frame ID:        frame_0123
Edge Case Type:  occlusion
Confidence:      0.2841
Predicted Label: 0 (SAFE — INCORRECT)
Ground Truth:    1 (SAFETY EVENT)
...
```

---

## 🏭 CI/CD — GitHub Actions

The pipeline runs automatically on every push and pull request:

| Job | Trigger | What it does |
|-----|---------|--------------|
| `lint-and-format` | All pushes | flake8, black, isort |
| `unit-tests` | After lint | 62 unit tests + coverage |
| `integration-tests` | After unit tests | End-to-end component tests |
| `safety-validation` | After integration | Full model validation |
| `publish-results` | Main branch only | Deploy HTML report to Pages |

PR comments are automatically posted with validation results.

**Required Secrets** (Settings → Secrets → Actions):
- `JIRA_SERVER_URL`
- `JIRA_PROJECT_KEY`
- `JIRA_USERNAME`
- `JIRA_API_TOKEN`
- `JIRA_ASSIGNEE`

---

## 🔧 Extending the Pipeline

### Adding a Real Model

Replace the mock `BaselineSafetyModel` or `CandidateSafetyModel` with your actual model:

```python
# src/models/safety_model.py

class MyProductionModel(SafetyModelInterface):
    def __init__(self, model_path: str):
        import torch
        self._model = torch.load(model_path)
        self._model.eval()

    def predict(self, frame_data: np.ndarray, frame_id: str) -> DetectionResult:
        tensor = preprocess(frame_data)
        with torch.no_grad():
            output = self._model(tensor)
        predicted = output.argmax().item()
        confidence = output.softmax(dim=-1).max().item()
        return DetectionResult(
            frame_id=frame_id,
            predicted_label=predicted,
            confidence=confidence,
        )
```

### Adding a New Threshold

In `configs/pipeline_config.yaml`:
```yaml
thresholds:
  min_auc_roc: 0.97  # new threshold
```

In `src/validators/safety_validator.py`, add to `ThresholdValidator.validate_all()`:
```python
"auc_roc": self._check("auc_roc", metrics.auc_roc, self._thresholds.get("min_auc_roc", 0.97), "min"),
```

### Adding a Real Video Dataset

Replace the synthetic data loader by populating `tests/fixtures/edge_case_videos/` with `.npy` frame files and creating `tests/fixtures/edge_case_metadata.json`:

```json
[
  {
    "sample_id": "video_001_frame_042",
    "category": "low_light",
    "ground_truth": 1,
    "resolution": "1920x1080",
    "fps": 30,
    "source": "production_incident_2024"
  }
]
```

---

## 📋 Requirements

- Python 3.9+
- numpy >= 1.24.0
- PyYAML >= 6.0.1
- requests >= 2.31.0

**Optional (for real model inference):**
- torch >= 2.0.0
- onnxruntime >= 1.16.0

---

## 📄 License

MIT License — see [LICENSE](LICENSE) file.

---

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-enhancement`
3. Commit your changes: `git commit -m "feat: add X"`
4. Push to the branch: `git push origin feature/my-enhancement`
5. Open a Pull Request — the CI/CD pipeline will automatically validate your changes

---

## 📬 Contact

For questions about this pipeline, open a GitHub Issue or contact the AI Safety team.
