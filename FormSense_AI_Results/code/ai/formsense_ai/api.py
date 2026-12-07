"""Backend-facing FastAPI transport. Run with ONE worker: sessions live in memory.

Do not expose this service directly to the public internet; put it behind the team's backend.
"""
from dataclasses import dataclass
from pathlib import Path
import json
import os
import tempfile
import threading
import uuid
from typing import Optional

import numpy as np
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile, Depends
from pydantic import BaseModel, Field

from .engine import FormSenseEngine
from .geometry import normalize_exercise
from . import __version__

app = FastAPI(title='FormSense AI', version=__version__, description='Private inference interface; not a public consumer service')
API_KEY=os.environ.get('FORMSENSE_API_KEY')
SESSIONS={}
SESSIONS_LOCK=threading.RLock()
MAX_UPLOAD=100*1024*1024


def auth(x_api_key: Optional[str]=Header(default=None)):
    if API_KEY and x_api_key != API_KEY:
        raise HTTPException(401,'Invalid API key')

class NewSession(BaseModel):
    exercise: str

class FramePose(BaseModel):
    timestampMillis: int = Field(ge=0)
    landmarks: Optional[list[dict]] = None
    detectionStatus: str = 'ok'
    frameWidth: Optional[int] = Field(default=None, ge=1)
    frameHeight: Optional[int] = Field(default=None, ge=1)

@dataclass
class ActiveSession:
    engine: FormSenseEngine
    pose: object
    lock: threading.RLock

@app.get('/health')
def health():
    return {'status':'ok','version':__version__,'sessions':len(SESSIONS),
            'supports':['squat','bicep-curl','shoulder-raise']}

@app.post('/v1/sessions', dependencies=[Depends(auth)])
def create_session(body: NewSession):
    try: ex=normalize_exercise(body.exercise)
    except ValueError as exc: raise HTTPException(422,str(exc)) from exc
    with SESSIONS_LOCK:
        if len(SESSIONS)>=32: raise HTTPException(429,'Too many active sessions in this worker')
        sid=str(uuid.uuid4())
        SESSIONS[sid]=ActiveSession(FormSenseEngine(ex,os.environ.get('FORMSENSE_APPROVED_RULES')), None, threading.RLock())
    return {'sessionId':sid,'exercise':ex,'schemaVersion':'1.0'}


def get_session(sid):
    with SESSIONS_LOCK:
        session=SESSIONS.get(sid)
    if session is None: raise HTTPException(404,'Session not found or server restarted')
    return session

@app.post('/v1/sessions/{session_id}/landmarks', dependencies=[Depends(auth)])
def analyze_pose(session_id: str, frame: FramePose):
    sess=get_session(session_id)
    if frame.landmarks is not None and len(frame.landmarks)!=33:
        raise HTTPException(422,'Expected 33 landmarks or null')
    with sess.lock:
        try: return sess.engine.analyze_landmarks(frame.timestampMillis, frame.landmarks, frame.detectionStatus,
                frame_width=frame.frameWidth, frame_height=frame.frameHeight)
        except (ValueError,KeyError,TypeError) as exc: raise HTTPException(422,str(exc)) from exc

@app.post('/v1/sessions/{session_id}/frame', dependencies=[Depends(auth)])
async def analyze_jpeg(session_id: str, timestampMillis: int = Form(...), image: UploadFile=File(...)):
    sess=get_session(session_id)
    data=await image.read(10*1024*1024+1)
    if len(data)>10*1024*1024: raise HTTPException(413,'Frame larger than 10MB')
    import cv2
    arr=np.frombuffer(data,dtype=np.uint8)
    frame=cv2.imdecode(arr,cv2.IMREAD_COLOR)
    if frame is None: raise HTTPException(415,'Could not decode image')
    with sess.lock:
        if sess.pose is None:
            from .pose import MediaPipePose
            try: sess.pose=MediaPipePose()
            except Exception as exc: raise HTTPException(503,f'Pose model unavailable: {exc}') from exc
        try:
            landmarks,status=sess.pose.detect(frame,timestampMillis)
            return sess.engine.analyze_landmarks(timestampMillis,landmarks,status,frame_width=frame.shape[1],frame_height=frame.shape[0])
        except (ValueError,TypeError) as exc: raise HTTPException(422,str(exc)) from exc

@app.get('/v1/sessions/{session_id}', dependencies=[Depends(auth)])
def summary(session_id: str):
    sess=get_session(session_id)
    with sess.lock: return sess.engine.summary()

@app.delete('/v1/sessions/{session_id}', dependencies=[Depends(auth)])
def finish(session_id: str):
    with SESSIONS_LOCK:
        sess=SESSIONS.pop(session_id,None)
    if sess is None: raise HTTPException(404,'Session not found')
    with sess.lock:
        data=sess.engine.summary()
        if sess.pose is not None: sess.pose.close()
    return data

@app.post('/v1/analyze/video', dependencies=[Depends(auth)])
async def analyze_uploaded_video(exercise: str=Form(...), video: UploadFile=File(...)):
    try: normalize_exercise(exercise)
    except ValueError as exc: raise HTTPException(422,str(exc)) from exc
    with tempfile.TemporaryDirectory(prefix='formsense-video-') as temp:
        source=Path(temp)/'uploaded.mp4'
        total=0
        with source.open('wb') as f:
            while chunk:=await video.read(1024*1024):
                total+=len(chunk)
                if total>MAX_UPLOAD: raise HTTPException(413,'Upload exceeds 100MB')
                f.write(chunk)
        from .video import analyze_video
        try:
            result=analyze_video(source,exercise,Path(temp)/'output',
                                 rules_path=os.environ.get('FORMSENSE_APPROVED_RULES'))
            # Temporary artifacts are deliberately not persisted by this endpoint.
            result['poseFile']=None
            result['annotatedVideoFile']=None
            result['artifactPolicy']='not_retained_by_http_api; use CLI for file exports'
            return result
        except (RuntimeError,ValueError,FileNotFoundError) as exc:
            raise HTTPException(422,str(exc)) from exc
