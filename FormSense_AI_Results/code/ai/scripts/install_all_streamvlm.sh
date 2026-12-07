#!/usr/bin/env bash
# Install ALL requested model assets and the official Qualcomm inference environment.
# Run on Ubuntu Linux or WSL2 Ubuntu; Docker + NVIDIA Container Toolkit required for Qualcomm.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
ASSET_DIR="${FORMSENSE_ASSET_DIR:-$ROOT/models/qualcomm}"
ACCEPT=0
SKIP_DOCKER=0
for arg in "$@"; do
  case "$arg" in
    --accept-licenses) ACCEPT=1 ;;
    --skip-docker) SKIP_DOCKER=1 ;;
    *) echo "Unknown argument: $arg"; exit 2 ;;
  esac
done
if [[ "$ACCEPT" -ne 1 ]]; then
  echo 'Read the QEVD data license, official FitCoach code/model terms, and Meta Llama 2 license first.'
  echo 'Then rerun with --accept-licenses. Gated Llama 2 access must be granted to your HF account.'
  exit 2
fi
for tool in python3 git curl tar; do command -v "$tool" >/dev/null || { echo "Missing: $tool";exit 2; };done
mkdir -p "$ASSET_DIR" "$ROOT/external" "$ROOT/output"
ASSET_DIR="$(cd "$ASSET_DIR" && pwd)"
printf '%s\n' "Assets will be saved to $ASSET_DIR" "Checking storage..."
df -h "$ASSET_DIR"

# Independent venv: existing core works without Qualcomm research dependencies.
echo '=== Install pretrained MediaPipe + FormSense engine ==='
bash scripts/install.sh
"$ROOT/.venv/bin/python" scripts/download_models.py pose

# Independent dependency environment for HF gated model downloads.
echo '=== Create model-download environment ==='
python3 -m venv "$ROOT/.assets-venv"
"$ROOT/.assets-venv/bin/python" -m pip install -U 'huggingface_hub>=0.27,<2' 'requests>=2.31'

REPO="$ROOT/external/FitCoach"
echo '=== Clone exact upstream Qualcomm implementation ==='
if [[ -d "$REPO/.git" ]]; then
  git -C "$REPO" fetch --tags --depth=1 origin main
else
  git clone --depth=1 https://github.com/Qualcomm-AI-research/FitCoach.git "$REPO"
fi

# Download model archives and Meta gated Llama 2 to persistent user folder.
"$ROOT/.assets-venv/bin/python" scripts/streamvlm_assets.py download --destination "$ASSET_DIR" --accept-licenses
"$ROOT/.assets-venv/bin/python" scripts/streamvlm_assets.py verify --destination "$ASSET_DIR"

if [[ "$SKIP_DOCKER" == 0 ]]; then
  echo '=== Build official Qualcomm Docker environment ==='
  command -v docker >/dev/null || { echo 'Docker missing. Install Docker Engine and NVIDIA Container Toolkit (or Docker Desktop with WSL2 GPU support).'; exit 2; }
  docker info >/dev/null || { echo 'Docker daemon unavailable. Start Docker / Docker Desktop.'; exit 2; }
  # The docker build uses Qualcomm's original pinned dependencies, not the MediaPipe venv.
  (cd "$REPO" && docker build -f docker/Dockerfile -t formsense-fitcoach-upstream:latest .)
  echo '=== Test NVIDIA GPU passthrough ==='
  docker run --rm --runtime=nvidia -e NVIDIA_VISIBLE_DEVICES=nvidia.com/gpu=all --entrypoint python formsense-fitcoach-upstream:latest -c \
    'import torch; print("CUDA visible:",torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else "NO CUDA")'
fi
printf '\nINSTALL FINISHED.\n'
printf 'Test with: bash scripts/run_streamvlm_video.sh /absolute/path/to/video.mp4 squat output/mytest --device auto\n'
printf 'Core API: .venv/bin/formsense-ai serve --host 127.0.0.1 --port 8008\n'
printf 'If CUDA OOM, rerun with --device cpu (very slow; 128GB RAM recommended).\n'
