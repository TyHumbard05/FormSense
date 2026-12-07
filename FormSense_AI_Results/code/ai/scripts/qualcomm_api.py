#!/usr/bin/env python3
"""Private backend-facing asynchronous Stream-VLM jobs API (not realtime).

POST /v1/coach/jobs with exercise+MP4; GET /v1/coach/jobs/{id};
GET /v1/coach/jobs/{id}/files/{report.json|annotated.mp4|streamvlm.json}.
Running jobs are lost if this service process is stopped. Use one Uvicorn worker.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import asyncio, json, os, subprocess, threading, uuid
from typing import Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header, Depends
from fastapi.responses import FileResponse

ROOT=Path(__file__).resolve().parents[1]
OUTPUT_ROOT=ROOT/'output'/'coach_jobs'
OUTPUT_ROOT.mkdir(parents=True,exist_ok=True)
API_KEY=os.environ.get('FORMSENSE_API_KEY')
DEVICE=os.environ.get('FORMSENSE_STREAMVLM_DEVICE','auto')
if DEVICE not in ('auto','cuda','cpu'):raise ValueError('Invalid FORMSENSE_STREAMVLM_DEVICE')
MAX_VIDEO_BYTES=100*1024*1024
pool=ThreadPoolExecutor(max_workers=1)
lock=threading.Lock()
app=FastAPI(title='FormSense Stream-VLM',description='Private async offline video analysis; one job at a time')

def authorize(x_api_key:Optional[str]=Header(default=None)):
    if API_KEY and x_api_key!=API_KEY:raise HTTPException(401,'Invalid API key')

def paths(job_id):
    try:uuid.UUID(job_id)
    except ValueError:raise HTTPException(400,'Invalid job ID')
    folder=OUTPUT_ROOT/job_id
    if not folder.is_dir():raise HTTPException(404,'Job not found')
    return folder

def update_state(folder,**updates):
    p=folder/'state.json'
    try:d=json.loads(p.read_text())
    except FileNotFoundError:d={}
    d.update(updates)
    temp=folder/'state.json.tmp';temp.write_text(json.dumps(d,indent=2));temp.replace(p)

def do_work(folder,exercise):
    update_state(folder,status='running')
    command=['bash',str(ROOT/'scripts/run_streamvlm_video.sh'),str(folder/'input.mp4'),exercise,
             str(folder),'--device',DEVICE]
    try:
        with (folder/'job.log').open('w') as f:
            subprocess.run(command,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=4*60*60)
        update_state(folder,status='complete',reportFile='report.json')
    except subprocess.TimeoutExpired:
        update_state(folder,status='failed',error='Video exceeded four-hour processing limit')
    except subprocess.CalledProcessError as e:
        update_state(folder,status='failed',error=f'Qualcomm inference failed with code {e.returncode}; inspect job.log')
    except Exception as e:
        update_state(folder,status='failed',error=type(e).__name__+': '+str(e))

@app.get('/health')
def health():return {'status':'ok','model':'MediaPipe + Qualcomm Stream-VLM','execution':'asynchronous offline jobs','cudaFallback':DEVICE}

@app.post('/v1/coach/jobs',dependencies=[Depends(authorize)],status_code=202)
async def upload(exercise:str=Form(...),video:UploadFile=File(...)):
    allowed=('squat','bicep-curl','shoulder-raise')
    if exercise not in allowed:raise HTTPException(422,f'exercise must be one of {allowed}')
    job_id=str(uuid.uuid4());folder=OUTPUT_ROOT/job_id;folder.mkdir()
    total=0
    with (folder/'input.mp4').open('wb') as f:
        while chunk:=await video.read(1024*1024):
            total+=len(chunk)
            if total>MAX_VIDEO_BYTES:
                f.close();(folder/'input.mp4').unlink(missing_ok=True)
                raise HTTPException(413,'Video larger than 100 MB')
            f.write(chunk)
    update_state(folder,jobId=job_id,exercise=exercise,status='queued',warning='Research-generated coaching is not validated')
    pool.submit(do_work,folder,exercise)
    return {'jobId':job_id,'status':'queued','pollUrl':f'/v1/coach/jobs/{job_id}'}

@app.get('/v1/coach/jobs/{job_id}',dependencies=[Depends(authorize)])
def status(job_id:str):
    folder=paths(job_id)
    state=json.loads((folder/'state.json').read_text())
    if state['status']=='complete':
        state['result']=json.loads((folder/'report.json').read_text())
    return state

@app.get('/v1/coach/jobs/{job_id}/files/{name}',dependencies=[Depends(authorize)])
def get_file(job_id:str,name:str):
    allowed={'report.json':'report.json','streamvlm.json':'streamvlm.json',
             'annotated.mp4':'pose/annotated.mp4','analysis.json':'pose/analysis.json'}
    if name not in allowed:raise HTTPException(404,'Unknown file name')
    p=paths(job_id)/allowed[name]
    if not p.is_file():raise HTTPException(404,'File not ready')
    return FileResponse(p)

if __name__=='__main__':
    import uvicorn
    host=os.environ.get('FORMSENSE_HOST','127.0.0.1')
    uvicorn.run(app,host=host,port=int(os.environ.get('FORMSENSE_PORT','8010')),workers=1)
