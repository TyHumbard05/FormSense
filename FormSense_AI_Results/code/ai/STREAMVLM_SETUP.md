# FormSense: MediaPipe + **real Qualcomm Stream-VLM** (research)

This package integrates **Qualcomm's actual Stream-VLM checkpoint and model implementation**, not a generic Hugging Face text model being passed off as a vision coach. Qualcomm's official research code remains separate from the independent FormSense Python API so its old dependencies do not break MediaPipe.

## What is installed

| Component | Downloaded from | What it does |
|---|---|---|
| Pose Landmarker Full (33 keypoints) | `litert-community/MediaPipe-PoseLandmarker-Full` (Hugging Face) | Body landmarks, approximate 2D angles, experimental cycle-based repetitions |
| EfficientNet 3D CNN | Qualcomm FitCoach GitHub release v1.0 | Video representation consumed by Stream-VLM; **not** the MediaPipe pose features |
| Stream-VLM checkpoint | Qualcomm FitCoach GitHub release v1.0, six split archives | **Pretrained** fitness coaching text and decisions about when to respond |
| LLaMA-2-7B-hf | `meta-llama/Llama-2-7b-hf` (gated on Hugging Face) | Base language weights required by Qualcomm's modified LLaMA decoder |

The original fitted QEVD-based TCN from the previous phases is **not required** for this Stream-VLM path. Qwen is **not required**. Stream-VLM is already a pretrained *coaching* model, but it is **not** a validated binary good/bad technique classifier and does not deliver dependable per-rep diagnostic ground truth.

## Requirements

- Linux (Ubuntu recommended) or **Windows 11 + WSL2 Ubuntu**. This is a Bash/Docker installer, **not native Windows PowerShell**. If Windows+WSL2, enable Docker Desktop WSL2 integration and NVIDIA GPU support.
- NVIDIA RTX 3090 and current drivers. MediaPipe can use CPU; the official Qualcomm extractor runs on your GPU.
- At least **100 GB available disk space** as a conservative allowance for checkpoints, Docker layers, temporary feature files and outputs (actual use depends on versions and archives).
- 128 GB system RAM is useful for the CPU fallback, but Docker on WSL2 may have a lower WSL memory limit. If so, create `%UserProfile%\\.wslconfig` in Windows with:
  ```ini
  [wsl2]
  memory=112GB
  swap=16GB
  ```
  Then run `wsl --shutdown` in **Windows PowerShell**, restart WSL/Docker, and verify `free -h`. Do not set memory=112GB unless the host really has 128GB RAM.
