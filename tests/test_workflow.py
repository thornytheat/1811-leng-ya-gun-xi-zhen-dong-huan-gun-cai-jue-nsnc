import csv
from io import StringIO
from fastapi.testclient import TestClient
from millbearing.api import app
from millbearing.profile import rolling_BASE_CAPACITY


def test_api_runs_full_business_document(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    rolling_client=TestClient(app)
    assert rolling_client.get('/health').json()['status']=='ok'
    before=rolling_client.get('/api/plan').json()['report']
    assert before['summary']['used']>0
    assert before['evidence']['validation']['count']>25
    rolling_response=rolling_client.post('/api/preview',json={'capacity':0})
    assert rolling_response.status_code==200
    after=rolling_response.json()['report']
    assert after['summary']['used']==0
    assert rolling_response.json()['comparison']['changed']
    rolling_first=before['queue'][0]['reference']
    assert rolling_client.get('/api/records/'+rolling_first).json()['reference']==rolling_first
    assert rolling_client.get('/api/records/not-found').status_code==404
    rolling_rejected=rolling_client.get('/api/rejections').json()['rows']
    assert len(rolling_rejected)==before['evidence']['source']['rejected']
    rolling_csv_result=rolling_client.get('/api/export?capacity=0')
    rows=list(csv.DictReader(StringIO(rolling_csv_result.content.decode('utf-8-sig'))))
    assert len(rows)==after['summary']['total'] and sum(int(row['units']) for row in rows)==0
    payload={'capacity':0,'unavailable':[],'fingerprint':after['fingerprint'],'operator':'验收复核员',
             'key':'check-end-to-end','expected_revision':0}
    rolling_issue=rolling_client.post('/api/issue',json=payload)
    assert rolling_issue.status_code==201 and rolling_issue.json()['revision']==1
    assert rolling_client.post('/api/issue',json=payload).status_code==200
    assert rolling_client.post('/api/issue',json={**payload,'capacity':rolling_BASE_CAPACITY}).status_code==409
    assert rolling_client.get('/api/issued/1').json()==rolling_issue.json()


def test_diagnostics_and_records_cite_same_training_window(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    rolling_client=TestClient(app)
    reference=rolling_client.get('/api/plan').json()['report']['queue'][0]['reference']
    rolling_detail=rolling_client.get('/api/records/'+reference).json()
    assert {row['field'] for row in rolling_detail['measurement_bounds']}=={row['field'] for row in rolling_detail['signals']}
    rolling_horizon=rolling_client.get('/api/diagnostics').json()
    assert sum(row['observed'] for row in rolling_horizon['residuals']['bands'])>25
    assert len(rolling_horizon['area_impact'])==3
    assert rolling_horizon['capacity_sensitivity'][0]['capacity']==0
    assert rolling_horizon['timeline']['queued']==rolling_horizon['outlier_reasons']['items']
