"""Offline-only tests for MM-Fit parsing, label matching, and results serialization."""
from pathlib import Path
from zipfile import ZipFile
import tempfile
import json
import csv
from test_mmfit import (load_labels_from_zip, select_segment, CASES, write_summary, summary_case)

def main():
    with tempfile.TemporaryDirectory() as d:
        base=Path(d)
        zpath=base/'labels.zip'
        with ZipFile(zpath,'w') as z:
            for w in ('w19','w16','w17'):
                z.writestr(f'mm-fit/{w}/{w}_labels.csv',
                           '100,1000,12,squats\n2000,2800,8,bicep_curls\n3500,4350,10,lateral_shoulder_raises\n')
        with ZipFile(zpath) as z:
            for item in CASES:
                ls=load_labels_from_zip((z.namelist(),z.read),item['id'])
                r=select_segment(ls,item['activity'])
                assert r['gt_reps'] in (8,10,12)
                assert 8<=r['duration_seconds']<=90
                assert r['start_seconds']>=0
        rdir=base/'results';rdir.mkdir()
        (rdir/'report.json').write_text(json.dumps({'repCount':11,'coachingSuggestions':[{'text':'Example; not a model result.'}]}))
        row=summary_case(CASES[0],rdir,{'activity':'squats','gt_reps':12,'duration_seconds':30,'full_set_in_clip':True},'complete')
        assert row['predicted_reps']==11 and row['absolute_rep_error']==1
        assert row['qualcomm_feedback_count']==1
        write_summary(base/'summary.csv',[row])
        with (base/'summary.csv').open() as f:
            assert next(csv.DictReader(f))['video']=='w19'
    print('MMFIT STATIC/UNIT TESTS PASS')
if __name__=='__main__':main()
