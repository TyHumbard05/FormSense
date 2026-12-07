#!/usr/bin/env bash
# Build Qualcomm inference dependencies, fetch independent test videos and run both AIs.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
for cmd in ffmpeg docker nvidia-smi;do
  command -v "$cmd" >/dev/null || { echo "Missing $cmd. On Pop!_OS: sudo apt install ffmpeg docker.io";exit 2; }
done
if [[ ! -x "$ROOT/.assets-venv/bin/python" ]];then
  echo 'Missing .assets-venv. You must first run the original model installer.' >&2;exit 2
fi
if [[ ! -f "${FORMSENSE_ASSET_DIR:-$ROOT/models/qualcomm}/asset_paths.json" ]];then
  echo 'Qualcomm model checkpoints missing. Run scripts/install_all_streamvlm.sh --accept-licenses first.' >&2;exit 2
fi
bash scripts/install_qualcomm_compat.sh
"$ROOT/.assets-venv/bin/python" -m pip install -U 'requests>=2.31,<3' 'remotezip>=0.12,<1'
echo '=== Three independent MM-Fit test sets, with exercise and rep labels ==='
"$ROOT/.assets-venv/bin/python" scripts/test_mmfit.py "$@"
