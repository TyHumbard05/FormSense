#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -e .venv/bin/activate ]]; then echo 'Install core AI first: bash scripts/install.sh'; exit 1; fi
source .venv/bin/activate
# Standard PyTorch package; choose matching CUDA wheel per pytorch.org if this is CPU-only.
python -m pip install -e '.[train]'
python - <<'PY'
import torch
print('Torch:',torch.__version__,'CUDA available:',torch.cuda.is_available())
if torch.cuda.is_available(): print('GPU:',torch.cuda.get_device_name(0))
else: print('No CUDA device. Check nvidia-smi and your PyTorch wheel if GPU was expected.')
PY
