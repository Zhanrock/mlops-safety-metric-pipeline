#!/usr/bin/env bash
# =============================================================================
# Run Validation Pipeline — Quick Start Script
# =============================================================================
set -euo pipefail

cd "$(dirname "$0")/.."

echo "Setting up virtual environment..."
python3 -m venv .venv 2>/dev/null || true
source .venv/bin/activate 2>/dev/null || true

echo "Installing dependencies..."
pip install -r requirements.txt -q

echo ""
echo "Running Safety Metric Validation Pipeline..."
echo ""

python3 -m src.pipeline.runner --skip-jira "$@"
