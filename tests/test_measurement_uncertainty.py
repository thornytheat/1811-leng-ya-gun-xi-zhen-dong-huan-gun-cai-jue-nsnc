from dataclasses import replace
from itertools import combinations

import pytest

from millbearing.measurement_uncertainty.contracts import (
    rolling_UncertaintyProfile,
    rolling_ZERO_UNCERTAINTY,
    rolling_FIELD_KEYS,
)
from millbearing.measurement_uncertainty.service import (
    rolling_audit_ticket,
    rolling_audit_batch,
    rolling_coerce_profile,
    rolling_corner_readings,
    rolling_ALL_CORNERS_OUT_OF_SCOPE,
)
from millbearing.roll_crew.solver import rolling_choose_schedule, rolling_edd_feasible


def test_profile_rejects_bad_margins():
    rolling_UncertaintyProfile((0.0, 0.0, 0.0, 0.0))
    for bad in ((-1.0, 0, 0, 0), (0, 0, 0, 401.0), (1, 2, 3)):
        with pytest.raises(ValueError):
            rolling_UncertaintyProfile(bad)
    with pytest.raises(ValueError):
        rolling_UncertaintyProfile((True, 0, 0, 0))
    assert rolling_ZERO_UNCERTAINTY.active is False
    assert rolling_UncertaintyProfile((1.0, 0, 0, 0)).active is True


def test_coerce_accepts_partial_dict_and_rejects_unknown():
    profile = rolling_coerce_profile({'rms_band': 2.0})
    assert profile.margins == (2.0, 0.0, 0.0, 0.0)
    assert rolling_coerce_profile(None) == rolling_ZERO_UNCERTAINTY
    with pytest.raises(ValueError, match='未知'):
        rolling_coerce_profile({'nope': 1.0})


def test_corner_readings_cover_sixteen_joint_shifts_and_never_go_negative(session):
    ticket = session.replay.live[0]
    profile = rolling_coerce_profile({'rms_band': 1.0, 'oil_heat': 2.0,
                                      'strip_speed': 0.5, 'run_hours': 4.0})
    audits = rolling_audit_batch(session.replay.live, session.model, session.calibration,
                                 session.geometry, {row.area for row in session.training}, profile)
    audit = next(item for item in audits if item.reference == ticket.reference)
    assert audit.corner_count == 16
    directions = {corner['directions'] for corner in audit.corners}
    assert len(directions) == 16
    assert all(value >= 0.0 for corner in audit.corners for value in corner['readings'])


def test_clamped_corner_is_not_counted_as_support(session):
    ticket = replace(session.replay.live[0], readings=(0.5, 0.5, 3.2, 5.2))
    profile = rolling_UncertaintyProfile((4.0, 4.0, 4.0, 4.0))
    audit = rolling_audit_ticket(ticket, session.model, session.calibration,
                                 session.geometry, {row.area for row in session.training}, profile)
    negative_corner = next(corner for corner in audit.corners if corner['directions'] == (-1, -1, -1, -1))
    assert any(negative_corner['clamped'])
    assert negative_corner['in_support'] is False


def test_robust_risk_is_minimum_over_supported_corners(session):
    ticket = session.replay.live[0]
    profile = rolling_coerce_profile({'rms_band': 1.5, 'oil_heat': 1.0,
                                      'strip_speed': 2.0, 'run_hours': 3.0})
    audit = rolling_audit_ticket(ticket, session.model, session.calibration,
                                 session.geometry, {row.area for row in session.training}, profile)
    assert audit.supported_count >= 1
    expected = min(corner['probability'] for corner in audit.corners if corner['in_support'])
    assert audit.robust_risk == pytest.approx(expected)
    assert not audit.reasons


def test_all_corners_out_of_scope_routes_to_manual_review(session):
    ticket = session.replay.live[0]
    profile = rolling_UncertaintyProfile((200.0, 160.0, 350.0, 380.0))
    audit = rolling_audit_ticket(ticket, session.model, session.calibration,
                                 session.geometry, {row.area for row in session.training}, profile)
    assert audit.supported_count == 0
    assert audit.reasons == (rolling_ALL_CORNERS_OUT_OF_SCOPE,)
    assert audit.robust_risk == 0.0


