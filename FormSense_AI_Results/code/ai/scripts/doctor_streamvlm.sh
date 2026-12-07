#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
echo '=== HOST SYSTEM ==='
command -v nvidia-smi >/dev/null && nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv || true
free -h || true
df -h .
echo '=== MEDIAPIPE ==='
if [[ -x .venv/bin/python ]]; then .venv/bin/python scripts/doctor.py;else echo 'Not installed';fi
echo '=== STREAM-VLM ASSETS ==='
D="${FORMSENSE_ASSET_DIR:-$PWD/models/qualcomm}"
if [[ -f "$D/asset_paths.json" ]]; then .venv/bin/python scripts/streamvlm_assets.py verify --destination "$D"; else echo 'Models not installed';fi
echo '=== DOCKER ==='
if command -v docker >/dev/null; then
  docker info --format '{{.ServerVersion}}' || true
  docker images formsense-fitcoach-upstream:latest || true
else echo 'Docker not installed';fi
