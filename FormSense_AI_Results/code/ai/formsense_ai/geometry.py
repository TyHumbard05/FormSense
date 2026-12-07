"""2-D geometric measurements from normalized MediaPipe landmarks.

All angles are projections of camera imagery. They are not anatomical 3-D joint angles.
"""
import math
from typing import Optional

# MediaPipe indices: https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker
LEFT_SHOULDER, RIGHT_SHOULDER = 11, 12
LEFT_ELBOW, RIGHT_ELBOW = 13, 14
LEFT_WRIST, RIGHT_WRIST = 15, 16
LEFT_HIP, RIGHT_HIP = 23, 24
LEFT_KNEE, RIGHT_KNEE = 25, 26
LEFT_ANKLE, RIGHT_ANKLE = 27, 28


def visibility(landmark):
    return float(landmark.get("visibility", 0.0)) if landmark else 0.0


def joint_angle(landmarks, a, b, c, min_visibility=0.55, aspect_ratio=1.0) -> Optional[float]:
    if landmarks is None or len(landmarks) != 33:
        return None
    p, m, q = landmarks[a], landmarks[b], landmarks[c]
    if min(visibility(p), visibility(m), visibility(q)) < min_visibility:
        return None
    # Normalized image coordinates require aspect correction for 2D angles.
    u = ((p["x"] - m["x"]) * aspect_ratio, p["y"] - m["y"])
    v = ((q["x"] - m["x"]) * aspect_ratio, q["y"] - m["y"])
    n1 = math.hypot(*u)
    n2 = math.hypot(*v)
    if n1 < 0.015 or n2 < 0.015:
        return None
    cosine = max(-1.0, min(1.0, (u[0]*v[0] + u[1]*v[1]) / (n1*n2)))
    return math.degrees(math.acos(cosine))


def measures(landmarks, exercise, aspect_ratio=1.0):
    """Returns angle estimates and the motion signal used to count reps."""
    ex = normalize_exercise(exercise)
    if landmarks is None or len(landmarks) != 33:
        return {}, None, 0.0
    side = {}
    for tag, shoulder, elbow, wrist, hip, knee, ankle in (
        ("left", 11, 13, 15, 23, 25, 27),
        ("right", 12, 14, 16, 24, 26, 28),
    ):
        side[tag] = {
            "knee": joint_angle(landmarks, hip, knee, ankle, aspect_ratio=aspect_ratio),
            "hip": joint_angle(landmarks, shoulder, hip, knee, aspect_ratio=aspect_ratio),
            "elbow": joint_angle(landmarks, shoulder, elbow, wrist, aspect_ratio=aspect_ratio),
            # At rest upper arm points toward hip; a raised arm is ~90 degrees.
            "arm_elevation": joint_angle(landmarks, hip, shoulder, elbow, aspect_ratio=aspect_ratio),
        }
    kind = {"squat": "knee", "bicep-curl": "elbow", "shoulder-raise": "arm_elevation"}[ex]
    available = [(k, v[kind]) for k, v in side.items() if v[kind] is not None]
    if not available:
        return side, None, 0.0
    # Squats: use the more flexed knee with visible landmarks.
    # Each joint angle already requires landmark visibility >= 0.55.
    # The existing RepCounter provides temporal smoothing and hysteresis.
    if ex == "squat":
        selected_side, selected_angle = min(
            available, key=lambda item: item[1]
        )
        indices = (
            (LEFT_HIP, LEFT_KNEE, LEFT_ANKLE)
            if selected_side == "left"
            else (RIGHT_HIP, RIGHT_KNEE, RIGHT_ANKLE)
        )
        confidence = sum(
            visibility(landmarks[i]) for i in indices
        ) / 3
        return side, selected_angle, confidence

    # One consistent side is preferable when the opposite side is occluded.
    selected = max(available, key=lambda item: min(visibility(landmarks[i]) for i in (
        (23,25,27) if item[0] == 'left' and ex == 'squat' else
        (24,26,28) if item[0] == 'right' and ex == 'squat' else
        (11,13,15) if item[0] == 'left' and ex == 'bicep-curl' else
        (12,14,16) if item[0] == 'right' and ex == 'bicep-curl' else
        (23,11,13) if item[0] == 'left' else (24,12,14)
    )))
    idx = (23,25,27) if selected[0]=='left' and ex=='squat' else (
        (24,26,28) if ex=='squat' else
        (11,13,15) if selected[0]=='left' and ex=='bicep-curl' else
        (12,14,16) if ex=='bicep-curl' else
        (23,11,13) if selected[0]=='left' else (24,12,14)
    )
    conf = sum(visibility(landmarks[i]) for i in idx)/3
    return side, selected[1], conf


def normalize_exercise(exercise):
    value = str(exercise or '').strip().lower().replace('_','-')
    aliases = {"squats":"squat", "curl":"bicep-curl", "bicep curl":"bicep-curl", "biceps-curl":"bicep-curl", "shoulder raise":"shoulder-raise", "lateral-raise":"shoulder-raise"}
    value = aliases.get(value,value)
    if value not in {"squat", "bicep-curl", "shoulder-raise"}:
        raise ValueError(f"Unknown exercise {exercise!r}; expected squat, bicep-curl, shoulder-raise")
    return value
