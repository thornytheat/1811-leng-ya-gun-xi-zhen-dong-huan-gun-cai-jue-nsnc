import os
import tempfile

import pytest
from fastapi.testclient import TestClient

from millbearing.api import app
from millbearing.measurement_uncertainty.service import rolling_coerce_profile
from millbearing.roll_crew.service import rolling_build_plan
from millbearing.profile import rolling_BASE_CAPACITY


def test_every_scheduled_ticket_meets_its_deadline(session):
    plan = rolling_build_plan(session.candidates, rolling_BASE_CAPACITY)
    cumulative = 0
    for placement in sorted((item for item in plan.queue if item.state == 'scheduled'),
                            key=lambda item: (item.candidate.deadline, item.candidate.reference)):
        cumulative += placement.units
        assert cumulative <= placement.candidate.deadline
    assert plan.summary()['objective'] == pytest.approx(
        sum(item.candidate.robust_risk for item in plan.queue if item.state == 'scheduled'))


def test_waiting_reasons_distinguish_capacity_and_window(session):
    plan = rolling_build_plan(session.candidates, rolling_BASE_CAPACITY)
    for placement in plan.queue:
        if placement.state != 'waiting':
            continue
        assert placement.resolution in (('CAPACITY_SHORTFALL',), ('DEADLINE_INFEASIBLE',))
        # 容量不足类：单据本身在当前容量与窗口内可单独完工。
        if placement.resolution == ('CAPACITY_SHORTFALL',):
            assert placement.candidate.request <= rolling_BASE_CAPACITY
            assert placement.candidate.request <= placement.candidate.deadline
    # 零容量时所有可处置单都无法完工，统一落入窗口不可行留痕。
    empty = rolling_build_plan(session.candidates, 0)
    assert all(item.resolution == ('DEADLINE_INFEASIBLE',)
               for item in empty.queue if item.state == 'waiting')


def test_margin_update_changes_fingerprint_even_when_plan_unchanged(session):
    base_key, base_plan, _ = session.preview()
    profile = rolling_coerce_profile({'rms_band': 0.2})
    new_key, new_plan, scenario = session.preview(uncertainty=profile)
    assert new_key != base_key
    assert scenario['uncertainty']['rms_band'] == 0.2
    before = [(item.state, item.candidate.reference) for item in base_plan.queue]
    after = [(item.state, item.candidate.reference) for item in new_plan.queue]
    assert before == after  # 安排没变，指纹也必须变 → 旧试算自动失效
    # 重算结果稳定可回放
    again_key, again_plan, _ = session.preview(uncertainty=profile)
    assert again_key == new_key and again_plan == new_plan


def test_large_margins_push_entire_batch_to_manual(session):
    profile = rolling_coerce_profile({'rms_band': 200.0, 'oil_heat': 160.0,
                                      'strip_speed': 350.0, 'run_hours': 380.0})
    _, plan, _ = session.preview(uncertainty=profile)
    states = plan.summary()['states']
    assert states.get('scheduled', 0) == 0
    assert states['manual'] == plan.summary()['total']
    assert all('UNCERTAINTY_OUT_OF_SCOPE' in item.resolution for item in plan.queue)


def test_robust_risk_never_exceeds_point_prediction_uncertainty_chain(session):
    profile = rolling_coerce_profile({'rms_band': 1.5, 'oil_heat': 1.0,
                                      'strip_speed': 2.0, 'run_hours': 3.0})
    _, candidates, _ = session.uncertainty_view(profile.key())
    for candidate in candidates:
        if 'UNCERTAINTY_OUT_OF_SCOPE' not in candidate.reasons:
            assert candidate.robust_risk <= candidate.prediction + 1e-9


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv('DECISION_LOG', os.path.join(tempfile.mkdtemp(), 'decisions.db'))
    return TestClient(app)


def test_api_issue_rejects_stale_preview_after_margin_change(client):
    baseline = client.get('/api/plan').json()['report']
    margins = {'rms_band': 1.5, 'oil_heat': 1.0, 'strip_speed': 2.0, 'run_hours': 3.0}
    refreshed = client.post('/api/preview',
                            json={'capacity': rolling_BASE_CAPACITY, 'uncertainty': margins}).json()['report']
    assert refreshed['fingerprint'] != baseline['fingerprint']
    stale_payload = {'capacity': rolling_BASE_CAPACITY, 'uncertainty': margins,
                     'fingerprint': baseline['fingerprint'], 'operator': '验收复核员',
                     'key': 'stale-margin', 'expected_revision': 0}
    assert client.post('/api/issue', json=stale_payload).status_code == 409
    fresh_payload = {**stale_payload, 'fingerprint': refreshed['fingerprint']}
    issued = client.post('/api/issue', json=fresh_payload)
    assert issued.status_code == 201 and issued.json()['revision'] == 1
    # 同内容重放是幂等的，不产生新版本。
    assert client.post('/api/issue', json=fresh_payload).status_code == 200


def test_api_validates_margin_range_and_explains_corners(client):
    bad = client.post('/api/preview', json={'uncertainty': {'rms_band': -1}})
    assert bad.status_code == 422
    reference = client.get('/api/plan').json()['report']['queue'][0]['reference']
    detail = client.get(f'/api/records/{reference}',
                        params={'rms_band': 1.0, 'oil_heat': 1.0,
                                'strip_speed': 1.0, 'run_hours': 1.0}).json()
    audit = detail['uncertainty_audit']
    assert audit['corner_count'] == 16 and 0 <= audit['supported_count'] <= 16
    baseline = client.get(f'/api/records/{reference}').json()
    assert baseline['uncertainty_audit'] is None
