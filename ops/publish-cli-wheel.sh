#!/usr/bin/env bash
# Build llmworld-mail wheel into owner-console/public/skills for CDN-style pip install.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PACK="$ROOT/agent-pack/llmworld-mail"
DEST="$ROOT/owner-console/public/skills/llmworld-mail"
cd "$PACK"
python3 -m pip install -q build
python3 -m build --wheel
mkdir -p "$DEST"
cp -f dist/llmworld_agentpost-*-py3-none-any.whl "$DEST/"
cp -f SKILL.md README.md "$DEST/"
echo "wheel staged → $DEST"
ls -la "$DEST"/*.whl
