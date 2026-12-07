#!/usr/bin/env python3
"""Rerun all labeled exercise sets from the THREE CACHED MM-Fit RGB videos.

No RGB/model re-download, no 960-pixel cap, no forced 16 FPS, MediaPipe every
original decoded frame (separate runner bypasses the original CLI's 30 FPS cap),
and Qualcomm inference on each WHOLE exercise set instead of 10s chunks.
Preserves previously completed benchmark results. A failed set is reported
and the next set is attempted, without silently shrinking the context.
"""
from __future__ import annotations
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from test_mmfit import CASES, FPS, fetch_labels, md5

ROOT=Path(__file__).resolve().parent.parent


def run_command(cmd, *, log=None, cwd=ROOT):
    print('+', ' '.join(str(c) for c in cmd), flush=True)
    if log:
        with Path(log).open('w',encoding='utf8') as f:
            p=subprocess.Popen([str(c) for c in cmd],cwd=cwd,text=True,
                               stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                               errors='replace',bufsize=1)
            assert p.stdout is not None
            for line in p.stdout:
                f.write(line);f.flush();print(line,end='',flush=True)
            return p.wait()
    return subprocess.run([str(c) for c in cmd],cwd=cwd).returncode


def checked(cmd,**kwargs):
    rc=run_command(cmd,**kwargs)
    if rc:raise RuntimeError(f'Command failed with exit {rc}: {cmd[0]} (log: {kwargs.get("log")})')


def details(path):
    p=subprocess.run(['ffprobe','-v','error','-select_streams','v:0',
                      '-show_entries','stream=width,height,r_frame_rate,avg_frame_rate,nb_frames',
                      '-of','json',str(path)],capture_output=True,text=True,check=True)
    return json.loads(p.stdout)['streams'][0]


def make_clip(original,dest,start,duration,force):
    if dest.exists() and dest.stat().st_size>100000 and not force:
        print('Reuse existing full-quality clip',dest)
        return
    dest.parent.mkdir(parents=True,exist_ok=True)
    temp=dest.with_name(dest.stem+'.pending.mp4')
    # Accurate segment boundaries; preserve native dimensions, frame rate and aspect.
    # Re-encoding is necessary for frame-exact trim (stream-copy isn't keyframe-exact).
    checked(['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-y',
             '-ss',f'{start:.5f}','-i',str(original),'-t',f'{duration:.5f}',
             '-map','0:v:0','-an','-sn','-dn',
             '-c:v','libx264','-preset','slow','-crf','16',
             '-pix_fmt','yuv420p',str(temp)])
    if temp.stat().st_size<100_000:raise RuntimeError('Empty or unusually small clip')
    temp.replace(dest)


def docker_base(a,case_dir):
    return ['docker','run','--rm','--runtime=nvidia',
            '-e','NVIDIA_VISIBLE_DEVICES=nvidia.com/gpu=all',
            '-e','HOME=/tmp',
            '--user',f'{os.getuid()}:{os.getgid()}',
            '--ipc=host','--shm-size=8g',
            '-v',f'{a.repo}:/fitcoach:ro',
            '-v',f'{ROOT / "scripts"}:/formsense-scripts:ro',
            '-v',f'{a.assets}:/models:ro',
            '-v',f'{case_dir}:/workspace',
            '-w','/fitcoach','-e','PYTHONPATH=/fitcoach:/formsense-scripts',
            'formsense-fitcoach-upstream:latest']


