# AI Results Integration and Video-Driven Session Playback

Integrate the MMFIT / Stream-VLM AI results dataset (`FormSense_AI_Results`) into FormSense so that recording sessions play the reference exercise videos, auto-stop upon video completion, and display verified AI pose analysis reports, timestamps, joint measurements, and coaching feedback on the results and history screens while removing any unverified mock data.

## User Review Required

> [!IMPORTANT]
> Video assets and AI reports from `FormSense_AI_Results` will be bundled or accessed to power real exercise playback and reporting.

## Open Questions

- Should reference videos be bundled as raw assets/files or loaded from `FormSense_AI_Results` during testing and runtime? (We will set up asset mapping / bundled references for the MMFIT exercises: Squat, Bicep Curl, Shoulder Raise).

## Proposed Changes

### [Component Name]

#### [MODIFY] [CameraPreviewSurface.kt](file:///C:/AndroidStudio/FormSense_Capstone/app/src/main/java/com/formsense/app/ui/camera/CameraPreviewSurface.kt)
- Add video playback capability using Android `VideoView` / `MediaPlayer` / `ExoPlayer` or Compose video rendering for the reference exercise video during session recording.
- Add an `onVideoCompleted` callback to auto-stop the session when the video finishes playing.

#### [MODIFY] [SessionScreen.kt](file:///C:/AndroidStudio/FormSense_Capstone/app/src/main/java/com/formsense/app/ui/screens/SessionScreen.kt)
- Wire up video playback in `CameraPreviewPlaceholder` and trigger `onEndSession()` when video playback completes.

#### [MODIFY] [ResultsScreen.kt](file:///C:/AndroidStudio/FormSense_Capstone/app/src/main/java/com/formsense/app/ui/screens/ResultsScreen.kt)
- Update results display to render actual AI report data (`report.json` / `analysis.json`), including rep timestamps, duration, motion angles, and timestamped AI coaching feedback.

#### [MODIFY] [RoomSessionRepository.kt](file:///C:/AndroidStudio/FormSense_Capstone/app/src/main/java/com/formsense/app/data/repository/RoomSessionRepository.kt) & History
- Populate workout history with sessions corresponding to the MMFIT AI Results summary (`summary.csv`).
- Clean up any fake or unverified test sessions.

## Verification Plan

### Automated Tests
- Run `app:assembleDebug` to verify compilation.

### Manual Verification
- Deploy to emulator/device, start an exercise session, observe reference video playback in the camera frame, verify auto-stop on video completion, and inspect real AI results on the Results page.
