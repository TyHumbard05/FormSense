#!/usr/bin/env python3
"""Actual Qualcomm Stream-VLM generation from EfficientNet-3D features.

Execute inside the official Qualcomm FitCoach Docker image, with /fitcoach repository
on PYTHONPATH and model assets mounted at /models. Does not replace Stream-VLM with an LLM.
"""
import argparse
import json
import math
import sys
from pathlib import Path
import numpy as np
import torch
import yaml

from src.model_helpers import make_model
from src.constants import VISION_TOKEN, FEEDBACK_BEGIN_TOKEN, FEEDBACK_END_TOKEN, INFERENCE_SPEED
from src.fitness_datasets.fitcoach import single_exercise_system_prompt


def load_hybrid_model(args,cfg):
    """EXPERIMENTAL 3090+RAM layer offload; original code does NOT support this.

    Build Qualcomm's actual custom model on CPU, load its full checkpoint, and use
    Accelerate hooks to move CPU-resident decoder layers onto CUDA when needed.
    Not benchmarked with real weights. Retain full-CPU fallback if incompatible.
    """
    from accelerate import infer_auto_device_map, dispatch_model
    from transformers import AutoTokenizer
    from src.model_helpers import model_builder_fn
    from src.model_wrappers import StreamVLModelWrapper
    kwargs=dict(cfg['model']['kwargs'])
    for name in ('checkpoint_path','bf16','fp16','trainable','device'):
        kwargs.pop(name,None)
    built=model_builder_fn(args.llama_dir,checkpoint_path=args.checkpoint,
                           torch_dtype=torch.bfloat16,**kwargs)
    core=built['model_module']
    # Reserve ~6 GiB for CUDA activations, video tensors, and decoding cache.
    mem={0:'18GiB','cpu':'85GiB'}
    mapping=infer_auto_device_map(core,max_memory=mem,
                                  no_split_module_classes=['LlamaDecoderLayer'],
                                  dtype=torch.bfloat16)
    print('EXPERIMENTAL HYBRID DEVICE MAP:',mapping,flush=True)
    core=dispatch_model(core,device_map=mapping,offload_buffers=True,
                        offload_dir=str(Path(args.output).parent/'offload'))
    tok=AutoTokenizer.from_pretrained(str(Path(args.checkpoint).parent),trust_remote_code=True)
    wrapper=StreamVLModelWrapper(core,tok,device='cuda:0',train_llm=False,
                                 train_vision=False,train_xattn=False)
    return wrapper


def parse_feedback(output, model, frequency):
    toks=np.asarray(output,dtype=np.int64)
    b=model.special_tokens_dict[FEEDBACK_BEGIN_TOKEN]
    e=model.special_tokens_dict[FEEDBACK_END_TOKEN]
    v=model.special_tokens_dict[VISION_TOKEN]
    idx=np.where(toks==v)[0]
    if not len(idx):return []
    toks=toks[idx[0]:]
    starts=np.where(toks==b)[0];ends=np.where(toks==e)[0]
    results=[];prev_end=1;gen_delay=0.0;elapsed=0.0
    for begin,end in zip(starts,ends):
        if end<=begin:continue
        # Match Qualcomm's timestamp accounting: time while generating speech advances.
        elapsed+=(begin-prev_end-1)/frequency + gen_delay
        text=model.tokenizer.decode(toks[begin+1:end],skip_special_tokens=True).strip()
        if text:results.append({'timeSeconds':round(max(0.0,elapsed),2),'text':text,'source':'qualcomm-streamvlm','reviewed':False})
        gen_delay=(end-begin)/INFERENCE_SPEED
        prev_end=end
    return results


def run(args):
    cfg=yaml.safe_load(Path(args.config).read_text())
    kwargs=dict(cfg['model']['kwargs'])
    kwargs['checkpoint_path']=args.checkpoint
    kwargs['bf16']=bool(args.device in ('cuda','hybrid'))
    kwargs['fp16']=False
    # Official make_model places the FULL model on one device. CPU fallback loads entire
    # research model into RAM, not into GPU VRAM.
    print('Loading REAL Qualcomm Stream-VLM:',args.device,flush=True)
    model=(load_hybrid_model(args,cfg) if args.device=='hybrid' else
           make_model(args.llama_dir,device=args.device,**kwargs))
    model.eval()
    features=np.load(args.features,mmap_mode='r')
    if features.ndim!=4:raise RuntimeError(f'Expected upstream 4-D EfficientNet features, got {features.shape}')
    stamps=np.load(args.timestamps)
    if len(stamps)!=len(features):raise RuntimeError('Feature / timestamp array length mismatch')
    # Inputs may be a multi-minute video. Chunk into <= 10-20 sec segments to cap 3090
    # KV cache usage. Generation timing is reset across chunks and later offset.
    n=max(8,int(args.chunk_seconds*args.fps))
    chunks=math.ceil(len(features)/n);outputs=[]
    prompt=single_exercise_system_prompt(args.exercise.strip())
    if args.extra_instruction:prompt+=' '+args.extra_instruction
    prompt+=VISION_TOKEN
    ids=model.tokenizer.encode(prompt)
    vision_mask=[2 if i==model.special_tokens_dict[VISION_TOKEN] else 0 for i in ids]
    for start in range(0,len(features),n):
        end=min(start+n,len(features))
        part=np.asarray(features[start:end])
        if len(part)<3:continue
        print(f'Generating feedback chunk {1+start//n}/{chunks}, features={len(part)}',flush=True)
        with torch.inference_mode():
            tokens=model.generate(input_prompt=ids,video=part,vision_xattn_mask=vision_mask,
                  feats_frequency=args.fps,max_feedback_length=64,do_sample=False,temperature=0.0)
        responses=parse_feedback(tokens[0],model,args.fps)
        offset=float(stamps[start]-stamps[0])
        for r in responses:r['timeSeconds']=round(r['timeSeconds']+offset,2)
        outputs.extend(responses)
        Path(args.output).parent.mkdir(parents=True,exist_ok=True)
        Path(args.output).write_text(json.dumps({'model':'Qualcomm Stream-VLM','device':args.device,
            'exercise':args.exercise,'feedback':outputs,'status':'partial' if end<len(features) else 'complete',
            'warning':'Generated coaching is unverified; may miss or invent form errors.'},indent=2))
        if args.device!='cpu':torch.cuda.empty_cache()
    print('STREAMVLM GENERATION COMPLETE',len(outputs),'feedback events')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--llama-dir',required=True);p.add_argument('--checkpoint',required=True)
    p.add_argument('--features',required=True);p.add_argument('--timestamps',required=True)
    p.add_argument('--exercise',required=True);p.add_argument('--output',required=True)
    p.add_argument('--config',default='/fitcoach/configs/base.yaml')
    p.add_argument('--device',choices=['cuda','hybrid','cpu'],default='cuda')
    p.add_argument('--chunk-seconds',type=int,default=10);p.add_argument('--fps',type=int,default=4)
    p.add_argument('--extra-instruction',default='')
    a=p.parse_args()
    if a.chunk_seconds<2 or a.chunk_seconds>60:p.error('Chunk duration must be 2–60 seconds')
    try:run(a)
    except (RuntimeError,ValueError,ImportError,torch.cuda.OutOfMemoryError) as exc:
        print('STREAMVLM INFERENCE ERROR',repr(exc),file=sys.stderr)
        if 'out of memory' in str(exc).lower() or 'cuda error' in str(exc).lower():
            sys.exit(42)
        if a.device=='hybrid':sys.exit(43)
        raise
