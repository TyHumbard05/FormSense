# FormSense AI ↔ backend contract (v1)

The Python AI service is independent of the Android app; Android CameraX frames are **not** consumed directly by Python. The backend/Android integration team owns encoding and transfer of frames, lifecycle, authentication, persistence, retries, and translating the response to the Kotlin `PostureResult`.

## Exercise IDs

| Android `ExerciseType.routeName` | AI `exercise` |
|---|---|
| `squat` | `squat` |
| `bicep-curl` | `bicep-curl` |
| `shoulder-raise` | `shoulder-raise` |

## API

Run: `formsense-ai serve --host 127.0.0.1 --port 8008`.

- `GET /health`
- `POST /v1/sessions` JSON `{"exercise":"squat"}` → `{"sessionId":"...","exercise":"squat","schemaVersion":"1.0"}`
- `POST /v1/sessions/{sessionId}/frame` multipart `timestampMillis` (strictly increasing milliseconds) + `image` (JPEG frame). Returns JSON `PostureResult`-style payload. Camera orientation must be corrected by caller.
- `POST /v1/sessions/{sessionId}/landmarks` JSON `{"timestampMillis":1000,"landmarks":[33 objects],"frameWidth":640,"frameHeight":480}`. Each landmark has `x`, `y`, `z`, `visibility`; can send `null` with `detectionStatus` of `no_person` or `multiple_people`. The landmarks must use MediaPipe landmark index order.
- `GET /v1/sessions/{sessionId}` → JSON session summary.
- `DELETE /v1/sessions/{sessionId}` → summary and closes session.
- `POST /v1/analyze/video` multipart `exercise`, `video` → JSON summary. Max 100 MB upload; upload and temporary outputs deleted after request. For persistent exports use the CLI.

Server runs **one worker** because session state lives in memory. In production, backend should manage session affinity, process restarts, timeouts, and storage. Do not expose directly to the internet; bind to loopback/internal network, use TLS at proxy, set `FORMSENSE_API_KEY` and `X-API-Key` header.

## Result shape (example — no person)

```json
{
  "schemaVersion": "1.0",
  "timestampMillis": 1000,
  "exercise": "squat",
  "phase": "Ready",
  "repCount": 0,
  "formScore": null,
  "completedRepScore": null,
  "kneeAngleDegrees": null,
  "hipAngleDegrees": null,
  "feedback": [{
    "code": "camera_visibility",
    "title": "Adjust camera",
    "message": "Make sure your full body and moving joints are visible before continuing.",
    "severity": "Coaching",
    "source": "visibility_check"
  }],
  "modelVersion": "formsense-ai-0.1.0-mediapipe-full-rules",
  "detectionStatus": "no_person",
  "poseConfidence": 0.0,
  "angles2d": {},
  "motionSignalAngleDegrees": null,
  "supportedErrorDetection": "reviewed_rules_only",
  "formEvaluationValidated": false
}
```

The Kotlin `PostureResult` requires `Int formScore`, but **AI returns null**, as no validated scoring rubric exists. Before enabling real AI, the Android/backend team must make this field nullable (`Int?`) or display a neutral not-scored state. Do not convert null to a fake 0 or 100. The app's `CompletedSessionDraft` and score history calculations will also need a design decision for unscored repetitions. `kneeAngleDegrees` / `hipAngleDegrees` are projected **2D** angle estimates, not medical measurements. `completedRepScore` also remains null.

## Errors, time and identity

- Strictly increasing timestamps are mandatory, otherwise HTTP 422.
- Per-session state resets with a new session; never share a session between users.
- No person or more than one person in frame → no angle measurements, no new repetition.
- Visibility loss can interrupt a partially observed rep. Rep counting is experimental and has not been benchmarked against a labeled participant test set.
- JSON output does not contain body identity, face recognition, or biometric identity.
- No uploaded video retained by the HTTP endpoint. CLI saves outputs only in a local directory you select.

## Integration example (backend side)

```
POST /v1/sessions { "exercise":"squat" }
for each CameraX JPEG frame:
    POST /v1/sessions/<id>/frame multipart(timestampMillis, image)
    route JSON result to Android PostureAnalyzer adapter
DELETE /v1/sessions/<id> => summary
```

Send frames at ~10–15 FPS initially (not every 30 FPS Android frame), benchmark latency before live deployment. Do not infer that video/HTTP is instantaneous on a remote server.
