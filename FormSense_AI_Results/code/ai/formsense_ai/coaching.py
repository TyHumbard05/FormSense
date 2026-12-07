"""Coaching gate. No video-derived *form correction* without explicitly approved rules."""
import csv
from pathlib import Path
from .geometry import normalize_exercise

CAMERA_MESSAGE = {"code":"camera_visibility", "title":"Adjust camera", "message":"Make sure your full body and moving joints are visible before continuing.", "severity":"Coaching", "source":"visibility_check"}


def read_approved_rules(path=None):
    if not path or not Path(path).exists():
        return []
    rows = []
    with open(path, newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if (row.get('approved') or '').strip().lower() not in ('yes','true','1'):
                continue
            if not row.get('reviewer') or not row.get('message') or not row.get('code'):
                raise ValueError("Approved rules require reviewer, code, and message")
            if row.get('signal') not in ('min_motion_angle_gt', 'max_motion_angle_lt', 'rep_duration_ms_gt'):
                raise ValueError('Unsupported approved rule signal')
            rows.append(row)
    return rows


def feedback_for_rep(exercise, event, rules):
    exercise = normalize_exercise(exercise)
    found = []
    if not event.completed:
        return found
    for rule in rules:
        if rule['exercise'] != exercise:
            continue
        value = {'min_motion_angle_gt': event.motion_min_angle, 'max_motion_angle_lt': event.motion_max_angle,
                 'rep_duration_ms_gt': event.duration_ms}.get(rule['signal'])
        if value is None:
            continue
        try:
            threshold = float(rule['threshold'])
        except (ValueError, TypeError):
            raise ValueError('Approved rule threshold must be numeric')
        predicate = value > threshold if rule['signal'].endswith('_gt') else value < threshold
        if predicate:
            found.append({"code":rule['code'], "title":rule.get('title') or 'Coaching observation',
                          "message":rule['message'], "severity":"Coaching", "source":"reviewed_rule",
                          "reviewer":rule['reviewer'], "measurement":round(float(value),2)})
    return found
