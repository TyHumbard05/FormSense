"""Offline tests for actual Stream-VLM integration helpers; does not require its weights."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCRIPTS=ROOT/'scripts'

def test_offline_scripts_syntax():
    for n in ['install_all_streamvlm.sh','run_streamvlm_video.sh','doctor_streamvlm.sh']:
        subprocess.run(['bash','-n',str(SCRIPTS/n)],check=True)
    for n in ['streamvlm_assets.py','qualcomm_prepare_video.py','streamvlm_infer.py','streamvlm_merge.py','qualcomm_api.py']:
        compile((SCRIPTS/n).read_text(),str(SCRIPTS/n),'exec')

def test_combine_json_keeps_unverified_coaching():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        p=root/'pose.json';q=root/'stream.json';out=root/'report.json'
        p.write_text(json.dumps({'exercise':'squat','repCount':4,'repetitions':[], 'lastResult':{'angles2d':{'left':{}}}}))
        q.write_text(json.dumps({'feedback':[{'timeSeconds':3.0,'text':'Possible depth issue','reviewed':False}]}))
        subprocess.run([sys.executable,str(SCRIPTS/'streamvlm_merge.py'),str(p),str(q),str(out)],check=True)
        data=json.loads(out.read_text())
        assert data['repCount']==4
        assert data['verifiedFormMistakes']==[]
        assert data['formScore'] is None
        assert len(data['coachingSuggestions'])==1

def test_prepare_video_numeric_filename_and_timestamps():
    try:import cv2,numpy as np
    except ImportError:return
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        input_path=root/'test.mp4'
        writer=cv2.VideoWriter(str(input_path),cv2.VideoWriter_fourcc(*'mp4v'),20,(32,32))
        if not writer.isOpened():return
        for _ in range(32):writer.write(np.zeros((32,32,3),dtype=np.uint8))
        writer.release()
        subprocess.run([sys.executable,str(SCRIPTS/'qualcomm_prepare_video.py'),str(input_path),str(root/'work')],check=True)
        ts=np.load(root/'work'/'9999_timestamps.npy')
        assert len(ts)==32 and ts[0]==0 and ts[-1]>1
        assert (root/'work'/'9999.mp4').exists()
