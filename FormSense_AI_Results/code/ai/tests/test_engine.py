from formsense_ai.geometry import joint_angle, normalize_exercise
from formsense_ai.reps import RepCounter
from formsense_ai.engine import FormSenseEngine
from formsense_ai.coaching import feedback_for_rep, read_approved_rules
from dataclasses import dataclass
from pathlib import Path
import csv
import pytest

def test_exercise_route_names():
    assert normalize_exercise('squats') == 'squat'
    assert normalize_exercise('Bicep Curl') == 'bicep-curl'
    assert normalize_exercise('shoulder-raise') == 'shoulder-raise'
    with pytest.raises(ValueError):normalize_exercise('bench-press')

def test_normalized_2d_aspect_ratio_changes_projection():
    lm=[{'x':0.5,'y':0.5,'visibility':1.0} for _ in range(33)]
    lm[0]={'x':0.25,'y':0.25,'visibility':1.0}
    lm[1]={'x':0.5,'y':0.5,'visibility':1.0}
    lm[2]={'x':0.75,'y':0.25,'visibility':1.0}
    assert abs(joint_angle(lm,0,1,2,aspect_ratio=1)-90)<.01
    assert joint_angle(lm,0,1,2,aspect_ratio=2) > 90

def test_one_full_squat_rep_and_no_double_count():
    rc=RepCounter('squat')
    angles=[170]*3+[140,120]+[72]*3+[120,145]+[170]*4
    ev=[]
    for i,a in enumerate(angles):ev.append(rc.update(i*100,a))
    assert rc.count==1
    assert sum(int(x.completed) for x in ev)==1
    assert [x.duration_ms for x in ev if x.completed][0] > 0
    assert rc.update(len(angles)*100,None).count==1

def test_visibility_loss_cannot_finish_old_rep():
    rc=RepCounter('squat')
    for i,a in enumerate([170,170,70,70,70]):rc.update(i*100,a)
    rc.update(2000,None)
    for j,a in enumerate([170]*4):rc.update(2100+j*100,a)
    assert rc.count==0

def test_engine_never_invents_score_or_form_defect():
    engine=FormSenseEngine('squat')
    value=engine.analyze_landmarks(0,None,'no_person')
    assert value['formScore'] is None
    assert value['repCount']==0
    assert value['feedback'][0]['code']=='camera_visibility'
    assert engine.summary()['formEvaluationValidated'] is False

def test_no_coaching_without_explicit_review(tmp_path):
    path=tmp_path/'rules.csv'
    path.write_text('exercise,code,title,signal,threshold,message,approved,reviewer\nsquat,depth,Depth,min_motion_angle_gt,100,Work on depth,no,\n')
    rules=read_approved_rules(path)
    assert rules==[]
    @dataclass
    class E:
        completed:bool=True
        motion_min_angle:float=150
        motion_max_angle:float=170
        duration_ms:int=2000
    assert feedback_for_rep('squat',E(),rules)==[]
    path.write_text('exercise,code,title,signal,threshold,message,approved,reviewer\nsquat,depth,Depth,min_motion_angle_gt,100,Consider a consistent depth,yes,Coach\n')
    assert feedback_for_rep('squat',E(),read_approved_rules(path))[0]['code']=='depth'
