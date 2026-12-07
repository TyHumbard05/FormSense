"""Conservative, hysteretic movement-cycle counter (not clinically calibrated)."""
from dataclasses import dataclass
from typing import Optional
from .geometry import normalize_exercise

THRESHOLDS = {
    "squat": {"ready": 155.0, "peak": 115.0, "low_at_ready": False},
    "bicep-curl": {"ready": 145.0, "peak": 85.0, "low_at_ready": False},
    "shoulder-raise": {"ready": 25.0, "peak": 65.0, "low_at_ready": True},
}

@dataclass
class RepEvent:
    count: int
    phase: str
    completed: bool
    duration_ms: Optional[int] = None
    motion_min_angle: Optional[float] = None
    motion_max_angle: Optional[float] = None

class RepCounter:
    def __init__(self, exercise: str):
        self.exercise = normalize_exercise(exercise)
        self.threshold = THRESHOLDS[self.exercise]
        self.mode = 'waiting' # waiting, ready, peak, returning
        self.count = 0
        self.rep_start = None
        self.last_count_at = -999999
        self.min_angle = None
        self.max_angle = None
        self.smoothed = None
        self.ready_hits = 0
        self.peak_hits = 0
        self.finish_hits = 0
        self.last_timestamp = -1
        self.last_observed_timestamp = None

    def _at_ready(self, a):
        return a <= self.threshold['ready'] if self.threshold['low_at_ready'] else a >= self.threshold['ready']

    def _at_peak(self, a):
        return a >= self.threshold['peak'] if self.threshold['low_at_ready'] else a <= self.threshold['peak']

    def update(self, timestamp_ms: int, angle: Optional[float]) -> RepEvent:
        if timestamp_ms <= self.last_timestamp:
            raise ValueError("Frame timestamps must increase for each session")
        self.last_timestamp = timestamp_ms
        if angle is None:
            if self.last_observed_timestamp is not None and timestamp_ms-self.last_observed_timestamp>1200:
                # Pose loss breaks a movement cycle; never invent a rep when person returns.
                self.mode='waiting'
                self.ready_hits=self.peak_hits=self.finish_hits=0
                self.rep_start=None
                self.min_angle=self.max_angle=self.smoothed=None
            return RepEvent(self.count, "Ready" if self.mode == 'waiting' else "Bottom" if self.mode == 'peak' else "Descending" if self.mode == 'ready' else "Ascending", False)
        if self.last_observed_timestamp is not None and timestamp_ms-self.last_observed_timestamp>1200:
            # Gap even when no intermediate missing-frame event was submitted.
            self.mode='waiting'
            self.ready_hits=self.peak_hits=self.finish_hits=0
            self.rep_start=None
            self.min_angle=self.max_angle=self.smoothed=None
        self.last_observed_timestamp=timestamp_ms
        # Mild temporal smoothing; use >5 FPS for meaningful counting.
        self.smoothed = angle if self.smoothed is None else 0.65 * angle + 0.35 * self.smoothed
        a = self.smoothed
        if self.mode == 'waiting':
            self.ready_hits = self.ready_hits+1 if self._at_ready(a) else 0
            if self.ready_hits >= 2:
                self.mode = 'ready'
            return RepEvent(self.count, "Ready", False)
        if self.mode == 'ready':
            # Mark first departure from the ready region, rather than only peak.
            if self.rep_start is None and not self._at_ready(a):
                self.rep_start=timestamp_ms
            if self._at_peak(a):
                self.peak_hits += 1
                if self.peak_hits >= 2:
                    self.mode = 'peak'
                    if self.rep_start is None: self.rep_start = timestamp_ms
                    self.min_angle = a
                    self.max_angle = a
                    self.finish_hits = 0
            else:
                self.peak_hits = 0
            return RepEvent(self.count, "Bottom" if self.mode=='peak' else "Descending", False)
        if self.mode == 'peak':
            self.min_angle = min(self.min_angle, a)
            self.max_angle = max(self.max_angle, a)
            if self._at_ready(a):
                self.finish_hits += 1
                if self.finish_hits >= 2 and timestamp_ms-self.last_count_at >= 350:
                    self.mode = 'ready'
                    self.count += 1
                    self.last_count_at = timestamp_ms
                    duration = timestamp_ms-self.rep_start if self.rep_start is not None else None
                    result = RepEvent(self.count, "Complete", True, duration, self.min_angle, self.max_angle)
                    self.min_angle = None
                    self.max_angle = None
                    self.rep_start = None
                    self.peak_hits = 0
                    self.finish_hits = 0
                    return result
            else:
                self.finish_hits = 0
            return RepEvent(self.count, "Ascending", False)
        raise RuntimeError(self.mode)
