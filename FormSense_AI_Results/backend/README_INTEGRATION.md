# FormSense backend handoff

## Primary JSON payload

For each completed exercise set, use `data/mmfit/maxquality/results/<case>/report.json`.
Personal video results (if finished): `data/personal/results/report.json`.

The merge script in `code/ai/scripts/streamvlm_merge.py` combines these fields:

- `schemaVersion`: currently `1.1`.
- `exercise`: one of `squat`, `bicep-curl`, `shoulder-raise`.
- `repCount`: experimental MediaPipe + deterministic counter total.
- `repetitions`: individual detected cycle events.
- `jointMeasurements`: latest measured projected 2D angles.
- `poseAnalysis`: the MediaPipe analysis object.
- `qualcomm`: original pretrained Stream-VLM structured output.
- `coachingSuggestions`: list of unverified text/timestamp objects.
- `formScore`: `null` by design until calibrated.
- `verifiedFormMistakes`: empty until validated.
- `goodOrBadVerified`: `false`.

See `code/ai/docs/API_CONTRACT.md` and `code/ai/formsense_ai/api.py` for server and Android integration details.

## Provenance and limits

MediaPipe estimates body landmarks; the rep counter is custom rule-based code.
The Qualcomm vision backbone extracts 4 Hz features and Stream-VLM generates natural-language feedback.
The exercise is explicitly provided by the caller/prompt. There is no validated independent
exercise recognizer, no verified form score, and no established coaching accuracy.

## Reproducing model inference

This archive includes the local Python scripts but deliberately **does not** ship
large model checkpoints or a Python environment. See the research project:
https://github.com/Qualcomm-AI-research/FitCoach

Do not publish the personal video without the subject's permission.
