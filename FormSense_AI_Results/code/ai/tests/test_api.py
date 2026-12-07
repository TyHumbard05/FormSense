from fastapi.testclient import TestClient
from formsense_ai.api import app,SESSIONS

def test_session_contract():
    with TestClient(app) as client:
        r=client.post('/v1/sessions',json={'exercise':'shoulder-raise'})
        assert r.status_code==200
        sid=r.json()['sessionId']
        r=client.post(f'/v1/sessions/{sid}/landmarks',json={'timestampMillis':0,'landmarks':None,'detectionStatus':'no_person'})
        assert r.status_code==200
        assert r.json()['formScore'] is None
        assert r.json()['phase'] in ['Ready','Descending','Bottom','Ascending','Complete']
        assert client.get(f'/v1/sessions/{sid}').json()['repCount']==0
        assert client.delete(f'/v1/sessions/{sid}').status_code==200

def test_invalid_exercise_and_landmarks():
    with TestClient(app) as client:
        assert client.post('/v1/sessions',json={'exercise':'deadlift'}).status_code==422
        sid=client.post('/v1/sessions',json={'exercise':'squat'}).json()['sessionId']
        assert client.post(f'/v1/sessions/{sid}/landmarks',json={'timestampMillis':10,'landmarks':[{}]}).status_code==422
        client.delete(f'/v1/sessions/{sid}')
