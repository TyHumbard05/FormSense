#!/usr/bin/env python3
"""Explicit model downloads. No network access when running the engine."""
import argparse
from pathlib import Path
import shutil
from huggingface_hub import hf_hub_download, snapshot_download

ROOT=Path(__file__).resolve().parents[1]


def main():
    p=argparse.ArgumentParser()
    p.add_argument('model',choices=['pose','text-llm','all'])
    p.add_argument('--out',default=str(ROOT/'models'))
    args=p.parse_args()
    out=Path(args.out).resolve()
    out.mkdir(parents=True,exist_ok=True)
    if args.model in ('pose','all'):
        source=hf_hub_download('litert-community/MediaPipe-PoseLandmarker-Full', 'pose_landmarker_full.task')
        dst=out/'pose_landmarker_full.task'
        shutil.copyfile(source,dst)
        print('MediaPipe pretrained Full pose model:',dst)
    if args.model in ('text-llm','all'):
        model='Qwen/Qwen2.5-1.5B-Instruct'
        print('Downloading optional text-only pretrained model. This does not judge workout form.')
        saved=snapshot_download(repo_id=model,local_dir=str(out/'qwen2.5-1.5b-instruct'),
                                allow_patterns=['*.json','*.safetensors','*.model','*.txt','LICENSE','README.md'])
        print('Text model:',saved)

if __name__=='__main__': main()
