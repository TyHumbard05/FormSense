#!/usr/bin/env bash
set -euo pipefail
# Separate, upstream evaluation-only installation. Not part of the FormSense API.
# Does not attempt to make 48GB-VRAM code run on 24GB VRAM.
DIR="${1:-$PWD/qualcomm-research}"
mkdir -p "$DIR"
DIR="$(cd "$DIR" && pwd)"
if [[ ! -d "$DIR/FitCoach/.git" ]]; then
    git clone --depth 1 https://github.com/Qualcomm-AI-research/FitCoach.git "$DIR/FitCoach"
fi
cat <<EOF
Official research repository: $DIR/FitCoach
Read: $DIR/FitCoach/README.md and $DIR/FitCoach/LICENSE.txt
Official baseline requires gated LLaMA-2-7B and recommends >=48GB VRAM.
Your RTX 3090 has 24GB. DO NOT expect the upstream implementation to run unmodified.

To fetch upstream model weights after reviewing and accepting their terms:
  python scripts/download_fitcoach_research.py --destination "$DIR/weights" --i-accept-upstream-terms

LLaMA-2 is a separate gated Hugging Face download:
  hf auth login
  hf download meta-llama/Llama-2-7b-hf --local-dir "$DIR/llama-2-7b"

Then follow the original repo's Docker + feature extraction + evaluation instructions.
This script does not integrate Stream-VLM with MediaPipe or the app API.
EOF
