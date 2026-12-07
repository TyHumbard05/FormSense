#!/usr/bin/env python3
"""Download real official Qualcomm Stream-VLM and Meta LLaMA 2 weights (no substitute LLM).

Requires explicit license acceptance. Does not fetch gated LLaMA weights without access.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import shutil
import os

RELEASE = 'https://github.com/Qualcomm-AI-research/FitCoach/releases/download/v1.0/'
SEGMENTS = [f'streamvlm_weights.tar.gz.{s}' for s in ('aa','ab','ac','ad','ae','af')]
EFF = 'efficientnet_3d_cnn_weights.tar.gz'
LLAMA_ID = 'meta-llama/Llama-2-7b-hf'

def run(*args):
    print('+', ' '.join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args],check=True)

def fetch(target, url):
    target.parent.mkdir(parents=True,exist_ok=True)
    # curl -C - resumes interrupted downloads; checking tar integrity later catches truncation.
    if target.exists() and target.stat().st_size>0:
        print('Already downloaded:',target, '(later verified by archive extraction)')
        return
    partial=target.with_name(target.name+'.part')
    run('curl','--fail','--location','--retry','5','--retry-delay','5','--continue-at','-',
        '--output', partial, url)
    if not partial.is_file() or partial.stat().st_size==0:
        raise RuntimeError('Empty download: '+str(partial))
    partial.replace(target)

def safe_extract(source,folder):
    # The official archives are only extracted after their full gzip stream is verified.
    # Refuse absolute paths / traversal and links, so downloaded data cannot escape asset dir.
    import tarfile
    dest=folder.resolve()
    with tarfile.open(source,'r:*') as tar:
        members=tar.getmembers()
        for m in members:
            resolved=(folder/m.name).resolve()
            if not resolved.is_relative_to(dest) or m.issym() or m.islnk() or m.isdev():
                raise ValueError(f'Unsafe upstream archive entry: {m.name}')
        tar.extractall(folder,members=members) # members validated against traversal and links above

def ensure_assets(dest):
    downloads=dest/'archives'
    downloads.mkdir(parents=True,exist_ok=True)
    # Fail early on missing Meta approval rather than downloading six large files first.
    print('Downloading gated Meta LLaMA 2 from Hugging Face. Approval required.',flush=True)
    try:
        from huggingface_hub import snapshot_download
        snapshot_download(repo_id=LLAMA_ID, local_dir=str(dest/'llama2'),
                          allow_patterns=['*.json','*.safetensors','*.bin','*.model','tokenizer*','*.txt'])
    except Exception as e:
        raise SystemExit('Llama 2 access/download failed. Request access at https://huggingface.co/'+LLAMA_ID+
            ' then authenticate with `hf auth login` or export HF_TOKEN; rerun installer. Error: '+str(e))
    for name in [EFF,*SEGMENTS]:
        p=downloads/name
        fetch(p,RELEASE+name)
    ef=dest/'efficientnet'
    sv=dest/'streamvlm'
    ef.mkdir(exist_ok=True);sv.mkdir(exist_ok=True)
    if not any(ef.rglob('efficientnet4Lite_1.8.3.checkpoint')):
        print('Extracting EfficientNet-3D checkpoint ...',flush=True)
        safe_extract(downloads/EFF,ef)
    if not any(sv.rglob('state_dict.pth.tar')):
        print('Recombining six split Stream-VLM archives ...',flush=True)
        combined=downloads/'streamvlm_weights.tar.gz'
        temp=downloads/'streamvlm_weights.tar.gz.partial'
        with temp.open('wb') as out:
            for piece in SEGMENTS:
                with (downloads/piece).open('rb') as src:shutil.copyfileobj(src,out,16*1024*1024)
        temp.replace(combined)
        print('Extracting Stream-VLM weights ...',flush=True)
        safe_extract(combined,sv)
    verify(dest)

def verify(dest):
    sv=list((dest/'streamvlm').rglob('state_dict.pth.tar'))
    ef=list((dest/'efficientnet').rglob('efficientnet4Lite_1.8.3.checkpoint'))
    llama=dest/'llama2'
    if len(sv)!=1 or len(ef)!=1 or not (llama/'config.json').is_file() or not any(llama.glob('*.safetensors')) and not any(llama.glob('*.bin')):
        raise SystemExit(f'Incomplete assets: {len(sv)} Stream-VLM checkpoint(s), {len(ef)} EfficientNet checkpoint(s); llama config: {(llama/"config.json").exists()}')
    found={'streamvlm_checkpoint':str(sv[0]),'streamvlm_checkpoint_dir':str(sv[0].parent),
           'efficientnet_dir':str(ef[0].parent),'llama_dir':str(llama.resolve())}
    import json
    (dest/'asset_paths.json').write_text(json.dumps(found,indent=2))
    print('ASSET CHECK PASS:',json.dumps(found,indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=['download','verify'])
    ap.add_argument('--destination',required=True);ap.add_argument('--accept-licenses',action='store_true')
    a=ap.parse_args();d=Path(a.destination).expanduser().resolve();d.mkdir(parents=True,exist_ok=True)
    if a.action=='download':
        if not a.accept_licenses:ap.error('Pass --accept-licenses after reviewing upstream terms')
        ensure_assets(d)
    else:verify(d)
