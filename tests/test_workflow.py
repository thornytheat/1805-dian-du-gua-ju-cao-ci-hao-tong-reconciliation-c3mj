import csv
from io import StringIO
from fastapi.testclient import TestClient
from platecell.api import app
from platecell.profile import plating_BASE_CAPACITY


def test_api_runs_full_business_document(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    plating_client=TestClient(app)
    assert plating_client.get('/health').json()['status']=='ok'
    before=plating_client.get('/api/plan').json()['report']
    assert before['summary']['used']>0
    assert before['evidence']['validation']['count']>25
    plating_response=plating_client.post('/api/preview',json={'capacity':0})
    assert plating_response.status_code==200
    after=plating_response.json()['report']
    assert after['summary']['used']==0
    assert plating_response.json()['comparison']['changed']
    plating_first=before['queue'][0]['reference']
    assert plating_client.get('/api/records/'+plating_first).json()['reference']==plating_first
    assert plating_client.get('/api/records/not-found').status_code==404
    plating_rejected=plating_client.get('/api/rejections').json()['rows']
    assert len(plating_rejected)==before['evidence']['source']['rejected']
    plating_csv_result=plating_client.get('/api/export?capacity=0')
    rows=list(csv.DictReader(StringIO(plating_csv_result.content.decode('utf-8-sig'))))
    assert len(rows)==after['summary']['total'] and sum(int(row['units']) for row in rows)==0
    payload={'capacity':0,'unavailable':[],'fingerprint':after['fingerprint'],'operator':'验收复核员',
             'key':'check-end-to-end','expected_revision':0}
    plating_issue=plating_client.post('/api/issue',json=payload)
    assert plating_issue.status_code==201 and plating_issue.json()['revision']==1
    assert plating_client.post('/api/issue',json=payload).status_code==200
    assert plating_client.post('/api/issue',json={**payload,'capacity':plating_BASE_CAPACITY}).status_code==409
    assert plating_client.get('/api/issued/1').json()==plating_issue.json()


def test_zone_gates_govern_automatic_trial_eligibility(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    plating_client=TestClient(app)
    report=plating_client.get('/api/plan').json()['report']
    gates={row['area']:row for row in report['evidence']['zone_gates']}
    assert len(gates)==3
    blocked={area for area,gate in gates.items() if not gate['eligible']}
    for item in report['queue']:
        if item['area'] in blocked:
            assert item['state']=='manual' and item['units']==0
            assert any(code in ('COVERAGE_BELOW_TARGET','INSUFFICIENT_BACKTEST') for code in item['resolution'])
    for gate in gates.values():
        if gate['eligible']:
            assert gate['coverage'] is not None and gate['coverage']>=gate['coverage_target']
        else:
            assert gate['reason'] in ('COVERAGE_BELOW_TARGET','INSUFFICIENT_BACKTEST')


def test_diagnostics_and_records_cite_same_training_window(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    plating_client=TestClient(app)
    reference=plating_client.get('/api/plan').json()['report']['queue'][0]['reference']
    plating_detail=plating_client.get('/api/records/'+reference).json()
    assert {row['field'] for row in plating_detail['measurement_bounds']}=={row['field'] for row in plating_detail['signals']}
    plating_horizon=plating_client.get('/api/diagnostics').json()
    assert sum(row['observed'] for row in plating_horizon['residuals']['bands'])>25
    assert len(plating_horizon['area_impact'])==3
    assert plating_horizon['capacity_sensitivity'][0]['capacity']==0
    assert plating_horizon['timeline']['queued']==plating_horizon['outlier_reasons']['items']