def test_zero_margin_keeps_point_estimate_consistent(session):
    ticket = next(row for row in session.replay.live)
    audit = rolling_audit_ticket(ticket, session.model, session.calibration,
                                 session.geometry, {row.area for row in session.training},
                                 rolling_ZERO_UNCERTAINTY)
    candidate = next(item for item in session.candidates if item.reference == ticket.reference)
    center = next(corner for corner in audit.corners if corner['directions'] == (1, 1, 1, 1))
    assert center['probability'] == pytest.approx(candidate.prediction, abs=1e-6)
    assert all(not any(corner['clamped']) for corner in audit.corners)


def test_solver_matches_bruteforce_under_capacity_and_deadlines(session):
    actionable = [item for item in session.candidates
                  if not item.reasons and item.prediction >= item.cutoff]
    for budget in (0, 30, 60, 120, 220):
        selected, objective = rolling_choose_schedule(actionable, budget)
        chosen = [item for item in actionable if item.reference in selected]
        assert sum(item.request for item in chosen) <= budget
        assert rolling_edd_feasible(chosen)
        best = 0.0
        for size in range(len(actionable) + 1):
            for combo in combinations(actionable, size):
                if sum(item.request for item in combo) > budget:
                    continue
                if not rolling_edd_feasible(combo):
                    continue
                best = max(best, sum(item.robust_risk for item in combo))
        assert objective == pytest.approx(best, abs=1e-9)


def test_solver_is_deterministic_and_order_independent(session):
    actionable = [item for item in session.candidates
                  if not item.reasons and item.prediction >= item.cutoff]
    first, value_first = rolling_choose_schedule(actionable, 220)
    second, value_second = rolling_choose_schedule(tuple(reversed(actionable)), 220)
    assert first == second and value_first == value_second


def test_solver_never_misses_a_single_fit_ticket():
    from millbearing.roll_crew.contracts import rolling_Candidate
    base = dict(area='单机架', prediction=0.8, band=(0.5, 0.9), priority=1.0,
                reasons=(), cutoff=0.3, signals=(), source_revision=1,
                risk_value=None, uncertainty=None)
    ticket = rolling_Candidate(reference='MIL-X', request=10, deadline=10, **base)
    selected, objective = rolling_choose_schedule([ticket], 10)
    assert selected == {'MIL-X'} and objective == pytest.approx(0.5)
    # 窗口只有 9 分钟，10 分钟的单据无论容量多大都不能按期完工。
    late = rolling_Candidate(reference='MIL-X', request=10, deadline=9, **base)
    selected, objective = rolling_choose_schedule([late], 5000)
    assert selected == set() and objective == 0.0


def test_build_plan_marks_window_block_separately_from_capacity():
    from millbearing.roll_crew.contracts import rolling_Candidate
    from millbearing.roll_crew.service import rolling_build_plan
    base = dict(area='单机架', prediction=0.8, band=(0.5, 0.9), priority=1.0,
                reasons=(), cutoff=0.3, signals=(), source_revision=1,
                risk_value=None, uncertainty=None)
    # 两张窗口 10 分钟的单各要 8 分钟：容量够一张，两张无法在同一窗口内一起完工。
    first = rolling_Candidate(reference='MIL-A', request=8, deadline=10, **base)
    second = rolling_Candidate(reference='MIL-B', request=8, deadline=10,
                               **{**base, 'band': (0.4, 0.9)})
    plan = rolling_build_plan([first, second], 100)
    states = {item.candidate.reference: item for item in plan.queue}
    assert states['MIL-A'].state == 'scheduled'
    assert states['MIL-B'].state == 'waiting'
    assert states['MIL-B'].resolution == ('DEADLINE_INFEASIBLE',)
    # 把窗口放宽到 16 分钟后，两张单都能按期完工且容量充足。
    relaxed = replace(second, deadline=16)
    relaxed_plan = rolling_build_plan([first, relaxed], 100)
    assert all(item.state == 'scheduled' for item in relaxed_plan.queue)
