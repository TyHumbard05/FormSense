#!/usr/bin/env python3
"""Run MediaPipe Full on EVERY decoded frame of a labeled exercise clip.

Uses the installed FormSense pose model, geometry, and rep counter unchanged,
with no 12/30 fps sampling cap imposed by the original CLI. Produces the same
JSON and annotated video schema as formsense-ai analyze-video.
"""
import argparse
import json
from pathlib import Path

import cv2
from formsense_ai.engine import FormSenseEngine
from formsense_ai.pose import MediaPipePose
from formsense_ai.video import paint_frame
from formsense_ai.geometry import normalize_exercise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('video')
    p.add_argument('--exercise',required=True)
    p.add_argument('--out',required=True)
    p.add_argument('--no-overlay',action='store_true')
    a=p.parse_args()
    ex=normalize_exercise(a.exercise)
    src=Path(a.video).resolve()
    out=Path(a.out).resolve();out.mkdir(parents=True,exist_ok=True)
    cap=cv2.VideoCapture(str(src))
    if not cap.isOpened():p.error('Cannot decode '+str(src))
    fps=cap.get(cv2.CAP_PROP_FPS)
    if not 1<=fps<=240:fps=30.0
    width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if width<1 or height<1:raise ValueError('Invalid video dimensions')
    writer=None
    if not a.no_overlay:
        writer=cv2.VideoWriter(str(out/'annotated.mp4'),
                              cv2.VideoWriter_fourcc(*'mp4v'),fps,(width,height))
        if not writer.isOpened():raise RuntimeError('Cannot create overlay video')
    engine=FormSenseEngine(ex)
    frames=0
    try:
        with MediaPipePose() as pose, (out/'poses.jsonl').open('w',encoding='utf8') as dump:
            while True:
                ok,frame=cap.read()
                if not ok:break
                t=frames/fps
                ts=max(int(t*1000),engine.last_timestamp_ms+1)
                landmarks,status=pose.detect(frame,ts)
                result=engine.analyze_landmarks(ts,landmarks,status,
                                                frame_width=width,frame_height=height)
                dump.write(json.dumps({'timestampMillis':ts,
                                        'detectionStatus':status,'landmarks':landmarks})+'\n')
                if writer:
                    writer.write(paint_frame(frame,landmarks,result['detectionStatus'],result))
                frames+=1
    finally:
        cap.release()
        if writer:writer.release()
    if frames==0:raise ValueError('No video frames decoded')
    summary=engine.summary()
    summary.update(videoName=src.name,sampleFps=fps,framesDecoded=frames,
                   durationSecondsAnalyzed=round(frames/fps,3),poseFile='poses.jsonl',
                   annotatedVideoFile=None if a.no_overlay else 'annotated.mp4',
                   frameSampling='ALL DECODED FRAMES')
    (out/'analysis.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps({k:summary.get(k) for k in (
        'exercise','repCount','framesProcessed','framesDecoded',
        'sampleFps','usablePoseFraction','formScore')},indent=2),flush=True)

if __name__=='__main__':main()
