#!/usr/bin/env python3
"""Optional training on team-reviewed, participant-grouped form labels."""
import argparse
import json
from formsense_ai.specialist import train

p=argparse.ArgumentParser()
p.add_argument('manifest',help='reviewed_labels.jsonl')
p.add_argument('--out',default='specialist_runs')
p.add_argument('--epochs',type=int,default=30)
p.add_argument('--width',type=int,default=128)
a=p.parse_args()
print(json.dumps(train(a.manifest,a.out,epochs=a.epochs,width=a.width),indent=2))
