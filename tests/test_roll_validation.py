from dataclasses import replace
import numpy as np
import pytest
from millbearing.roll_validation.service import rolling_calibrate,rolling_evaluate,rolling_average_precision,rolling_benchmark,rolling_residual_radius
from millbearing.roll_validation.calibration import rolling_stable_probability


def test_empty_calibration_signals_manual_review(session):
    rolling_rule=rolling_calibrate([],session.model.classification)
    assert rolling_rule.status=='NO_LABELS' and rolling_rule.count==0
    rolling_result=rolling_evaluate([],rolling_rule,0.,session.model.classification)
    assert rolling_result.model is None and rolling_result.baseline is None and rolling_result.count==0


def test_class_prior_never_explodes():
    # TRAP-43
    assert rolling_average_precision([(.9,0),(.2,0)]) is None
    assert rolling_average_precision([(.9,1),(.2,0)])==1.
    assert rolling_average_precision([(.9,1),(.9,0)])==.5


def test_probability_extremes_against_reference():
    values=rolling_stable_probability([-500.,0.,500.])
    assert np.isfinite(values).all()
    assert values[0]==pytest.approx(7.124576406741286e-218,rel=1e-12,abs=0.)
    assert values[1:].tolist()==[.5,1.]


def test_quantile_rank_preserves_ties():
    assert rolling_residual_radius([3,1,7,2,2])==7.
    assert rolling_residual_radius([.5])==.5
    assert rolling_residual_radius([])==0.


def test_benchmark_uses_median_or_probability():
    assert rolling_benchmark([1,1,100],False)==1
    assert rolling_benchmark([0,1,1],True)==pytest.approx(2/3)
    with pytest.raises(ValueError,match='成熟'):
        rolling_benchmark([],False)


def test_audit_compares_same_eligible_people(session):
    row=session.validation.public()
    assert row['count']>25
    assert row['model']>=0 and row['baseline']>0
    assert sum(rolling_group['n'] for rolling_group in row['strata'])==row['count']
    assert sum(rolling_group['covered'] for rolling_group in row['strata'])==row['covered']


def test_censoring_excludes_truth_from_audit(session):
    rolling_anchor=next(iter(session.live_signals.values()))
    rolling_pair=[(.9,replace(rolling_anchor,target=1.,censored=True))]
    assert rolling_evaluate(rolling_pair,session.calibration,.5,session.model.classification).count==0


def test_residual_bias_respects_cutoff_and_censor(session):
    from millbearing.roll_validation.service import rolling_audit_residuals
    rolling_anchor=next(iter(session.live_signals.values()))
    rolling_known=replace(rolling_anchor,target=.8,censored=False)
    pairs=[(.5,rolling_known),(.9,replace(rolling_known,censored=True))]
    report=rolling_audit_residuals(pairs,session.calibration)
    assert report['bias']==session.calibration.apply(.5)-.8
    assert report['bands'][0]['observed']==1
    assert report['coverage'] in (0.,1.)


def test_reliability_bins_preserve_octet_counts(session):
    from millbearing.roll_validation.service import rolling_reliability_points
    rolling_anchor=next(iter(session.live_signals.values()))
    rolling_given=[(p,replace(rolling_anchor,target=float(i%2))) for i,p in enumerate([0.,.08,.19,.2,.5,.73,.95,1.])]
    rolling_output=rolling_reliability_points(rolling_given,session.calibration)
    if session.model.classification:
        assert sum(x['n'] for x in rolling_output)==len(rolling_given)
        assert rolling_output[-1]['bounds']==[.8,1.]
        assert all(rolling_item['predicted'] is None for rolling_item in rolling_output if rolling_item['n']==0)
    else:
        assert rolling_output==[]


def test_threshold_grid_scores_instead_of_guessing(session):
    from millbearing.roll_validation.service import rolling_choose_operating_threshold
    rolling_anchor=next(iter(session.live_signals.values()))
    rolling_measured=[(.1,replace(rolling_anchor,target=0.)),(.7,replace(rolling_anchor,target=1.))]
    with pytest.raises(ValueError,match='正'):
        rolling_choose_operating_threshold(rolling_measured,session.calibration,missed_cost=0)
    rolling_result=rolling_choose_operating_threshold(rolling_measured,session.calibration)
    if session.model.classification:
        rolling_best=rolling_result['minimum']
        assert rolling_best['dispatch_loss']==min(rolling_item['dispatch_loss'] for rolling_item in rolling_result['grid'])
    else:
        assert rolling_result is None
