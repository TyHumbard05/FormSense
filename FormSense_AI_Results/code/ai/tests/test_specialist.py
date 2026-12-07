import json
import pytest
torch=pytest.importorskip('torch')
from formsense_ai.specialist import poses_to_features, build_model

def test_specialist_feature_shape(tmp_path):
    file=tmp_path/'poses.jsonl'
    one={'timestampMillis':0,'landmarks':[{'x':.5,'y':.5,'z':0,'visibility':1}]*33}
    file.write_text(json.dumps(one)+'\n'+json.dumps({'timestampMillis':1,'landmarks':None}))
    features=poses_to_features(file)
    assert features.shape==(48,132)
    assert torch.isfinite(torch.tensor(features)).all()

def test_specialist_forward_backward():
    net=build_model(4,width=32)
    x=torch.randn(2,48,132)
    y=net(x,torch.tensor([0,2]))
    assert y.shape==(2,4)
    y.square().mean().backward()
