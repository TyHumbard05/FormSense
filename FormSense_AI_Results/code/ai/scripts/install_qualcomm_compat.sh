#!/usr/bin/env bash
# FormSense: install a compatible Qualcomm inference container without re-downloading any checkpoints.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
REPO="$ROOT/external/FitCoach"
IMAGE=formsense-fitcoach-upstream:latest
if [[ ! -f "$REPO/src/model_helpers.py" ]]; then
  echo "Missing $REPO: first run the model installer (the files should already be downloaded)." >&2;exit 2
fi
for cmd in docker nvidia-smi;do command -v "$cmd" >/dev/null || { echo "Missing $cmd" >&2;exit 2; };done
if ! docker info >/dev/null 2>&1;then
  echo "Docker is unavailable to your user; check Docker daemon and group access." >&2;exit 2
fi
if [[ -x .venv/bin/python ]];then .venv/bin/python scripts/streamvlm_assets.py verify --destination "${FORMSENSE_ASSET_DIR:-$ROOT/models/qualcomm}";fi
# Qualcomm's original Dockerfile references a removed PyTorch 2.0.0 runtime image and
# may fail on modern CUDA/Conda repos. This additive Dockerfile leaves their source unmodified.
cat > "$REPO/docker/Dockerfile.formsense" <<'DOCKER'
FROM pytorch/pytorch:2.0.1-cuda11.7-cudnn8-runtime
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/fitcoach
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg libgl1 libglib2.0-0 libsm6 libxext6 ca-certificates git && \
    rm -rf /var/lib/apt/lists/*
# Versions consistent with Qualcomm's 2024 research code. Arrow/FSSpec are pinned
# to avoid modern APIs that break datasets 2.14.x. The custom LLaMA uses regular
# attention when FlashAttention is not installed; compiling FA is not required.
RUN python -m pip install --no-cache-dir \
    'numpy==1.24.4' 'PyYAML==6.0.1' 'pyarrow==12.0.1' 'fsspec==2023.9.2' \
    'huggingface-hub==0.19.4' 'transformers==4.36.0' 'accelerate==0.24.1' \
    'peft==0.5.0' 'datasets==2.14.6' 'evaluate==0.4.1' \
    'opencv-python-headless==4.9.0.80' 'sentencepiece==0.2.0' \
    'safetensors>=0.4.1,<0.5' 'tqdm>=4.65' 'rouge-score==0.1.2' 'bert-score==0.3.13' 'cmake' 'lit' && \
    python -m pip check
COPY . /fitcoach
WORKDIR /fitcoach
DOCKER

echo "=== Building Qualcomm-compatible Docker image ==="
# BuildKit output is saved to a durable log. Keep the existing source and downloaded models.
mkdir -p "$ROOT/output"
set +e
(cd "$REPO" && DOCKER_BUILDKIT=1 docker build --progress=plain -f docker/Dockerfile.formsense -t "$IMAGE" .) 2>&1 | tee "$ROOT/output/docker-compat-build.log"
rc=${PIPESTATUS[0]}
set -e
if (( rc != 0 ));then
  echo "Docker build failed (exit $rc). Review $ROOT/output/docker-compat-build.log" >&2
  exit "$rc"
fi

echo "=== Checking NVIDIA GPU inside Docker ==="
docker run --rm -i --runtime=nvidia -e NVIDIA_VISIBLE_DEVICES=nvidia.com/gpu=all --ipc=host "$IMAGE" python - <<'PY'
import torch, torchvision, transformers, peft, datasets, cv2, yaml
from src.model_helpers import make_model
from src.vision_modules.vision_model import Hypermodel
print('IMAGE IMPORTS PASS')
print('torch',torch.__version__,'CUDA',torch.cuda.is_available(),flush=True)
if not torch.cuda.is_available():raise SystemExit('NVIDIA GPU is not visible inside Docker')
print('GPU',torch.cuda.get_device_name(0),flush=True)
PY
# One more verification with a command instead of a heredoc to work on Docker versions
# that do not pass stdin without -i.
docker run --rm --runtime=nvidia -e NVIDIA_VISIBLE_DEVICES=nvidia.com/gpu=all --ipc=host "$IMAGE" python -c \
  'import torch; from src.model_helpers import make_model; print("QUALCOMM ENV OK", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "NO GPU")'
echo 'DOCKER COMPAT INSTALL COMPLETE: formsense-fitcoach-upstream:latest'