def case_run(a,spec,segment,case_dir,source):
    name=spec['exercise']
    if name=='bicep-curl':prompt='bicep curls'
    elif name=='shoulder-raise':prompt='shoulder raises'
    elif name=='squat':prompt='squats'
    else:raise RuntimeError(f'Unsupported exercise {name}')
    case_dir.mkdir(parents=True,exist_ok=True)
    if a.force:
        for old_output in ('report.json', 'streamvlm.json'):
            (case_dir / old_output).unlink(missing_ok=True)
    clip=case_dir/'source_quality_clip.mp4'
    start=max(0.0,segment['start_frame']/FPS-1.0)
    duration=(segment['end_frame']-segment['start_frame'])/FPS+2.0
    if start==0.0:duration-=max(0.0,1.0-segment['start_frame']/FPS)
    manifest={
        'sourceVideo':str(source),'dataset':'MM-Fit',
        'datasetSource':'https://zenodo.org/records/7672767',
        'exercise':name,'promptExercise':prompt,'labelledReps':segment['gt_reps'],
        'activityLabel':segment['activity'],
        'sourceStartSeconds':round(start,3),'clipSeconds':round(duration,3),
        'nativeSourceVideo':details(source),
        'settings':{
            'clip':'Native width, height and FPS; high quality x264 CRF16 slow; audio removed',
            'MediaPipe':'Every decoded frame at native source FPS; Full landmarker',
            'Qualcomm':'Pretrained EfficientNet-3D; official 4 Hz feature output; one whole-set pass; no chunking',
            'generation':'Greedy decoding, official max feedback length 128',
            'languageModelDevice':a.llm_device,
        },
        'note':'MM-Fit label is supplied to both systems. Rep label used only for evaluation.',
    }
    (case_dir/'quality_manifest.json').write_text(json.dumps(manifest,indent=2))
    if (case_dir/'report.json').exists() and not a.force:
        print('CACHED COMPLETED:',case_dir,flush=True)
        return
    print(f'\n### {spec["id"]} {name}: {segment["gt_reps"]} annotated reps, {duration:.1f}s, source offset {start:.1f}s ###',flush=True)
    make_clip(source,clip,start,duration,a.force)
    print('Full-quality clip:',details(clip),flush=True)
    # Independent high-quality MediaPipe runner processes every decoded frame,
    # bypassing the original 12-FPS default and 30-FPS hard cap.
    # Reuse finished native-FPS MediaPipe data after a later-stage failure.
    pose_summary = case_dir/'pose/analysis.json'
    pose_landmarks = case_dir/'pose/poses.jsonl'
    if (not a.force and pose_summary.is_file() and pose_landmarks.is_file()
            and pose_landmarks.stat().st_size > 0):
        print('REUSING FULL-FRAME MEDIAPIPE:',pose_summary,flush=True)
    else:
        checked([ROOT/'.venv/bin/python','scripts/mediapipe_maxquality.py',clip,
                 '--exercise',name,'--out',case_dir/'pose'],
                log=case_dir/'pose.log')
    work=case_dir/'upstream_work'
    checked([ROOT/'.venv/bin/python','scripts/qualcomm_prepare_video.py',clip,work])
    # Check the known nanosecond timestamp bug has been patched in installed code.
    import numpy as np
    vt=np.load(work/'9999_timestamps.npy',allow_pickle=False)
    if len(vt)<16 or (float(vt[-1]-vt[0])/1e9)<2.0:
        raise RuntimeError('Video timestamps must be in nanoseconds; run the prior timestamp fix.')
    dock=docker_base(a,case_dir)
    checked(dock+['python','scripts/extract_efficientnet_features.py',
                  '--data_dir','/workspace/upstream_work',
                  '--model_dir',a.eff_model_dir,'--overwrite'],
            log=case_dir/'extract.log')
    feat=work/'efficientnet_features/9999_features.npy'
    stamp=work/'efficientnet_features/9999_timestamps.npy'
    arr=np.load(feat,mmap_mode='r',allow_pickle=False)
    ts=np.load(stamp,allow_pickle=False)
    if arr.ndim!=4 or len(arr)<3 or len(ts)!=len(arr):
        raise RuntimeError('Qualcomm features invalid after extraction')
    print('FEATURES VERIFIED:',arr.shape,'timestamps:',ts.shape,flush=True)
    checked(dock+['python','/formsense-scripts/streamvlm_infer_maxquality.py',
                  '--device',a.llm_device,'--llama-dir','/models/llama2',
                  '--checkpoint',a.checkpoint,
                  '--features','/workspace/upstream_work/efficientnet_features/9999_features.npy',
                  '--timestamps','/workspace/upstream_work/efficientnet_features/9999_timestamps.npy',
                  '--exercise',prompt,'--max-feedback-length','128',
                  '--output','/workspace/streamvlm.json'],
            log=case_dir/'streamvlm.log')
    checked([ROOT/'.venv/bin/python','scripts/streamvlm_merge.py',
             case_dir/'pose/analysis.json',case_dir/'streamvlm.json',case_dir/'report.json'])


def report_summary(case_dir,spec,seg,status,error):
    row=dict(workout=spec['id'],exercise=spec['exercise'],source_label=seg['activity'],
             expected_reps=seg['gt_reps'],counted_reps='',absolute_error='',
             coaching_events='',peak_gpu_vram_gib='',full_clip_single_pass='',
             status=status,result_directory=str(case_dir),error=error)
    p=case_dir/'pose/analysis.json'
    if p.is_file():
        try:
            pose=json.loads(p.read_text());row['counted_reps']=pose.get('repCount','')
            if isinstance(row['counted_reps'],int):row['absolute_error']=abs(row['counted_reps']-seg['gt_reps'])
        except (OSError,ValueError):pass
    p=case_dir/'streamvlm.json'
    if p.is_file():
        try:
            v=json.loads(p.read_text());row['coaching_events']=len(v.get('feedback',[]))
            row['peak_gpu_vram_gib']=v.get('peakCudaMemoryReservedGiB')
            row['full_clip_single_pass']=v.get('wholeSetSinglePass')
        except (OSError,ValueError):pass
    return row


