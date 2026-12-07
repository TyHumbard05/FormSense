# FormSense FULL Results and Video Handoff

This ZIP was built on the local FormSense AI computer. It includes available original MM-Fit
recordings, exercise-set clips, baseline clips, processed/annotated videos, JSON/JSONL/CSV results,
Qualcomm extracted features/timestamps, logs and relevant Python AI/backend source code.
It also includes the personal `IMG_2714.mov` and resulting analysis if present at build time.

START HERE:
- `presentation/KEY_FINDINGS.md`: evidence, measured counts and methodological caveats.
- `backend/README_INTEGRATION.md`: exact report schema and integration guidance.
- `data/mmfit/maxquality/summary.csv`: raw full-quality evaluation results.
- `data/mmfit/maxquality/results/<case>/report.json`: combined JSON for each labeled set.
- `data/mmfit/maxquality/results/<case>/pose/annotated.mp4`: pose overlay videos.
- `data/personal/results/report.json`: combined personal test output (if completed).
- `MANIFEST.json`: SHA-256 checksums and original byte sizes of all packaged sources.

NOTE ON MODEL INFERENCE: The exercise name was supplied as a prompt; this does not prove
exercise classification. Qualcomm feedback is generated but not validated. Form scores remain
null. No model weights or Python environments are included; obtain weights separately.

PRIVACY WARNING: Personal video may show identifiable people. Logs and source JSON can
contain local computer paths/usernames. Check sharing permissions before redistribution.

Source recordings: MM-Fit (https://zenodo.org/records/7672767; CC BY 4.0).
Qualcomm source: https://github.com/Qualcomm-AI-research/FitCoach.
