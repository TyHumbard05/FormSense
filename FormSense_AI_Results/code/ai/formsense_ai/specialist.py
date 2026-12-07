"""Optional, small supervised error-label classifier.

Not automatically deployed. Requires *reviewed* per-video labels with explicit 0/1
and independent participants for a leakage-resistant validation split. Outputs
candidate labels only; app-facing coaching requires separate approved rules.
"""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np

SEQUENCE_FRAMES = 48


def poses_to_features(pose_file: str | Path, n_frames: int=SEQUENCE_FRAMES) -> np.ndarray:
    """Read FormSense JSONL landmarks to float32 [T, 33*4].

    Coordinates are hip-centered and scaled by shoulder/hip separation; missing
    samples are zero vectors. This is NOT compatible with the Phase 3 TCN tensor
    format or checkpoint without a separate conversion / retraining step.
    """
    records = []
    with Path(pose_file).open(encoding='utf-8') as stream:
        for line in stream:
            record = json.loads(line)
            landmarks = record.get('landmarks')
            if not landmarks or len(landmarks) != 33:
                records.append(np.zeros((33,4), dtype=np.float32))
                continue
            ar = np.zeros((33,4), dtype=np.float32)
            for i,p in enumerate(landmarks):
                try:
                    ar[i] = [float(p['x']),float(p['y']),float(p.get('z',0)),float(p.get('visibility',0))]
                except (KeyError, ValueError, TypeError):
                    continue
            # Frame-specific scale suppresses differences in distance from camera.
            center = (ar[23,:3]+ar[24,:3])/2
            scale = max(0.08, float(np.linalg.norm(ar[11,:2]-ar[23,:2])))
            ar[:,:3] = np.clip((ar[:,:3]-center)/scale, -5,5)
            ar[:,3] = np.clip(ar[:,3],0,1)
            records.append(ar)
    if not records:
        raise ValueError(f'No samples found in {pose_file}')
    seq = np.stack(records)
    idx = np.linspace(0,len(seq)-1,n_frames).round().astype(int)
    return seq[idx].reshape(n_frames,132)


def _torch():
    import torch
    from torch import nn
    return torch, nn


def build_model(n_errors: int, width: int=128, n_exercises: int=3):
    """Construct a small temporal CNN; delay torch import until required."""
    torch,nn=_torch()

    class FormErrorNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.exercise_embedding=nn.Embedding(n_exercises,16)
            self.backbone=nn.Sequential(
                nn.Conv1d(132,width,5,padding=2),nn.ReLU(),
                nn.Conv1d(width,width,5,padding=2),nn.ReLU(),
                nn.Conv1d(width,width,3,padding=1),nn.ReLU(),
                nn.AdaptiveAvgPool1d(1))
            self.out=nn.Linear(width+16,n_errors)
        def forward(self,x,exercise):
            # x: batch, time, feature
            body=self.backbone(x.transpose(1,2)).squeeze(-1)
            return self.out(torch.cat([body,self.exercise_embedding(exercise)],dim=1))
    return FormErrorNet()


def make_dataset(manifest):
    """All manifest rows must have one of the three supported exercises and reviewed labels.

    Explicit 0 means an annotator checked the error and determined it absent.
    Omitted keys are unknown (masked), NEVER automatically negative.
    """
    from .geometry import normalize_exercise
    manifest=Path(manifest)
    rows=[json.loads(s) for s in manifest.read_text().splitlines() if s.strip()]
    if len(rows)<8: raise ValueError('Need at least 8 reviewed examples to train a specialist')
    exercises={'squat':0,'bicep-curl':1,'shoulder-raise':2}
    keys=sorted({k for row in rows for k in row.get('labels',{})})
    if not keys: raise ValueError('No reviewed error labels')
    X=[]; E=[]; Y=[]; M=[]; groups=[]
    for i,row in enumerate(rows):
        if not row.get('reviewed_by'):
            raise ValueError(f'Manifest row {i} has no reviewed_by field')
        if not row.get('subject_id'):
            raise ValueError(f'Manifest row {i} has no subject_id field; participant split required')
        ex=normalize_exercise(row['exercise'])
        source=Path(row['pose_file'])
        if not source.is_absolute(): source=manifest.parent/source
        X.append(poses_to_features(source))
        E.append(exercises[ex])
        Y.append([float(row.get('labels',{}).get(k,0)) for k in keys])
        M.append([float(k in row.get('labels',{})) for k in keys])
        if any(v not in (0,1) for v in row.get('labels',{}).values()):
            raise ValueError(f'Row {i}: labels must be integers 0 or 1')
        groups.append(row['subject_id'])
    Y=np.asarray(Y,dtype=np.float32)
    M=np.asarray(M,dtype=np.float32)
    for j,key in enumerate(keys):
        pos=int(np.sum(Y[:,j]*M[:,j])); neg=int(np.sum((1-Y[:,j])*M[:,j]))
        if pos<2 or neg<2:
            raise ValueError(f'Error {key!r} lacks >=2 explicit positive and >=2 explicit negative reviews (got {pos}/{neg})')
    return np.stack(X),np.asarray(E),Y,M,groups,keys


