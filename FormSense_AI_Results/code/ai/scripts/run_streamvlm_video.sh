#!/usr/bin/env bash
# Run real pretrained Stream-VLM + real MediaPipe and combine results in JSON/MP4.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
if [[ "$#" -lt 3 ]]; then
  echo 'Usage: bash scripts/run_streamvlm_video.sh /absolute/video.mp4 squat output/example [--device auto|cuda|hybrid|cpu]'
  exit 2
fi
INPUT="$(realpath "$1")";EXERCISE="$2";OUT="$3";shift 3
MODE=auto
while (($#)); do
  case "$1" in
    --device) MODE="${2:?device missing}"; shift 2;;
    *) echo "Unrecognized option $1"; exit 2;;
  esac
done
[[ "$MODE" =~ ^(auto|cuda|hybrid|cpu)$ ]] || { echo 'device must be auto, cuda, or cpu';exit 2; }
[[ -f "$INPUT" ]] || { echo "Missing video: $INPUT";exit 2; }
command -v docker >/dev/null || { echo 'Docker required for upstream Stream-VLM';exit 2; }
OUT="$(mkdir -p "$OUT" && cd "$OUT" && pwd)"
ASSET_DIR="${FORMSENSE_ASSET_DIR:-$ROOT/models/qualcomm}"
ASSET_DIR="$(cd "$ASSET_DIR" && pwd)"
[[ -f "$ASSET_DIR/asset_paths.json" ]] || { echo 'Install models first with install_all_streamvlm.sh';exit 2; }
"$ROOT/.venv/bin/python" scripts/streamvlm_assets.py verify --destination "$ASSET_DIR"

# Run lightweight MediaPipe independently, so its output survives a Qualcomm OOM.
echo '=== MediaPipe joint tracking, angles, experimental repetitions ==='
"$ROOT/.venv/bin/formsense-ai" analyze-video "$INPUT" --exercise "$EXERCISE" --out "$OUT/pose" --overlay

# The upstream extractor expects numeric file stems and timestamp sidecars.
WORK="$OUT/upstream_work"
"$ROOT/.venv/bin/python" scripts/qualcomm_prepare_video.py "$INPUT" "$WORK"

IMAGE=formsense-fitcoach-upstream:latest
dock=(docker run --rm --runtime=nvidia -e NVIDIA_VISIBLE_DEVICES=nvidia.com/gpu=all --ipc=host --shm-size=8g \
  -v "$ROOT/external/FitCoach:/fitcoach:ro" \
  -v "$ROOT/scripts:/formsense-scripts:ro" \
  -v "$ASSET_DIR:/models:ro" \
  -v "$OUT:/workspace" \
  -w /fitcoach -e PYTHONPATH=/fitcoach "$IMAGE")

EFF_DIR="$($ROOT/.assets-venv/bin/python - "$ASSET_DIR/asset_paths.json" <<'PY'
import json,sys,os
p=json.load(open(sys.argv[1]));print('/models/'+os.path.relpath(p['efficientnet_dir'],os.path.dirname(sys.argv[1])))
PY
)"
CHECKPOINT="$($ROOT/.assets-venv/bin/python - "$ASSET_DIR/asset_paths.json" <<'PY'
import json,sys,os
p=json.load(open(sys.argv[1]));print('/models/'+os.path.relpath(p['streamvlm_checkpoint'],os.path.dirname(sys.argv[1])))
PY
)"

echo '=== Validating Qualcomm feature cache ==='
"$ROOT/.venv/bin/python" - "$WORK" <<'PY_FIT_CACHE'
from pathlib import Path
import sys
import numpy as np

work = Path(sys.argv[1])

source = np.load(
    work / "9999_timestamps.npy",
    allow_pickle=False
)

if (
    source.ndim != 1
    or len(source) < 16
    or not np.all(np.diff(source) > 0)
):
    raise SystemExit("Invalid video timestamps")

duration = (source[-1] - source[0]) / 1e9

if not 1.0 < duration < 36000:
    raise SystemExit(
        f"Incorrect timestamp units: {duration} seconds"
    )

print(
    f"Video timestamps valid: "
    f"{len(source)} frames, {duration:.2f} seconds"
)

directory = work / "efficientnet_features"
features = directory / "9999_features.npy"
timestamps = directory / "9999_timestamps.npy"

try:
    x = np.load(
        features, mmap_mode="r", allow_pickle=False
    )
    t = np.load(
        timestamps, allow_pickle=False
    )

    valid = (
        x.ndim == 4
        and len(x) >= 2
        and t.ndim == 1
        and len(t) == len(x)
    )

except (OSError, ValueError, EOFError, FileNotFoundError):
    valid = False

if valid:
    print("VALID CACHED FEATURES:", x.shape)
else:
    features.unlink(missing_ok=True)
    timestamps.unlink(missing_ok=True)
    print("Removed broken feature cache.")
    print("Qualcomm will extract fresh features.")
PY_FIT_CACHE

echo '=== Extracting real Qualcomm 3D CNN visual features ==='
if [[ ! -s "$WORK/efficientnet_features/9999_features.npy" ]]; then
  "${dock[@]}" python scripts/extract_efficientnet_features.py \
    --data_dir /workspace/upstream_work --model_dir "$EFF_DIR"
fi

case "$EXERCISE" in
  squat) PROMPT='squats';;
  bicep-curl) PROMPT='bicep curls';;
  shoulder-raise) PROMPT='shoulder raises';;
  *) PROMPT="$EXERCISE";;
esac

run_model() {
  local dev="$1"
  echo "=== Running original Qualcomm Stream-VLM on $dev ==="
  "${dock[@]}" python /formsense-scripts/streamvlm_infer.py \
    --device "$dev" --llama-dir /models/llama2 --checkpoint "$CHECKPOINT" \
    --features /workspace/upstream_work/efficientnet_features/9999_features.npy \
    --timestamps /workspace/upstream_work/efficientnet_features/9999_timestamps.npy \
    --exercise "$PROMPT" --output /workspace/streamvlm.json
}

if [[ "$MODE" == auto ]]; then
  set +e
  run_model cuda
  rc=$?
  set -e
  if [[ "$rc" == 42 ]]; then
    echo 'CUDA out of memory; attempting experimental GPU+CPU layer offload.'
    set +e
    run_model hybrid
    hybrid_rc=$?
    set -e
    if [[ "$hybrid_rc" != 0 ]]; then
      echo "Hybrid offloading failed (exit $hybrid_rc). Retrying true Stream-VLM entirely on CPU."
      run_model cpu
    fi
  elif [[ "$rc" != 0 ]]; then
    echo "CUDA failed (exit $rc); this is NOT necessarily a memory error. See trace above.";exit "$rc"
  fi
else
  run_model "$MODE"
fi
"$ROOT/.venv/bin/python" scripts/streamvlm_merge.py "$OUT/pose/analysis.json" "$OUT/streamvlm.json" "$OUT/report.json"
echo "DONE. Open $OUT/report.json and $OUT/pose/annotated.mp4"
