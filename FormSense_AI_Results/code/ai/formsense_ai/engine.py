"""Stateful per-session analysis; no Android or HTTP dependency."""
from dataclasses import asdict
from typing import Optional
from .geometry import measures, normalize_exercise
from .reps import RepCounter
from .coaching import CAMERA_MESSAGE, feedback_for_rep, read_approved_rules
from . import __version__

class FormSenseEngine:
    def __init__(self, exercise, rules_path=None):
        self.exercise = normalize_exercise(exercise)
        self.counter = RepCounter(self.exercise)
        self.rules = read_approved_rules(rules_path)
        self.last_timestamp_ms = -1
        self.rep_events = []
        self.samples_seen = 0
        self.valid_samples = 0
        self.events = []
        self.latest = None

    def analyze_landmarks(self, timestamp_ms: int, landmarks: Optional[list], detection_status="ok", frame_width=None, frame_height=None):
        timestamp_ms = int(timestamp_ms)
        if timestamp_ms <= self.last_timestamp_ms:
            raise ValueError("Timestamp must increase within a session")
        self.last_timestamp_ms = timestamp_ms
        self.samples_seen += 1
        aspect_ratio = (float(frame_width)/float(frame_height)) if frame_width and frame_height else 1.0
        side_angles, signal, motion_confidence = measures(landmarks, self.exercise, aspect_ratio=aspect_ratio)
        visible = detection_status == 'ok' and signal is not None and motion_confidence >= 0.55
        if visible:
            self.valid_samples += 1
        event = self.counter.update(timestamp_ms, signal if visible else None)
        feedback = []
        if not visible:
            feedback = [dict(CAMERA_MESSAGE)]
        elif event.completed:
            feedback = feedback_for_rep(self.exercise,event,self.rules)
        knee = [v['knee'] for v in side_angles.values() if v['knee'] is not None]
        hip = [v['hip'] for v in side_angles.values() if v['hip'] is not None]
        output = {
            'schemaVersion':'1.0',
            'timestampMillis':timestamp_ms,
            'exercise':self.exercise,
            'phase':event.phase,
            'repCount':event.count,
            'formScore':None, # scores not validated; Android should make this field nullable
            'completedRepScore':None,
            'kneeAngleDegrees':round(sum(knee)/len(knee)) if knee else None,
            'hipAngleDegrees':round(sum(hip)/len(hip)) if hip else None,
            'feedback':feedback,
            'modelVersion':f'formsense-ai-{__version__}-mediapipe-full-rules',
            'detectionStatus':detection_status if detection_status != 'ok' else ('ok' if visible else 'insufficient_joint_visibility'),
            'poseConfidence':round(motion_confidence,3),
            'angles2d':{side:{key:round(v,2) if v is not None else None for key,v in angles.items()}
                        for side,angles in side_angles.items()},
            'motionSignalAngleDegrees':round(signal,2) if signal is not None else None,
            'supportedErrorDetection':'reviewed_rules_only',
            'formEvaluationValidated':False,
        }
        if event.completed:
            detail = {'repNumber':event.count, 'endMillis':timestamp_ms, 'estimatedDurationMs':event.duration_ms,
                      'motionMinAngleDegrees':round(event.motion_min_angle,2) if event.motion_min_angle is not None else None,
                      'motionMaxAngleDegrees':round(event.motion_max_angle,2) if event.motion_max_angle is not None else None,
                      'feedback':feedback}
            self.rep_events.append(detail)
            self.events.append({'timestampMillis':timestamp_ms,'type':'rep_completed','repNumber':event.count})
        elif not visible and (self.samples_seen == 1 or self.samples_seen % 60 == 0):
            self.events.append({'timestampMillis':timestamp_ms,'type':'camera_visibility','status':output['detectionStatus']})
        self.latest = output
        return output

    def summary(self):
        valid_ratio = self.valid_samples/max(1,self.samples_seen)
        return {
            'schemaVersion':'1.0', 'exercise':self.exercise,
            'repCount':self.counter.count,'framesProcessed':self.samples_seen,
            'framesWithUsablePose':self.valid_samples,'usablePoseFraction':round(valid_ratio,3),
            'repetitions':list(self.rep_events), 'events':list(self.events),
            'lastResult':self.latest,
            'formScore':None,'formEvaluationValidated':False,
            'warning':'Rep counts/2D angles are experimental. No correctness or medical claim without reviewed labels.',
        }
