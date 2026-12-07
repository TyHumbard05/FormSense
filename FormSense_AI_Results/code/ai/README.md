# FormSense / Qualcomm whole-set max-quality MM-Fit rerun

This kit uses the **existing** locally downloaded source RGB videos, actual Qualcomm pretrained weights and existing Docker image. It does not replace Qualcomm with another LLM, does not download any more models, and does not overwrite the successful `output/mmfit_benchmark` results.

## Install and run on Pop!_OS

Save `formsense_mmfit_maxquality.zip` into `~/Downloads`.

```bash
cd ~/formsense_ai_streamvlm_3090/ai || exit 1
unzip -o ~/Downloads/formsense_mmfit_maxquality.zip -d .
.assets-venv/bin/python scripts/run_mmfit_maxquality.py --count 3
```

The default is **all MM-Fit annotated sets** of (w19 squats, w16 bicep curls, w17 lateral shoulder raises), not only the three longest sets tested previously. The script only performs small HTTP-range requests for the annotation CSVs (the official MM-Fit source videos are already local). The individual exercise set is kept whole, with approximately one second of context on either side. The main run is sequential, so each set gets the full available GPU memory and writes a separate log and JSON.

Use `--one-per-exercise` to run only the same three labeled segments as the previous benchmark, but at maximum quality. Use `--force` to recompute cases completed in this *new* output folder. Use `--llm-device cpu --force` to try the full original model on CPU RAM if a full-clip 3090 run fails due to GPU OOM. CPU inference can be much slower and is not a 3090 benchmark.

## What "max quality" means here

- Previously prepared clips were downscaled to a maximum dimension of 960 and converted to **16 FPS**. New clips retain **native width, height and FPS** and use high-quality H.264 CRF16 encoding to trim on exact boundaries.
- Previously MediaPipe sampled at **12 FPS**. The dedicated script now analyzes **every decoded frame** at the source recording frame rate using the already-installed MediaPipe Full landmarker and existing exercise counting rules. This also removes the previous 30 FPS limit.
- Previously Stream-VLM processed video as independent **10-second chunks** (approximately 40 feature vectors per chunk). It now processes **the entire exercise set in one generation**, with no chunk splitting. The feedback length is **128 tokens**, matching Qualcomm's research evaluation config (rather than the old 64).
- The official pretrained 3D EfficientNet still samples **16 video frames per second internally** and returns **4 feature vectors per second**, with a **224 x 160** input transform. **Those are properties of the pretrained model, not optional performance shortcuts**; altering them arbitrarily invalidates a direct comparison with Qualcomm's weights. The LLaMA-2 backbone is loaded in original model BF16 mode on CUDA, preserving the released workflow and fitting the 24 GiB 3090 if possible.
- The pipeline still **tells the model which exercise it should see**. MM-Fit's ground-truth repetition counts are **not** included in the prompt; they are for evaluation of the separately implemented MediaPipe-based counter.
- There is no guarantee full-clip inference fits in 24 GiB VRAM. **This script will not silently reduce the chunk length, downscale the clip, or swap models if CUDA OOM occurs.** It records a failed set in summary and proceeds with the other sets. A voluntary CPU rerun uses the same uninterrupted context.

## Outputs

```
output/mmfit_maxquality/summary.csv
output/mmfit_maxquality/results/w19_squat_set01/
    quality_manifest.json       # original video, exact clipping, ground truth and settings
    source_quality_clip.mp4     # high-quality native resolution/fps clip
    pose.log
    pose/analysis.json          # MediaPipe rep count
    pose/poses.jsonl            # every frame's pose landmarks
    pose/annotated.mp4
    extract.log                 # real pretrained EfficientNet feature extraction
    upstream_work/efficientnet_features/9999_features.npy
    streamvlm.log               # original Qualcomm Stream-VLM and GPU VRAM stats
    streamvlm.json              # actual generated comments and timestamps
    report.json                 # merged output
```

For all runs:

```bash
cd ~/formsense_ai_streamvlm_3090/ai
cat output/mmfit_maxquality/summary.csv
find output/mmfit_maxquality/results -name 'streamvlm.json'
```

If a set fails, see its `pose.log`, `extract.log`, or `streamvlm.log`; already completed cases are reused unless `--force` is supplied. This benchmark measures repetition-count comparison and coaching-generation behavior, **not validated good/bad technique accuracy**.
