#!/usr/bin/env python3
"""OPTIONAL: drafts a more natural rewording from already reviewer-approved coaching.

Not connected to production outputs. Human approval still required before sending draft.
"""
import argparse
import json
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    p.add_argument('analysis_json')
    p.add_argument('--model',default=str(Path(__file__).resolve().parents[1]/'models'/'qwen2.5-1.5b-instruct'))
    args=p.parse_args()
    info=json.loads(Path(args.analysis_json).read_text())
    approved=[f for rep in info.get('repetitions',[]) for f in rep.get('feedback',[]) if f.get('source')=='reviewed_rule']
    if not approved:
        raise SystemExit('No reviewed coaching rules found. Refusing to invent corrections.')
    from transformers import AutoTokenizer,AutoModelForCausalLM
    import torch
    tokenizer=AutoTokenizer.from_pretrained(args.model)
    model=AutoModelForCausalLM.from_pretrained(args.model,device_map='auto',torch_dtype='auto')
    messages=[{'role':'system','content':'Reword only the supplied approved feedback, without adding any new observations, diagnoses, measurements, or medical claims. Output a short draft.'},
              {'role':'user','content':json.dumps(approved[:6])}]
    inputs=tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors='pt').to(model.device)
    with torch.inference_mode(): tokens=model.generate(inputs,max_new_tokens=120,do_sample=False,pad_token_id=tokenizer.eos_token_id)
    print('DRAFT FOR HUMAN REVIEW (not transmitted to app):')
    print(tokenizer.decode(tokens[0][inputs.shape[-1]:],skip_special_tokens=True))
if __name__=='__main__': main()