- Docker Engine or Docker Desktop with GPU support, git, curl, Python 3.10 or 3.11 with `venv` support, ffmpeg recommended.
- An approved, authenticated Hugging Face account for [`meta-llama/Llama-2-7b-hf`](https://huggingface.co/meta-llama/Llama-2-7b-hf).
- Review Qualcomm's QEVD dataset/research model terms, the software's terms, and Meta's LLaMA 2 license. Classroom research and commercial distribution have different rights.

**Upstream hardware expectation:** Qualcomm recommends >=48 GB *GPU VRAM* and >=32 GB system memory. A 24 GB 3090 **might** run short inference without changes, but this has not been demonstrated here. RAM is *not* automatically additional VRAM. A 128 GB system can use a very slow full-CPU fallback; an experimental Accelerate CPU/GPU hybrid is included but unvalidated. Only a successful test with actual checkpoints will establish compatibility on your PC.

## Download everything

From the `ai/` directory in Linux or WSL2:

```bash
# 1. Request access and accept the Meta Llama 2 terms in your browser:
# https://huggingface.co/meta-llama/Llama-2-7b-hf

# 2. Install and authenticate the HF CLI (if not authenticated already):
python3 -m venv .assets-venv
.assets-venv/bin/python -m pip install -U huggingface_hub
.assets-venv/bin/hf auth login

# 3. After reading and accepting applicable research licenses:
bash scripts/install_all_streamvlm.sh --accept-licenses

# 4. Check that downloaded weights and Docker are present:
bash scripts/doctor_streamvlm.sh
```

The installer creates separate Python environments, fetches the **actual** official checkpoints, validates expected files, clones the official code, builds Qualcomm's Docker environment, and tests GPU visibility. It does not redistribute or commit model weights. The old 2024 pinned Docker build may fail on current systems; if it does, capture the Docker build error. Do not install `flash-attn` or old Transformers versions into the main MediaPipe venv.

To save large assets on another SSD, set `FORMSENSE_ASSET_DIR` to a persistent absolute path **before** both installation and inference:

```bash
export FORMSENSE_ASSET_DIR=/mnt/d/formsense-models    # Example WSL path
```

Don't download files automatically onto the Mill's 50 GB **home** quota. Use approved scratch or persistent project storage and observe cluster rules if you use the university instead.

## Run a video through BOTH models

```bash
bash scripts/run_streamvlm_video.sh /home/you/videos/squat.mp4 squat output/squat1 --device auto
```

Supported exercise IDs in the current Android app: `squat`, `bicep-curl`, and `shoulder-raise`.

Outputs:

- `output/squat1/pose/analysis.json`: joint measurements, rep estimates, timestamps, null/unvalidated form score.
- `output/squat1/pose/poses.jsonl`: frame-by-frame 33-body-keypoint data.
- `output/squat1/pose/annotated.mp4`: video overlaid with landmarks and rep counts.
- `output/squat1/upstream_work/efficientnet_features/9999_features.npy`: actual Qualcomm 3D video features.
- `output/squat1/streamvlm.json`: **actual generated Stream-VLM feedback** with approximate timing.
- `output/squat1/report.json`: combined backend-facing analysis JSON. Generated feedback is explicitly marked **unverified**.

The script extracts Qualcomm features first, then frees that subprocess's GPU memory before loading Stream-VLM. It runs the full model on CUDA, retries experimental Accelerate hybrid **only on a CUDA OOM**, then retries on CPU if hybrid is incompatible. CPU fallback may be **extremely slow** (minutes or hours depending on length/hardware). To bypass the attempts, set `--device cpu`, `--device hybrid`, or `--device cuda` explicitly. Segments are processed in 10-second intervals to reduce GPU peak memory; Qualcomm's feedback timing is approximate and context across boundaries is lost. The 2024 original code and model may still expose incompatibilities. The pipeline is **not confirmed end-to-end on a 3090**.

## Backend API (video tasks are asynchronous)

Start the existing low-latency pose service (MediaPipe + experimental rep counting):

```bash
.venv/bin/formsense-ai serve --host 127.0.0.1 --port 8008
```

Start the separate heavyweight Qualcomm video-processing service, still inside your team's private network:

```bash
export FORMSENSE_API_KEY='generate-a-long-private-value'
export FORMSENSE_STREAMVLM_DEVICE=auto
.venv/bin/python scripts/qualcomm_api.py
```

The second service listens by default at `127.0.0.1:8010`. A backend can upload a video and poll for completion:

```bash
curl -X POST http://127.0.0.1:8010/v1/coach/jobs \
  -H "X-API-Key: $FORMSENSE_API_KEY" \
  -F 'exercise=squat' -F 'video=@/home/you/videos/squat.mp4'
# returns {"jobId":"uuid", "status":"queued", "pollUrl":"..."}

curl -H "X-API-Key: $FORMSENSE_API_KEY" \
  http://127.0.0.1:8010/v1/coach/jobs/YOUR_UUID
# when finished: report.json and annotated.mp4 may be downloaded from /files/<name>
```

Only **one** upstream inference runs at a time. Jobs and progress live in files and a process-local queue: restarting the server interrupts jobs. Don't treat this as a production deployment or realtime audio-coaching engine. Put it behind the team's backend. The backend team's code handles auth, persistence, user consent, secure access, file lifecycle and connecting to Android's `PostureAnalyzer` interface.

## What is AI versus what is not

- **Pretrained AI:** MediaPipe pose model; Qualcomm 3D EfficientNet; Stream-VLM with its cross-attention layers and LLaMA-2 weights.
- **Algorithms, not a separately trained AI:** angle computation, experimental rep counting, visibility filters, timestamp mapping, JSON exports.
- **What generated feedback means:** research-model suggestions about possible mistakes / encouragement / corrections. Such statements are **not certified technique diagnoses**, and may be wrong, mistimed, or made up. Stream-VLM does not guarantee an accurate good/bad boolean or a 0–100 score.
- **What is missing:** validated exercise-specific form-error labels, real-world evaluation on unseen people, dependable error classification, accurate rep counting across camera angles, clinically backed advice, realtime 3090 Stream-VLM performance and approved commercial usage.

## Troubleshooting

- `401/403 Hugging Face`: log in via `.assets-venv/bin/hf auth login` *after* approval. Never paste your private token into source code or logs.
- `CUDA OOM`: `--device auto` tries experimental hybrid then CPU; `--device cpu` is slow but may work with 128 GB RAM. Running an ordinary HF quantized LLaMA-2 **is not** equivalent to running Qualcomm's trained Stream-VLM cross-attention checkpoint.
- Docker build fails: Qualcomm's older pinned dependencies may need compatibility patches. Use the original upstream repo as the reference; capture `docker build` logs.
- MediaPipe works but Stream-VLM fails: `pose/analysis.json`, `poses.jsonl`, and `annotated.mp4` remain useful. Do not claim the coach ran unless `streamvlm.json` says `complete`.
- Large video takes forever: start with **10–20 seconds** first; the research model is not optimized for continuous low-latency streaming on a 24 GB GPU.

**References:** [official Qualcomm code](https://github.com/Qualcomm-AI-research/FitCoach), [Llama-2-7b-hf](https://huggingface.co/meta-llama/Llama-2-7b-hf), [MediaPipe Pose Landmarker](https://developers.google.com/mediapipe/solutions/vision/pose_landmarker), and the existing `ai/docs/API_CONTRACT.md`.
