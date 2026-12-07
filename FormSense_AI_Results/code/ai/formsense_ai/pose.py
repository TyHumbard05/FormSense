"""MediaPipe Pose Landmarker (Full), loaded locally. No network calls during inference."""
from pathlib import Path
import os

DEFAULT_MODEL = Path(__file__).resolve().parents[1] / 'models' / 'pose_landmarker_full.task'

class MediaPipePose:
    def __init__(self, model_path=None, min_detection_confidence=0.5):
        path = Path(model_path or os.getenv('FORMSENSE_POSE_MODEL') or DEFAULT_MODEL)
        if not path.is_file():
            raise FileNotFoundError(f"Pose model not found: {path}. Run: python scripts/download_models.py pose")
        import mediapipe as mp
        opts = mp.tasks.vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(path)),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_poses=2, # detect ambiguity instead of silently choosing a person
            min_pose_detection_confidence=min_detection_confidence,
            min_pose_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.mp = mp
        self.landmarker = mp.tasks.vision.PoseLandmarker.create_from_options(opts)
        self.last_timestamp = -1

    def detect(self, bgr, timestamp_ms):
        if timestamp_ms <= self.last_timestamp:
            raise ValueError("MediaPipe video timestamps must be strictly increasing")
        self.last_timestamp = int(timestamp_ms)
        import cv2
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        result = self.landmarker.detect_for_video(image, self.last_timestamp)
        people = len(result.pose_landmarks)
        if people != 1:
            return None, "multiple_people" if people > 1 else "no_person"
        data = [dict(x=float(k.x),y=float(k.y),z=float(k.z),
                     visibility=float(k.visibility or 0.0),presence=float(k.presence or 0.0))
                for k in result.pose_landmarks[0]]
        return data, "ok"

    def close(self):
        self.landmarker.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
