from dataclasses import replace
import numpy as np
import pytest
from millbearing.strip_features.service import rolling_signal_row,rolling_learn_geometry,rolling_as_matrix,rolling_support_check,rolling_feature_facts,rolling_FEATURE_NAMES,rolling_to_standard


def test_zero_spread_is_well_defined(session):
    # TRAP-32
    rolling_position=rolling_signal_row(session.replay.fit.booked[0])
    rolling_shape=rolling_learn_geometry([rolling_position]*15)
    assert tuple(rolling_shape.scales)==(1.,)*8
    assert set(rolling_shape.constant)==set(rolling_FEATURE_NAMES)
    assert np.array_equal(rolling_to_standard(rolling_position.number,rolling_shape), np.zeros(8))


def test_domain_signals_attach_numeric_evidence(session):
    ticket=session.replay.live[0]
    signal=rolling_signal_row(ticket)
    rolling_facts=rolling_feature_facts(ticket.readings)
    assert len(signal.number)==8 and len(rolling_facts)==4
    assert [rolling_fact['raw'] for rolling_fact in rolling_facts]==list(ticket.readings)
    assert rolling_facts[0]['derived']==round(signal.number[4],5)


def test_ood_can_veto_a_high_point_forecast(session):
    # TRAP-44
    signal=rolling_signal_row(replace(session.replay.live[0],readings=(1e3,)*4))
    report=rolling_support_check(signal,session.geometry,{signal.area})
    assert 'OUTSIDE_READING_ENVELOPE' in report.reasons
    assert report.novelty>4.2
    assert rolling_FEATURE_NAMES[0] in report.contributing


def test_no_training_peek_into_candidates(session):
    rolling_fit=[rolling_signal_row(row) for row in session.replay.fit.booked]
    assert rolling_learn_geometry(rolling_fit)==session.geometry
    rolling_extended=rolling_learn_geometry(rolling_fit+[replace(rolling_fit[0],number=(9000.,)*8)]*len(rolling_fit))
    assert rolling_extended.centers!=session.geometry.centers


def test_unknown_area_requires_review(session):
    row=rolling_signal_row(session.replay.live[0])
    rolling_result=rolling_support_check(row,session.geometry,set())
    assert not rolling_result.accepted and 'AREA_WITHOUT_HISTORY' in rolling_result.reasons


def test_empty_and_nonfinite_matrix_rejected(session):
    with pytest.raises(ValueError,match='非空'):
        rolling_as_matrix([])
    row=rolling_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='非有限'):
        rolling_as_matrix([replace(row,number=(float('nan'),)*8)])


def test_physical_probe_updates_dependent_features(session):
    from millbearing.strip_features.service import rolling_perturbation_paths
    ticket=session.replay.live[0]
    rolling_details=rolling_perturbation_paths(ticket,session.geometry)
    assert len(rolling_details)==4
    assert tuple(row['original'] for row in rolling_details)==ticket.readings
    for rolling_index,rolling_check in enumerate(rolling_details):
        assert rolling_check['upper_input'][rolling_index]>rolling_check['lower_input'][rolling_index]
        assert rolling_check['field'] in rolling_check['affected']
        assert rolling_check['span_movement']>0
    assert any(len(row['affected'])>1 for row in rolling_details)


def test_perturbation_reads_physical_lower_bound(session):
    from millbearing.strip_features.service import rolling_perturbation_paths
    rolling_original=session.replay.live[0]
    rolling_at_zero=replace(rolling_original,readings=(0.,*rolling_original.readings[1:]))
    rolling_first=rolling_perturbation_paths(rolling_at_zero,session.geometry)[0]
    assert rolling_first['low']==0.
    assert rolling_first['low']==rolling_first['original']<rolling_first['high']
    assert rolling_first['lower_input']==rolling_signal_row(rolling_at_zero).number


def test_quality_flags_shift_without_refitting(session):
    from millbearing.strip_features.service import rolling_feature_quality
    rolling_roster=list(session.training)
    rolling_standard=rolling_feature_quality(rolling_roster,session.geometry)
    rolling_addition=replace(rolling_roster[0],number=(1000.,)*8)
    rolling_modified=rolling_feature_quality(rolling_roster+[rolling_addition],session.geometry)
    assert all(rolling_new['max_robust_distance']>rolling_prior['max_robust_distance'] for rolling_new,rolling_prior in zip(rolling_modified,rolling_standard,strict=True))
    assert [row['feature'] for row in rolling_standard]==list(rolling_FEATURE_NAMES)
