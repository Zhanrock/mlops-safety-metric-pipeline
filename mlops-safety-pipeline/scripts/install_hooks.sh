#!/usr/bin/env bash
# =============================================================================
# Install Git Hooks — MLOps Safety Pipeline
# =============================================================================
# Run this once after cloning the repository to install Git hooks.
#
# Usage:
#   chmod +x scripts/install_hooks.sh
#   ./scripts/install_hooks.sh
# =============================================================================

set -euo pipefail

HOOKS_DIR=".git/hooks"
SOURCE_DIR="hooks"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

echo ""
echo "Installing MLOps Safety Pipeline Git hooks..."
echo ""

# Check we're in the repo root
if [ ! -d ".git" ]; then
  echo "ERROR: Must be run from the repository root directory."
  exit 1
fi

# Install pre-push hook
if [ -f "${SOURCE_DIR}/pre-push" ]; then
  cp "${SOURCE_DIR}/pre-push" "${HOOKS_DIR}/pre-push"
  chmod +x "${HOOKS_DIR}/pre-push"
  echo -e "  ${GREEN}✅ pre-push hook installed${NC}"
fi

# Install pre-commit hook
if [ -f "${SOURCE_DIR}/pre-commit" ]; then
  cp "${SOURCE_DIR}/pre-commit" "${HOOKS_DIR}/pre-commit"
  chmod +x "${HOOKS_DIR}/pre-commit"
  echo -e "  ${GREEN}✅ pre-commit hook installed${NC}"
fi

echo ""
echo -e "${GREEN}Git hooks installed successfully.${NC}"
echo ""
echo -e "${YELLOW}Note:${YELLOW} Hooks will now run automatically on 'git commit' and 'git push'."
echo "To skip hooks in an emergency: git push --no-verify"
echo ""
