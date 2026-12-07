"""Command-line entrypoints."""
import argparse
import json
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(prog='formsense-ai')
    sub=parser.add_subparsers(dest='command',required=True)
    analyze=sub.add_parser('analyze-video',help='Analyze MP4 and export JSON and optional annotated video')
    analyze.add_argument('video')
    analyze.add_argument('--exercise',required=True,choices=['squat','bicep-curl','shoulder-raise'])
    analyze.add_argument('--out',default='output')
    analyze.add_argument('--fps',type=float,default=12)
    analyze.add_argument('--pose-model',default=None)
    analyze.add_argument('--rules',default=None)
    analyze.add_argument('--overlay',action='store_true')
    serve=sub.add_parser('serve',help='Run local backend-facing HTTP server')
    serve.add_argument('--host',default='127.0.0.1')
    serve.add_argument('--port',type=int,default=8008)
    args=parser.parse_args()
    if args.command=='serve':
        import uvicorn
        uvicorn.run('formsense_ai.api:app',host=args.host,port=args.port,workers=1)
    else:
        from .video import analyze_video
        result=analyze_video(args.video,args.exercise,args.out,pose_model=args.pose_model,
                            sample_fps=args.fps,write_overlay=args.overlay,rules_path=args.rules)
        print(json.dumps({k:result[k] for k in ('exercise','repCount','framesProcessed','usablePoseFraction','formScore')},indent=2))
        print('Output:',Path(args.out).resolve())

if __name__=='__main__': main()
