from dataclasses import replace
import pytest
from millbearing.roll_crew.service import rolling_build_plan,rolling_affected,rolling_demand_and_limits
from millbearing.profile import rolling_BASE_CAPACITY,rolling_AREA_NAMES


def test_default_reservation_reconciles(session):
    # TRAP-24
    plan=rolling_build_plan(session.candidates,rolling_BASE_CAPACITY)
    rolling_used=sum(rolling_entry.units for rolling_entry in plan.queue)
    assert rolling_used>0
    assert rolling_used+plan.remaining==rolling_BASE_CAPACITY
    assert rolling_used==sum(value for _,value in plan.area_usage)
    assert all(rolling_entry.units in (0,rolling_entry.candidate.request) for rolling_entry in plan.queue)


def test_zero_capacity_has_no_phantom_reservations(session):
    rolling_result=rolling_build_plan(session.candidates,0)
    assert rolling_result.remaining==0 and rolling_result.summary()['used']==0
    assert 'scheduled' not in rolling_result.summary()['states']
    assert rolling_result.summary()['total']==len(session.candidates)


def test_rule_order_is_explicit_when_failures_overlap(session):
    # TRAP-19
    rolling_force=replace(session.candidates[0],reasons=('HARD_REVIEW','SECOND_REASON'),prediction=0.)
    rolling_item=rolling_build_plan([rolling_force],0,[rolling_force.area]).queue[0]
    assert rolling_item.state=='manual'
    assert rolling_item.resolution==('HARD_REVIEW','SECOND_REASON')


def test_scope_changes_preserve_other_singletons(session):
    area=rolling_AREA_NAMES[0]
    rolling_narrow=rolling_build_plan(session.candidates,rolling_BASE_CAPACITY,[area])
    assert 'held' in rolling_narrow.summary()['states']
    assert all(rolling_entry.candidate.area!=area for rolling_entry in rolling_narrow.queue if rolling_entry.state=='scheduled')


def test_reordering_does_not_reassign_capacity(session):
    rolling_standard=rolling_build_plan(session.candidates,rolling_BASE_CAPACITY)
    rolling_reversed_result=rolling_build_plan(reversed(session.candidates),rolling_BASE_CAPACITY)
    assert rolling_standard==rolling_reversed_result
    assert rolling_affected(rolling_standard,rolling_reversed_result)==[]


def test_invalid_capacity_or_zone_fails_closed(session):
    for rolling_bad in (-1,True,5001,3.5):
        with pytest.raises(ValueError,match='容量'):
            rolling_build_plan(session.candidates,rolling_bad)
    with pytest.raises(ValueError,match='分区'):
        rolling_build_plan(session.candidates,0,['不存在'])


def test_domain_fixture_crosses_hold_rule(session):
    rolling_checked=[rolling_demand_and_limits(rolling_item.readings,10.,(3.,18.)) for rolling_item in session.replay.live]
    assert all(request>0 and rolling_deadline>0 for request,rolling_deadline,_,_,_ in rolling_checked)
    assert any(rolling_reasons for _,_,_,_,rolling_reasons in rolling_checked)


def test_capacity_sensitivity_matches_exact_counterfactual(session):
    from millbearing.roll_crew.service import rolling_reserve_sensitivity
    rolling_checkpoints=rolling_reserve_sensitivity(session.candidates,rolling_BASE_CAPACITY,())
    assert rolling_checkpoints[0]['capacity']==0 and rolling_checkpoints[0]['routed']==[]
    for before,after in zip(rolling_checkpoints,rolling_checkpoints[1:]):
        assert before['capacity']<after['capacity']
        assert after['used']+after['remaining']==after['capacity']
        assert len(set(after['routed']))==len(after['routed'])
        assert set(after['gained'])==set(after['routed'])-set(before['routed'])
        assert set(after['lost'])==set(before['routed'])-set(after['routed'])


def test_area_impact_accounts_for_reallocation(session):
    from millbearing.roll_crew.service import rolling_availability_impact
    rolling_default=rolling_build_plan(session.candidates,rolling_BASE_CAPACITY)
    for rolling_result in rolling_availability_impact(session.candidates,rolling_BASE_CAPACITY):
        assert rolling_result['released_from_area']==dict(rolling_default.area_usage)[rolling_result['area']]
        after=rolling_build_plan(session.candidates,rolling_BASE_CAPACITY,[rolling_result['area']])
        assert rolling_result['released']==rolling_default.remaining-after.remaining
        assert rolling_result['affected']==len(rolling_affected(rolling_default,after))
