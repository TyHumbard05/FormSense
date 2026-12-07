#!/usr/bin/env python3
"""Non-invasive readiness check. No downloads and no videos."""
import importlib
from pathlib import Path
import json
from formsense_ai.pose import DEFAULT_MODEL
from formsense_ai import __version__
print(json.dumps({'version':__version__,'pose_model_exists':DEFAULT_MODEL.exists(),
                  'pose_model_mb':round(DEFAULT_MODEL.stat().st_size/1e6,2) if DEFAULT_MODEL.exists() else None,
                  'python_components':{name:bool(importlib.util.find_spec(name)) for name in ('numpy','cv2','mediapipe','fastapi','torch','transformers')}},indent=2))
try:
    import torch
    print('PyTorch CUDA:',torch.cuda.is_available())
    if torch.cuda.is_available(): print('GPU:',torch.cuda.get_device_name(0))
except ImportError: pass