def train(manifest, out_dir, epochs=30, width=128, seed=42, lr=1e-3):
    """Best checkpoint selected only by participant-separated validation loss."""
    from sklearn.model_selection import GroupShuffleSplit
    torch,nn=_torch()
    np.random.seed(seed); torch.manual_seed(seed)
    X,E,Y,M,groups,keys=make_dataset(manifest)
    splitter=GroupShuffleSplit(n_splits=1,test_size=0.25,random_state=seed)
    train_i,val_i=next(splitter.split(X,Y,groups))
    if min(len(train_i),len(val_i))<2:
        raise ValueError('Split too small for training and validation')
    if not (M[train_i].sum(axis=0).min()>=2 and M[val_i].sum(axis=0).min()>=1):
        raise ValueError('Some classes have insufficient reviewed labels in a participant-separated split')
    device='cuda' if torch.cuda.is_available() else 'cpu'
    model=build_model(len(keys),width).to(device)
    opt=torch.optim.AdamW(model.parameters(),lr=lr,weight_decay=.01)
    features=torch.tensor(X,device=device,dtype=torch.float32)
    ex=torch.tensor(E,device=device,dtype=torch.long)
    labels=torch.tensor(Y,device=device,dtype=torch.float32)
    mask=torch.tensor(M,device=device,dtype=torch.float32)
    out=Path(out_dir);out.mkdir(parents=True,exist_ok=True)
    best=float('inf'); wait=0; history=[]
    for epoch in range(1,epochs+1):
        model.train(); perm=np.random.permutation(train_i)
        for start in range(0,len(perm),32):
            ix=perm[start:start+32]
            logits=model(features[ix],ex[ix]); errors=nn.functional.binary_cross_entropy_with_logits(logits,labels[ix],reduction='none')
            loss=(errors*mask[ix]).sum()/mask[ix].sum().clamp(min=1)
            if not torch.isfinite(loss):raise RuntimeError('Non-finite training loss')
            opt.zero_grad();loss.backward();opt.step()
        model.eval()
        with torch.inference_mode():
            logits=model(features[val_i],ex[val_i]); errors=nn.functional.binary_cross_entropy_with_logits(logits,labels[val_i],reduction='none')
            val=float((errors*mask[val_i]).sum()/mask[val_i].sum().clamp(min=1))
        history.append({'epoch':epoch,'validation_loss':val})
        print(f'epoch={epoch} validation_loss={val:.4f}',flush=True)
        if val<best-0.0005:
            best=val;wait=0
            torch.save({'state_dict':model.state_dict(),'labels':keys,'width':width,
                        'exercises':['squat','bicep-curl','shoulder-raise'],
                        'version':'formsense-specialist-v1','validated_coaching':False},out/'best.pt')
        else:
            wait+=1
        (out/'history.json').write_text(json.dumps(history,indent=2))
        if wait>=6:break
    result={'status':'experimental','validation_loss':best,'n_train':len(train_i),'n_validation':len(val_i),
            'classes':keys,'device':device,'approved_as_coaching':False}
    (out/'result.json').write_text(json.dumps(result,indent=2))
    return result


def predict(checkpoint,pose_file,exercise):
    torch,_=_torch()
    from .geometry import normalize_exercise
    # Only load checkpoints created locally/by your team. Never load untrusted .pt files.
    obj=torch.load(checkpoint,map_location='cpu',weights_only=True)
    keys=obj['labels']; exercises=obj['exercises']; width=int(obj['width'])
    model=build_model(len(keys),width,len(exercises))
    model.load_state_dict(obj['state_dict']);model.eval()
    ex=normalize_exercise(exercise)
    with torch.inference_mode():
        output=model(torch.from_numpy(poses_to_features(pose_file)).unsqueeze(0),
                     torch.tensor([exercises.index(ex)]))
        values=torch.sigmoid(output).numpy()[0]
    return {'model':obj['version'],'exercise':ex,'validationStatus':'experimental_not_form_verified',
            'errorCandidates':[{'code':key,'probability':round(float(value),4)} for key,value in zip(keys,values)],
            'warning':'These are candidate labels, not approved technique corrections.'}
