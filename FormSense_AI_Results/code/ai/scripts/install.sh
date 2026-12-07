#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[test]'
python scripts/download_models.py pose
python -m pytest -q
printf '\nInstalled. Run: source .venv/bin/activate; formsense-ai serve\n'
