#!/usr/bin/env python3
"""Experimental specialist prediction; not wired to approved coaching output."""
import argparse,json
from formsense_ai.specialist import predict
p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('poses_jsonl');p.add_argument('--exercise',required=True)
a=p.parse_args();print(json.dumps(predict(a.checkpoint,a.poses_jsonl,a.exercise),indent=2))
