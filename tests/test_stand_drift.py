import math
from millbearing.stand_drift.service import rolling_fit_breaks,rolling_hist_counts,rolling_psi,rolling_watch,rolling_largest_contributors
from millbearing.strip_features.service import rolling_signal_row


def test_constant_baseline_keeps_off_center_buckets():
    reference=[12.]*20
    cuts=rolling_fit_breaks(reference)
    assert len(cuts)==2
    assert rolling_hist_counts(reference,cuts).tolist()==[0,20,0]
    assert rolling_hist_counts([11.,12.,15.],cuts).tolist()==[1,1,1]


def test_psi_empty_live_is_defined():
    assert rolling_psi([0,15,5],[0,0,0])==0
    assert rolling_psi([0,15,5],[0,15,5])==0


def test_psi_compares_known_distribution():
    expected=(8.5/10-1.5/10)*math.log(8.5/1.5)+(1.5/10-8.5/10)*math.log(1.5/8.5)
    assert math.isclose(rolling_psi([1,8],[8,1]),expected)


def test_area_totals_are_reconciled(session):
    report=session.shift.public()
    assert sum(row['current'] for row in report['areas'])==report['live_count']
    assert sum(row['outside'] for row in report['areas'])==report['outside']
    assert all(sum(rolling_entry['current_buckets'])==report['live_count'] for rolling_entry in report['features'])


def test_missing_live_batch_does_not_raise_alarm(session):
    reference=[rolling_signal_row(row) for row in session.replay.fit.booked]
    rolling_empty=rolling_watch(reference,(),session.geometry)
    assert rolling_empty.level=='EMPTY' and rolling_empty.reviewed==0
    assert all(value.divergence==0 for value in rolling_empty.features)


def test_report_preserves_training_fences(session):
    reference=[rolling_signal_row(row) for row in session.replay.fit.booked]
    rolling_empty=rolling_watch(reference,(),session.geometry)
    rolling_full=rolling_largest_contributors(session.shift,take=8)
    rolling_limits={rolling_entry.column:rolling_entry.cuts for rolling_entry in rolling_empty.features}
    assert all(tuple(rolling_entry['cuts'])==rolling_limits[rolling_entry['feature']] for rolling_entry in rolling_full)


def test_area_drill_down_preserves_only_same_work_area(session):
    from millbearing.stand_drift.service import rolling_conditional_population
    reference=session.training
    live=tuple(session.live_signals.values())
    report=rolling_conditional_population(session.shift,reference,live)
    assert sum(row['source'] for row in report)==len(reference)
    assert sum(row['present'] for row in report)==len(live)
    for rolling_subset in report:
        assert len(rolling_subset['variables'])==8
        for rolling_variable in rolling_subset['variables']:
            assert rolling_variable['excess']==rolling_variable['conditional_psi']-rolling_variable['global_psi']


def test_composition_variation_has_exact_limit(session):
    from millbearing.stand_drift.service import rolling_isolate_mix
    rolling_full=session.training
    rolling_left=rolling_full[0].area
    rolling_first=[rolling_part for rolling_part in rolling_full if rolling_part.area==rolling_left]
    rolling_rest=[rolling_part for rolling_part in rolling_full if rolling_part.area!=rolling_left]
    assert rolling_isolate_mix(rolling_first,rolling_rest)['balance']>0.999
    assert rolling_isolate_mix(rolling_first,rolling_first)['balance']==0.
    assert rolling_isolate_mix(rolling_first,[])['focus'] is None


def test_reason_counters_match_ood_gate(session):
    from millbearing.stand_drift.service import rolling_paired_historical_reasons
    live=tuple(session.live_signals.values())
    values=rolling_paired_historical_reasons(live,session.geometry,session.training)
    expected=session.shift.abnormal
    assert values['items']==len(live) and values['review']==expected
    assert values['furthest']>1
    assert sum(values['reasons'].values())>=expected
