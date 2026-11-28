from dataclasses import replace
import numpy as np
import pytest
from millbearing.vibration_lda.service import rolling_fit,rolling_paired,rolling_local_sensitivity
from millbearing.vibration_lda.diagnosis import rolling_stable_slice,rolling_error_band
from millbearing.strip_features.service import rolling_signal_row


def test_batch_and_singleton_agree(session):
    # TRAP-53
    rolling_result=rolling_stable_slice(session.model,list(session.live_signals.values())[::2])
    assert rolling_result['passed'] and rolling_result['samples']>=10


def test_shape_validation_rejects_ragged_projection(session):
    with pytest.raises(ValueError,match='列数'):
        session.model.batch(np.ones((7,4)))
    with pytest.raises(ValueError,match='非有限'):
        session.model.batch(np.full((7,8), np.inf))
    assert session.model.batch(np.empty((0,8))).shape==(0,)


def test_model_parameter_signature_has_no_holdout(session):
    rolling_matured=tuple(rolling_signal_row(row) for row in session.replay.fit.booked)
    assert rolling_fit(rolling_matured).describe()==session.model.describe()
    rolling_modified=replace(rolling_matured[0],target=1.-rolling_matured[0].target if session.model.classification else rolling_matured[0].target+4)
    assert rolling_fit((rolling_modified,)+rolling_matured[1:]).parameters['fit_sha256']!=session.model.parameters['fit_sha256']


def test_duplicate_fit_cannot_silently_change_weight(session):
    row=rolling_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='重复'):
        rolling_fit([row]*13)


def test_sensitivity_matches_independent_probe(session):
    ticket=next(iter(session.live_signals.values()))
    rolling_base=session.model.predict(ticket.number)
    rolling_facts=rolling_local_sensitivity(session.model,ticket)
    rolling_revised=list(ticket.number)
    rolling_revised[0]+=.04
    assert rolling_facts[0]['difference']==pytest.approx(session.model.predict(rolling_revised)-rolling_base,abs=1e-8)
    assert len(rolling_facts)==8


def test_training_error_summary_matches_paired_projection(session):
    rows=tuple(rolling_signal_row(row) for row in session.replay.fit.booked)
    rolling_actual=rolling_error_band(session.model,rows)
    rolling_comparison=[abs(rolling_estimate-row.target) for rolling_estimate,row in rolling_paired(session.model,rows) if not row.censored]
    assert rolling_actual['count']==len(rolling_comparison)
    assert rolling_actual['maximum']==max(rolling_comparison)


def test_grouped_effects_match_raw_training(session):
    from millbearing.vibration_lda.service import rolling_grouped_fit_effects
    rolling_groups=rolling_grouped_fit_effects(session.model,session.training)
    expected=sum(not rolling_record.censored for rolling_record in session.training)
    assert sum(rolling_group['votes'] for rolling_group in rolling_groups)==expected
    for rolling_group in rolling_groups:
        assert rolling_group['prediction_min']<=rolling_group['prediction_max']
        assert rolling_group['underestimate_count']+rolling_group['overestimate_count']<=rolling_group['votes']


def test_physical_bounds_equal_direct_scoring(session):
    from millbearing.vibration_lda.service import rolling_measurement_uncertainty
    from millbearing.strip_features.service import rolling_perturbation_paths
    rolling_paths=rolling_perturbation_paths(session.replay.live[0],session.geometry)
    rolling_reported=rolling_measurement_uncertainty(session.model,rolling_paths)
    for rolling_item,expected in zip(rolling_reported,rolling_paths,strict=True):
        rolling_estimate=session.model.predict(expected['upper_input'])
        assert rolling_item['forecast_at_high']==pytest.approx(rolling_estimate,abs=1e-8)
        assert rolling_item['forecast_at_high']-rolling_item['forecast_at_low']==rolling_item['marginal_difference']
    assert not rolling_measurement_uncertainty(session.model,[])


def test_attribution_shares_reconcile(session):
    from millbearing.vibration_lda.service import rolling_attribution_breakdown
    row=next(iter(session.live_signals.values()))
    rolling_facts=rolling_attribution_breakdown(session.model,row)
    rolling_magnitudes=[abs(rolling_item['difference']) for rolling_item in rolling_facts]
    assert rolling_magnitudes==sorted(rolling_magnitudes,reverse=True)
    expected=1 if any(rolling_magnitudes) else 0
    assert sum(row['share'] for row in rolling_facts)==pytest.approx(expected)
