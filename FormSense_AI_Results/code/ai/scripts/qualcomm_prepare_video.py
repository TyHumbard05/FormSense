#!/usr/bin/env python3
"""Prepare arbitrary user MP4 for Qualcomm's *real* 3D CNN extractor.

Upstream requires a numeric video basename and matching per-frame timestamp .npy.
Avoid its special rotation behavior for benchmark recordings 0001..0145.
"""
import argparse, shutil
from pathlib import Path
import cv2
import numpy as np

def main():
    a=argparse.ArgumentParser();a.add_argument('video');a.add_argument('working_directory');args=a.parse_args()
    source=Path(args.video).resolve();out=Path(args.working_directory).resolve();out.mkdir(parents=True,exist_ok=True)
    if not source.is_file():a.error(f'Input MP4 not found: {source}')
    cap=cv2.VideoCapture(str(source))
    if not cap.isOpened():a.error('Cannot decode source video')
    fps=float(cap.get(cv2.CAP_PROP_FPS));fps=fps if 1<=fps<=240 else 30.0
    stamps=[];i=0
    while cap.grab():
        # Upstream expects timestamp per encoded frame, not only each 1/4 second sample.
        stamps.append(i/fps)
        i+=1
    cap.release()
    if i<16:a.error('Video too short for 3D CNN; needs at least 16 frames')
    dest=out/'9999.mp4';shutil.copyfile(source,dest)
    np.save(out/'9999_timestamps.npy',np.rint(np.array(stamps,dtype=np.float64)*1_000_000_000).astype(np.int64))
    print(f'QUALCOMM VIDEO READY: {dest} frames={i} fps={fps:.3f} duration={i/fps:.1f}s')
if __name__=='__main__':main()