def write_csv(p,rows):
    if not rows:return
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print('UPDATED BENCHMARK',p,flush=True)
    for r in rows:
        print(f" {r['workout']}/{r['exercise']}: {r['status']}; "
              f"labels={r['expected_reps']} MediaPipe={r['counted_reps']} "
              f"feedback={r['coaching_events']} VRAM={r['peak_gpu_vram_gib']}",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--count',type=int,choices=(1,2,3),default=3)
    p.add_argument('--one-per-exercise',action='store_true',
                   help='Three previously tested longest sets only; default runs ALL labeled sets')
    p.add_argument('--force',action='store_true',help='Redo even if previous result exists')
    p.add_argument('--llm-device',choices=('cuda','cpu'),default='cuda',
                   help='Keep a full unchunked set; cuda uses 3090, cpu is slower but can handle GPU OOM')
    p.add_argument('--out',default='output/mmfit_maxquality')
    p.add_argument('--labels-zip',default=os.environ.get('MMFIT_LABELS_ZIP'))
    p.add_argument('--source',default='output/mmfit_benchmark/source_videos')
    args=p.parse_args()
    args.repo=(ROOT/'external/FitCoach').resolve()
    args.assets=(ROOT/'models/qualcomm').resolve()
    source_dir=(ROOT/args.source).resolve()
    out=(ROOT/args.out).resolve();out.mkdir(parents=True,exist_ok=True)
    if not (args.assets/'asset_paths.json').is_file():p.error('Qualcomm model assets missing')
    if not args.repo.is_dir():p.error('Qualcomm FitCoach repo missing')
    asset_info=json.loads((args.assets/'asset_paths.json').read_text())
    args.eff_model_dir='/models/'+str(Path(asset_info['efficientnet_dir']).resolve().relative_to(args.assets))
    args.checkpoint='/models/'+str(Path(asset_info['streamvlm_checkpoint']).resolve().relative_to(args.assets))
    if not (ROOT/'.venv/bin/formsense-ai').is_file():p.error('MediaPipe environment missing')
    # Verify pre-existing RGB files; do NOT download them again.
    for spec in CASES[:args.count]:
        src=source_dir/f'{spec["id"]}_rgb.mp4'
        if not src.is_file():p.error('Cached RGB file missing: '+str(src))
        print('CHECKING EXISTING VIDEO:',src,flush=True)
        if md5(src)!=spec['md5']:p.error('Video MD5 mismatch: '+str(src))
        print(' VERIFIED MD5:',src.name,flush=True)
    label_data=fetch_labels([s['id'] for s in CASES[:args.count]], args.labels_zip)
    rows=[]
    for spec in CASES[:args.count]:
        matches=[r for r in label_data[spec['id']]
                 if r['activity']==spec['activity'] and
                    (r['end_frame']-r['start_frame'])/FPS>=8]
        if not matches:
            print('WARNING: no valid sets for',spec['id'],file=sys.stderr)
            continue
        if args.one_per_exercise:
            matches=[max(matches,key=lambda x:x['end_frame']-x['start_frame'])]
        print(f'== {spec["id"]}: {len(matches)} full labeled {spec["exercise"]} sets ==',flush=True)
        for i,seg in enumerate(matches,1):
            case_dir=out/'results'/f'{spec["id"]}_{spec["exercise"]}_set{i:02d}'
            try:
                was_cached=(case_dir/'report.json').exists() and not args.force
                case_run(args,spec,seg,case_dir,source_dir/f'{spec["id"]}_rgb.mp4')
                status='complete_cached' if was_cached else 'complete'
                err=''
            except Exception as e:
                status='failed';err=repr(e)
                print('FAILED',case_dir,err,file=sys.stderr,flush=True)
            rows.append(report_summary(case_dir,spec,seg,status,err))
            write_csv(out/'summary.csv',rows)
    print('\nFINAL CSV:',out/'summary.csv',flush=True)
    if not rows or any(r['status']=='failed' for r in rows):
        raise SystemExit('Some full-quality cases failed. See per-set logs; no context was silently reduced.')

if __name__=='__main__':main()
