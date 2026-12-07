"""Offline video entrypoint: JSON results, JSONL poses, optional annotated MP4."""
import json
import os
from pathlib import Path
import cv2
from .engine import FormSenseEngine
from .pose import MediaPipePose
from .geometry import normalize_exercise

# Limb segments follow MediaPipe's 33 point topology.
BONES = [(11,13),(13,15),(12,14),(14,16),(11,12),(11,23),(12,24),(23,24),
         (23,25),(25,27),(24,26),(26,28),(27,31),(28,32)]

def paint_frame(frame, landmarks, status, result):
    height, width = frame.shape[:2]
    if landmarks:
        for a,b in BONES:
            if landmarks[a]['visibility'] >= .5 and landmarks[b]['visibility'] >= .5:
                p=(int(landmarks[a]['x']*width),int(landmarks[a]['y']*height))
                q=(int(landmarks[b]['x']*width),int(landmarks[b]['y']*height))
                cv2.line(frame,p,q,(60,220,100),2)
        for lm in landmarks:
            if lm['visibility'] >= .5:
                cv2.circle(frame,(int(lm['x']*width),int(lm['y']*height)),3,(20,240,220),-1)
    caption=f"{result['exercise']} | reps={result['repCount']} | {status}"
    cv2.rectangle(frame,(0,0),(min(width,650),40),(0,0,0),-1)
    cv2.putText(frame,caption,(8,27),cv2.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),2)
    return frame

def analyze_video(path, exercise, output_dir, pose_model=None, sample_fps=12.0,
                  write_overlay=False, rules_path=None, max_duration_seconds=1200):
    exercise=normalize_exercise(exercise)
    path=Path(path)
    if not path.exists(): raise FileNotFoundError(path)
    out=Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    cap=cv2.VideoCapture(str(path))
    if not cap.isOpened(): raise ValueError(f'Could not decode video: {path}')
    source_fps=float(cap.get(cv2.CAP_PROP_FPS))
    if not 1 <= source_fps <= 240: source_fps=30.0
    target_fps=max(1,min(float(sample_fps),source_fps,30))
    width=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height=int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    writer=None
    if write_overlay:
        if width < 1 or height < 1: raise ValueError('Invalid source video dimensions')
        writer=cv2.VideoWriter(str(out/'annotated.mp4'), cv2.VideoWriter_fourcc(*'mp4v'), target_fps, (width,height))
        if not writer.isOpened(): raise RuntimeError('Could not initialize MP4 output codec')
    engine=FormSenseEngine(exercise, rules_path=rules_path)
    frames=0
    saved=0
    next_sample_time=0.0
    max_frames=int(max_duration_seconds*source_fps)
    try:
        with MediaPipePose(pose_model) as pose, (out/'poses.jsonl').open('w',encoding='utf-8') as dump:
            while frames < max_frames:
                ok,frame=cap.read()
                if not ok: break
                t=frames/source_fps
                frames+=1
                if t+0.00001 < next_sample_time: continue
                next_sample_time += 1/target_fps
                ts=max(int(t*1000),engine.last_timestamp_ms+1)
                landmarks,status=pose.detect(frame,ts)
                result=engine.analyze_landmarks(ts,landmarks,status,frame_width=width,frame_height=height)
                dump.write(json.dumps({'timestampMillis':ts,'detectionStatus':status,'landmarks':landmarks})+'\n')
                if writer:
                    writer.write(paint_frame(frame,landmarks,result['detectionStatus'],result))
                saved+=1
    finally:
        cap.release()
        if writer: writer.release()
    if saved==0: raise ValueError('No frames could be sampled')
    summary=engine.summary()
    summary['videoName']=path.name
    summary['sampleFps']=target_fps
    summary['durationSecondsAnalyzed']=round(frames/source_fps,2)
    summary['poseFile']='poses.jsonl'
    summary['annotatedVideoFile']='annotated.mp4' if write_overlay else None
    (out/'analysis.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    return summary
