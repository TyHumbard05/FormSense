from pathlib import Path
import cv2
import numpy as np
from formsense_ai import video

def test_video_json_and_overlay(monkeypatch,tmp_path):
    class FakePose:
        def __init__(self,model_path=None):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def detect(self,frame,timestamp_ms):return None,'no_person'
    monkeypatch.setattr(video,'MediaPipePose',FakePose)
    p=tmp_path/'input.mp4'
    w=cv2.VideoWriter(str(p),cv2.VideoWriter_fourcc(*'mp4v'),15,(128,96))
    assert w.isOpened()
    for i in range(20):w.write(np.zeros((96,128,3),dtype=np.uint8))
    w.release()
    result=video.analyze_video(p,'squat',tmp_path/'output',sample_fps=10,write_overlay=True)
    assert result['repCount']==0
    assert result['formScore'] is None
    assert (tmp_path/'output'/'analysis.json').exists()
    assert (tmp_path/'output'/'poses.jsonl').exists()
    assert (tmp_path/'output'/'annotated.mp4').exists()
