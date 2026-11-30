#!/usr/bin/env bash
# Runs once, when the codespace is created: the same tools as the SETUP pages, parts 1 and 2.
set -euo pipefail

echo "== Installing uv"
curl -LsSf https://astral.sh/uv/install.sh | sh

echo "== Installing the lab's packages (uv sync)"
"$HOME/.local/bin/uv" sync

echo "== Installing Claude Code"
curl -fsSL https://claude.ai/install.sh | bash

echo "== Done. Open CODESPACES.md, step 4, to check it."
