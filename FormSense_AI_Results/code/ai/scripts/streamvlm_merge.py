#!/usr/bin/env python3
"""Provide one backend-facing JSON file while keeping the pretrained coaching unverified."""
from pathlib import Path
import json,argparse

def merge(pose_path,stream_path,out):
    pose=json.loads(Path(pose_path).read_text())
    stream=json.loads(Path(stream_path).read_text())
    result={'schemaVersion':'1.1','exercise':pose['exercise'],
            'modelVersion':'MediaPipe Full + Qualcomm Stream-VLM (official weights)',
            'repCount':pose.get('repCount'),
            'repetitions':pose.get('repetitions',[]),
            'jointMeasurements':pose.get('lastResult',{}).get('angles2d',{}),
            'poseAnalysis':pose,
            'qualcomm':stream,
            'coachingSuggestions':stream.get('feedback',[]),
            'formScore':None,
            'verifiedFormMistakes':[],
            'goodOrBadVerified':False,
            'warnings':['Qualcomm feedback is a pretrained research-model proposal, NOT verified diagnosis.',
                        'Rep counting is experimental and MediaPipe 2D angles are viewpoint-dependent.',
                        'No automated score or validated form correctness labels are available.']}
    Path(out).write_text(json.dumps(result,indent=2))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('pose');p.add_argument('stream');p.add_argument('output');args=p.parse_args()
    print('Saved',args.output,'\nfeedback events:',len(merge(args.pose,args.stream,args.output)['coachingSuggestions']))
