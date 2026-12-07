#!/usr/bin/env python3
"""Independent MM-Fit real-video benchmark for FormSense + Qualcomm Stream-VLM.

Downloads RGB recordings from the official MM-Fit Zenodo archive and uses MM-Fit's
published per-set labels from its original ZIP archive (HTTP range requests), without
pulling the entire original sensor archive. Three different people/workouts and three
exercise types, matching the FormSense Android app's supported exercise IDs.

This is NOT a form-accuracy ground-truth dataset. Rep counts are external annotations.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

RECORD = "https://zenodo.org/records/7672767/files/"
LABELS_ZIP = "https://s3.eu-west-2.amazonaws.com/vradu.uk/mm-fit.zip"
# Confirmed file/checksum identifiers from MM-Fit Zenodo dataset v2.
CASES = [
    {"id": "w19", "exercise": "squat", "activity": "squats", "md5": "5d5f8dd6434deffba8842cfefe0101db"},
    {"id": "w16", "exercise": "bicep-curl", "activity": "bicep_curls", "md5": "fb72897e28c1481a0ca93a0716b3e238"},
    {"id": "w17", "exercise": "shoulder-raise", "activity": "lateral_shoulder_raises", "md5": "97b36eff9989b797368040d1ef8d4ebb"},
]
# MM-Fit labels are [start frame, end frame, reps, exercise] and video is ~30 Hz.
# Timestamp alignment is approximate and should be visually checked before scoring.
FPS = 30.0


def sh(cmd: list[str], *, log=None, cwd=None) -> int:
    print("+", " ".join(str(x) for x in cmd), flush=True)
    if log is not None:
        with Path(log).open("w", encoding="utf8") as f:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 cwd=cwd, text=True, bufsize=1, errors='replace')
            assert p.stdout is not None
            for line in p.stdout:
                f.write(line)
                f.flush()
                print(line, end='', flush=True)
            return p.wait()
    return subprocess.run(cmd, cwd=cwd).returncode


def md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(16*1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def download_with_resume(url: str, dst: Path, expected: str):
    """Stream/resume a large RGB video. Never treat a partial response as complete."""
    import requests
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size:
        if md5(dst) == expected:
            print(f"Verified cached: {dst.name}", flush=True)
            return
        print(f"Incomplete/incorrect cached file found: {dst}. Trying to resume.")
        dst.rename(dst.with_name(dst.name+".part"))
    part = dst.with_name(dst.name+".part")
    for attempt in range(1,5):
        existing = part.stat().st_size if part.exists() else 0
        headers = {"Range":f"bytes={existing}-"} if existing else {}
        try:
            with requests.get(url, headers=headers, stream=True, timeout=(30,180), allow_redirects=True) as r:
                if r.status_code == 416 and existing:
                    part.rename(dst)
                    if md5(dst)==expected:return
                    dst.unlink()
                    raise RuntimeError("HTTP range already complete but checksum did not match")
                r.raise_for_status()
                mode="ab" if existing and r.status_code==206 else "wb"
                if existing and r.status_code!=206:
                    print(f"Server did not honor Range; restarting {dst.name} from beginning.")
                total=r.headers.get("Content-Length")
                print(f"Downloading {dst.name}: status {r.status_code}, size {total or 'unknown'} bytes",flush=True)
                with part.open(mode) as f:
                    last=0
                    for chunk in r.iter_content(chunk_size=4*1024*1024):
                        if chunk:
                            f.write(chunk)
                            now=time.monotonic()
                            if now-last>=15:
                                print(f"  {part.stat().st_size / (1024**2):.0f} MiB saved",flush=True)
                                last=now
            if md5(part)!=expected:
                raise RuntimeError(f"MD5 mismatch for {dst.name}; expected {expected}. File may be incomplete. Do not use it.")
            part.rename(dst)
            print(f"MD5 VERIFIED {dst.name}: {dst.stat().st_size/1024**2:.1f} MiB", flush=True)
            return
        except (requests.RequestException, OSError) as e:
            print(f"Download retry {attempt}/4 due to {e}",file=sys.stderr,flush=True)
            if attempt>=4:raise
            time.sleep(min(30,attempt*3))
    raise RuntimeError("Downloading source video failed")


def load_labels_from_zip(names_and_read, workout: str):
    names,reader=names_and_read
    suffix=f"{workout}_labels.csv"
    matches=[name for name in names if Path(name).name.lower()==suffix]
    if len(matches)!=1:
        raise ValueError(f"Could not find exactly one '{suffix}' in MM-Fit labels ZIP. Matches: {matches[:4]}")
    rows=[]
    for item in csv.reader(io.StringIO(reader(matches[0]).decode('utf-8-sig'))):
        if len(item)<4:continue
        try:
            row={"start_frame":int(item[0]),"end_frame":int(item[1]),"gt_reps":int(item[2]),"activity":item[3].strip().lower()}
        except ValueError:
            continue
        if row["end_frame"]>row["start_frame"]:rows.append(row)
    if not rows:raise ValueError(f"No valid activity labels in {matches[0]}")
    return rows


def fetch_labels(workouts, labels_zip: str | None):
    label_map={}
    if labels_zip:
        from zipfile import ZipFile
        print("Using local MM-Fit labels ZIP",labels_zip,flush=True)
        with ZipFile(labels_zip) as z:
            for w in workouts:label_map[w]=load_labels_from_zip((z.namelist(),z.read),w)
    else:
        try:from remotezip import RemoteZip
        except ImportError as e:raise RuntimeError('Install `remotezip` in .assets-venv first.') from e
        print("Reading MM-Fit labels via HTTP Range (without downloading 3.6GB sensor ZIP)...",flush=True)
        try:
            with RemoteZip(LABELS_ZIP, timeout=90) as z:
                for w in workouts:label_map[w]=load_labels_from_zip((z.namelist(),z.read),w)
        except Exception as e:
            raise RuntimeError("Could not read MM-Fit labels remotely. The source S3 server must support HTTP Range. "
                 "You can download the original mm-fit.zip via https://mmfit.github.io/ and rerun with "
                 "--labels-zip /path/to/mm-fit.zip. No video was classified with guessed exercise labels. "
                 f"Original error: {e}") from e
    return label_map


def select_segment(labels, activity: str):
    matches=[r for r in labels if r['activity']==activity and (r['end_frame']-r['start_frame'])/FPS>=8]
    if not matches:
        distinct=sorted(set(x['activity'] for x in labels))
        raise RuntimeError(f"No >=8-second '{activity}' set. Available: {distinct}")
    # Pick the longest complete set (up to 90s video for a reasonable first model test).
    r=max(matches,key=lambda item:item['end_frame']-item['start_frame']).copy()
    start=max(0.,r['start_frame']/FPS-1.0)
    length=(r['end_frame']-r['start_frame'])/FPS + 2.0
    # A long entire labeled set is preferred for repetition evaluation.
    r.update(start_seconds=round(start,3), duration_seconds=round(min(90.,length),3),
             full_set_in_clip=(length<=90.0))
    return r


def make_clip(source: Path, target: Path, segment: dict, force: bool):
    if target.is_file() and target.stat().st_size>100_000 and not force:
        print("Using prepared clip",target,flush=True);return
    target.parent.mkdir(parents=True,exist_ok=True)
    tmp=target.with_suffix('.working.mp4')
    command=['ffmpeg','-nostdin','-hide_banner','-loglevel','warning','-y',
        '-ss',str(segment['start_seconds']),'-i',str(source),
        '-t',str(segment['duration_seconds']),
        '-vf','scale=960:-2:force_original_aspect_ratio=decrease:force_divisible_by=2,fps=16',
        '-an','-c:v','libx264','-preset','veryfast','-crf','24',str(tmp)]
    if sh(command):raise RuntimeError(f'ffmpeg failed to clip {source.name}')
    if not tmp.is_file() or tmp.stat().st_size<100000:raise RuntimeError('Video clip creation produced no usable MP4')
    tmp.replace(target)


def summary_case(spec, case_dir: Path, manifest, status, error=None):
    row={'video':spec['id'],'exercise':spec['exercise'],'activity_label':manifest['activity'],
         'labelled_reps':manifest['gt_reps'] if manifest.get('full_set_in_clip') else None,
         'clip_duration_sec':manifest['duration_seconds'],
         'status':status,'predicted_reps':None,'absolute_rep_error':None,'qualcomm_feedback_count':0,
         'result_directory':str(case_dir),'error':error or ''}
    report=case_dir/'report.json'
    if report.is_file():
        try:
            x=json.loads(report.read_text())
            row['predicted_reps']=x.get('repCount')
            row['qualcomm_feedback_count']=len(x.get('coachingSuggestions',[]))
            if isinstance(row['predicted_reps'],int) and isinstance(row['labelled_reps'],int):
                row['absolute_rep_error']=abs(row['predicted_reps']-row['labelled_reps'])
        except (ValueError,TypeError,KeyError):pass
    return row


def write_summary(path:Path,items:list):
    if not items:return
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='',encoding='utf8') as f:
        w=csv.DictWriter(f,fieldnames=list(items[0]));w.writeheader();w.writerows(items)
    (path.parent/'results.json').write_text(json.dumps(items,indent=2))
    print('SUMMARY:',path,flush=True)
    for r in items:
        print(f" {r['video']} {r['exercise']}: {r['status']}; labelled reps={r['labelled_reps']}; "
              f"MediaPipe reps={r['predicted_reps']}; Qualcomm feedback={r['qualcomm_feedback_count']}",flush=True)


def run(args):
    root=Path(__file__).resolve().parent.parent
    out=(root/args.out).resolve()
    raw=out/'source_videos';clips=out/'clips';results=out/'results'
    for d in (out,raw,clips,results):d.mkdir(parents=True,exist_ok=True)
    selected=CASES[:args.count]
    print('MM-Fit source: https://zenodo.org/records/7672767 ; independent research dataset, CC BY 4.0.',flush=True)
    print('Original RGB download approx: '+', '.join(f"{x['id']}" for x in selected),flush=True)
    if args.dry_run:
        print('Dry run. Downloaded videos not required. No model inference performed.');return
    if not shutil.which('ffmpeg'):
        raise RuntimeError('ffmpeg is required: sudo apt install ffmpeg')
    labels=fetch_labels([case['id'] for case in selected], args.labels_zip)
    summary=[]
    for spec in selected:
        w=spec['id'];act=spec['activity'];ex=spec['exercise']
        segment=select_segment(labels[w],act)
        manifest={**segment,'dataset':'MM-Fit','dataset_record':'https://zenodo.org/records/7672767',
                  'video_id':w,'exercise':ex,
                  'warning':'Ground-truth reps apply only to the full set; frame timing is approximate and must be reviewed.'}
        case_dir=results/f'{w}_{ex}';case_dir.mkdir(parents=True,exist_ok=True)
        (case_dir/'dataset_ground_truth.json').write_text(json.dumps(manifest,indent=2))
        video=raw/f'{w}_rgb.mp4';sample=clips/f'{w}_{ex}.mp4'
        print(f"\n=== {w}: {ex} label reps={segment['gt_reps']} "
              f"start={segment['start_seconds']}s duration={segment['duration_seconds']}s ===",flush=True)
        download_with_resume(RECORD+video.name+'?download=1',video,spec['md5'])
        make_clip(video,sample,segment,args.force)
        print(f"Sample ready: {sample} ({sample.stat().st_size/1024**2:.1f}MiB)",flush=True)
        if args.prepare_only:
            summary.append(summary_case(spec,case_dir,manifest,'prepared_only'))
        elif (case_dir/'report.json').is_file() and not args.force:
            print('Already tested; skipping inference. Use --force to rerun.');summary.append(summary_case(spec,case_dir,manifest,'complete_cached'))
        else:
            cmd=['bash',str(root/'scripts/run_streamvlm_video.sh'),str(sample),ex,str(case_dir),'--device',args.device]
            log=case_dir/'inference.log'
            print('Launching MediaPipe + genuine Qualcomm Stream-VLM. Log:',log,flush=True)
            rc=sh(cmd,log=log,cwd=root)
            if rc==0 and (case_dir/'report.json').is_file():
                summary.append(summary_case(spec,case_dir,manifest,'complete'))
                try:
                    coach=json.loads((case_dir/'streamvlm.json').read_text())
                    for event in coach.get('feedback',[])[:5]:
                        print(f"  Qualcomm @ {event.get('timeSeconds')}s: {event.get('text')}",flush=True)
                except (ValueError,OSError):pass
            else:
                print('INFERENCE FAILED for',w,': see',log,'(no fabricated output)',flush=True)
                summary.append(summary_case(spec,case_dir,manifest,f'failed_exit_{rc}',str(log)))
        write_summary(out/'summary.csv',summary)
    print('\nFinished. Generated video clips: '+str(clips))
    print('Results and model feedback: '+str(results))
    print('Comparison CSV: '+str(out/'summary.csv'))
    if any(item['status'].startswith('failed') for item in summary):
        raise RuntimeError('At least one real-model test failed; inspect its inference.log before continuing.')


def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    p.add_argument('--count',type=int,choices=(1,2,3),default=3,help='Number of distinct workout test cases')
    p.add_argument('--device',choices=('auto','cuda','hybrid','cpu'),default='auto')
    p.add_argument('--labels-zip',default=os.environ.get('MMFIT_LABELS_ZIP'))
    p.add_argument('--out',default='output/mmfit_benchmark')
    p.add_argument('--prepare-only',action='store_true',help='Download/clip only, do not run AI')
    p.add_argument('--dry-run',action='store_true',help='Check local script without network')
    p.add_argument('--force',action='store_true',help='Regenerate clips/inferences')
    a=p.parse_args()
    try:run(a)
    except Exception as e:
        print('MM-FIT BENCHMARK ERROR:',e,file=sys.stderr,flush=True)
        raise SystemExit(1) from e

if __name__=='__main__':main()
