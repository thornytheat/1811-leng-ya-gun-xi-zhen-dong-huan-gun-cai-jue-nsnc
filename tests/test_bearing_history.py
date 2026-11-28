from dataclasses import replace
from datetime import timedelta
from millbearing.bearing_history.service import rolling_for_decision, rolling_revision_chain,rolling_embargo_audit
from millbearing.bearing_history.timeline import rolling_visible_versions


def test_future_correction_cannot_reach_training(session):
    # TRAP-42
    rolling_original=session.replay.fit.booked[0]
    rolling_future=replace(rolling_original,revision=99,received=session.clock.scored+timedelta(days=1),outcome=999.)
    rolling_second=rolling_for_decision(session.source.rows+(rolling_future,),session.clock)
    assert rolling_second.fit.booked==session.replay.fit.booked
    assert rolling_second.calibration.booked==session.replay.calibration.booked
    assert rolling_second.audit.booked==session.replay.audit.booked


def test_windows_never_share_an_identity(session):
    rolling_groups=[session.replay.fit.row_keys(),session.replay.calibration.row_keys(),session.replay.audit.row_keys()]
    assert all(rolling_groups[i].isdisjoint(rolling_groups[j]) for i in range(len(rolling_groups)) for j in range(i+1,len(rolling_groups)))
    assert sum(map(len,rolling_groups))==rolling_embargo_audit(session.replay)['eligible']


def test_late_delivery_retained_in_report(session):
    rolling_delays=[rolling_reason for window in (session.replay.fit,session.replay.calibration,session.replay.audit) for _,rolling_reason in window.excluded]
    assert 'LATE_DELIVERY' in rolling_delays
    assert 'EMBARGO' in rolling_delays
    assert 'LABEL_NOT_MATURE' in rolling_delays


def test_revision_chain_marks_future_unavailable(session):
    rolling_original=next(row for row in session.replay.live if row.revision>1)
    rolling_history=rolling_revision_chain(session.source.rows,rolling_original.reference,session.clock.scored)
    assert [row['state'] for row in rolling_history]==['已替代','使用中','未到达']
    assert rolling_history[1]['revision']==rolling_original.revision


def test_order_of_delivery_does_not_change_replay(session):
    rolling_reversed_replay=rolling_for_decision(reversed(session.source.rows),session.clock)
    assert rolling_reversed_replay.fit.booked==session.replay.fit.booked
    assert rolling_reversed_replay.live==session.replay.live


def test_event_and_receipt_must_both_be_visible(session):
    # TRAP-23
    rolling_record=session.replay.live[0]
    rolling_later=replace(rolling_record,received=session.clock.scored+timedelta(minutes=1))
    assert not rolling_visible_versions([rolling_later],session.clock.scored)
    assert rolling_visible_versions([rolling_record],session.clock.scored)==(rolling_record,)


def test_clock_reconciles_every_stored_revision(session):
    from millbearing.bearing_history.service import rolling_clock_diagnostics
    rolling_total=rolling_clock_diagnostics(session.source.rows,session.replay,session.clock)
    assert rolling_total['total']==len(session.source.rows)
    assert rolling_total['by_status']['FUTURE']>=1
    assert rolling_total['by_status']['SUPERSEDED']>=1
    assert rolling_total['queued']==len(session.replay.live)
    assert rolling_total['changes'][0]['excluded_revision']==3


def test_comparison_replays_selected_document(session):
    from millbearing.bearing_history.service import rolling_cutoff_comparison
    ticket=next(rolling_item for rolling_item in session.replay.live if rolling_item.revision==2)
    rolling_result=rolling_cutoff_comparison(session.source.rows,ticket.reference,session.clock.fit_end,session.clock.scored)
    assert rolling_result['before'] is None
    assert rolling_result['after']['revision']==2
    assert rolling_result['changed']
    rolling_same=rolling_cutoff_comparison(session.source.rows,ticket.reference,session.clock.scored,session.clock.scored)
    assert rolling_same['before']==rolling_same['after']
    assert not rolling_same['changed']


def test_overlapping_identity_removed_even_when_event_is_revised(session):
    from millbearing.bearing_history.contracts import rolling_Window
    from millbearing.bearing_history.timeline import rolling_drop_overlaps
    rolling_record=session.replay.calibration.booked[0]
    window=rolling_Window('later',(session.clock.fit_end,session.clock.calibration_end),(rolling_record,),())
    after=rolling_drop_overlaps(window,{rolling_record.reference})
    assert after.count()==0
    assert after.excluded==((rolling_record.reference,'ALREADY_SEEN'),)
