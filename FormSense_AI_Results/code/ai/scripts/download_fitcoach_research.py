#!/usr/bin/env python3
"""Research-only checkpoint fetcher for Qualcomm's official FitCoach baseline.

This script DOWNLOADS third-party files, but does not integrate their original evaluation
code or run them. Requires acceptance of the upstream model/data license(s) separately.
"""
import argparse
from pathlib import Path
from urllib.request import urlopen, Request
import shutil

BASE='https://github.com/Qualcomm-AI-research/FitCoach/releases/download/v1.0/'
ASSETS=['efficientnet_3d_cnn_weights.tar.gz']+[f'streamvlm_weights.tar.gz.{x}' for x in ('aa','ab','ac','ad','ae','af')]

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--destination',required=True,help='Large-capacity persistent directory; not your Mill home quota')
    p.add_argument('--i-accept-upstream-terms',action='store_true',help='Explicitly confirm that you reviewed the licenses')
    args=p.parse_args()
    if not args.i_accept_upstream_terms:
        p.error('Read the Qualcomm FitCoach software evaluation license and QEVD research license first; then confirm explicitly')
    dest=Path(args.destination).expanduser().resolve()
    dest.mkdir(parents=True,exist_ok=True)
    print('Downloads are research assets only; no automatic inference integration.')
    for name in ASSETS:
        target=dest/name
        if target.exists() and target.stat().st_size>0:
            print('Already present (not checksum verified):',target)
            continue
        temp=dest/(name+'.partial')
        print('Downloading',name,flush=True)
        req=Request(BASE+name,headers={'User-Agent':'FormSense-research-downloader/1.0'})
        with urlopen(req,timeout=120) as response, temp.open('wb') as f:
            shutil.copyfileobj(response,f)
        temp.replace(target)
    print('Files saved in',dest)
    print('Follow https://github.com/Qualcomm-AI-research/FitCoach for the original Docker, LLaMA-2-7B weights, feature extractor and eval workflow.')
    print('The pretrained Stream-VLM does NOT run in the FormSense live inference service.')

if __name__=='__main__': main()
