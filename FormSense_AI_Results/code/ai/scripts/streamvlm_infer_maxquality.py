#!/usr/bin/env python3
"""Whole-exercise-set Qualcomm Stream-VLM inference, no 10-second chunking.

Uses the actual pretrained Qualcomm model and extractor features. The model's
trained feature frequency (4 Hz) is unchanged. A single full segment is used
for generation, with Qualcomm's evaluation max_feedback_length=128.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import yaml

from src.model_helpers import make_model
from src.constants import VISION_TOKEN
from src.fitness_datasets.fitcoach import single_exercise_system_prompt
from streamvlm_infer import parse_feedback


def run(args):
    cfg = yaml.safe_load(Path(args.config).read_text())
    kwargs = dict(cfg['model']['kwargs'])
    kwargs.update(checkpoint_path=args.checkpoint, bf16=args.device == 'cuda', fp16=False)
    # Qualcomm's original model loader; no replacement generic language model.
    print('Loading original Qualcomm Stream-VLM on', args.device, flush=True)
    t0 = time.monotonic()
    model = make_model(args.llama_dir, device=args.device, **kwargs)
    model.eval()
    if args.device == 'cuda':
        torch.cuda.reset_peak_memory_stats()
        print('GPU:', torch.cuda.get_device_name(0), flush=True)
    features = np.load(args.features, mmap_mode='r', allow_pickle=False)
    timestamps = np.load(args.timestamps, allow_pickle=False)
    if features.ndim != 4 or len(features) < 3:
        raise ValueError(f'Invalid EfficientNet features: {features.shape}')
    if timestamps.ndim != 1 or len(timestamps) != len(features):
        raise ValueError(f'Invalid feature timestamps: {timestamps.shape}')
    if not np.all(np.diff(timestamps) > 0):
        raise ValueError('Feature timestamps not strictly increasing')
    print(f'WHOLE-SET INFERENCE: {len(features)} visual features in ONE pass; '
          f'length={(timestamps[-1] - timestamps[0]):.2f}s; '
          f'max feedback tokens={args.max_feedback_length}', flush=True)
    prompt = single_exercise_system_prompt(args.exercise.strip()) + VISION_TOKEN
    ids = model.tokenizer.encode(prompt)
    vision_mask = [2 if i == model.special_tokens_dict[VISION_TOKEN] else 0 for i in ids]
    # Copy mmap into writable memory to avoid non-writable NumPy tensor warning.
    data = np.array(features, copy=True)
    t1 = time.monotonic()
    with torch.inference_mode():
        output = model.generate(input_prompt=ids, video=data,
                                vision_xattn_mask=vision_mask,
                                feats_frequency=4,
                                max_feedback_length=args.max_feedback_length,
                                do_sample=False, temperature=0.0)
    feedback = parse_feedback(output[0], model, 4)
    peak_allocated = None
    peak_reserved = None
    if args.device == 'cuda':
        torch.cuda.synchronize()
        peak_allocated = round(torch.cuda.max_memory_allocated() / (1024**3), 2)
        peak_reserved = round(torch.cuda.max_memory_reserved() / (1024**3), 2)
        print(f'Peak GPU memory: allocated={peak_allocated} GiB, reserved={peak_reserved} GiB', flush=True)
    result = {
        'model': 'Qualcomm Stream-VLM (original checkpoint)',
        'device': args.device, 'exercise': args.exercise,
        'wholeSetSinglePass': True,
        'visualFeatures': len(features),
        'visualFeaturesPerSecond': 4,
        'maxFeedbackLength': args.max_feedback_length,
        'modelLoadSeconds': round(t1 - t0, 2),
        'inferenceSeconds': round(time.monotonic() - t1, 2),
        'peakCudaMemoryAllocatedGiB': peak_allocated,
        'peakCudaMemoryReservedGiB': peak_reserved,
        'promptType': 'exercise name supplied; this is NOT blind exercise recognition',
        'feedback': feedback, 'status': 'complete',
        'warning': 'Generated coaching is unverified; may miss or invent form errors.',
    }
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(result, indent=2))
    print('QUALCOMM WHOLE-SET GENERATION COMPLETE',len(feedback),'feedback events', flush=True)
    for event in feedback:
        print(f"  @ {event['timeSeconds']:7.2f}s {event['text']}",flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--llama-dir', required=True)
    p.add_argument('--checkpoint', required=True)
    p.add_argument('--features', required=True)
    p.add_argument('--timestamps', required=True)
    p.add_argument('--exercise', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--config', default='/fitcoach/configs/base.yaml')
    p.add_argument('--device', choices=['cuda', 'cpu'], default='cuda')
    p.add_argument('--max-feedback-length', type=int, default=128)
    args = p.parse_args()
    if not 1 <= args.max_feedback_length <= 512:
        p.error('--max-feedback-length must be 1..512')
    try:
        run(args)
    except (RuntimeError, ValueError, ImportError, torch.cuda.OutOfMemoryError) as exc:
        print('MAX-QUALITY STREAMVLM ERROR:',repr(exc),file=sys.stderr,flush=True)
        if 'out of memory' in str(exc).lower() or isinstance(exc,torch.cuda.OutOfMemoryError):
            sys.exit(42)
        raise


if __name__ == '__main__':
    main()
