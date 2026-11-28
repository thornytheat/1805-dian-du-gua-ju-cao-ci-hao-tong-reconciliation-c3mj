from dataclasses import replace
import numpy as np
import pytest
from platecell.bath_backtest.service import plating_calibrate,plating_evaluate,plating_average_precision,plating_benchmark,plating_residual_radius
from platecell.bath_backtest.calibration import plating_stable_probability


def test_empty_calibration_signals_manual_review(session):
    plating_rule=plating_calibrate([],session.model.classification)
    assert plating_rule.status=='NO_LABELS' and plating_rule.count==0
    plating_result=plating_evaluate([],plating_rule,0.,session.model.classification)
    assert plating_result.model is None and plating_result.baseline is None and plating_result.count==0


def test_class_prior_never_explodes():
    # TRAP-43
    assert plating_average_precision([(.9,0),(.2,0)]) is None
    assert plating_average_precision([(.9,1),(.2,0)])==1.
    assert plating_average_precision([(.9,1),(.9,0)])==.5


def test_probability_extremes_against_reference():
    values=plating_stable_probability([-500.,0.,500.])
    assert np.isfinite(values).all()
    assert values[0]==pytest.approx(7.124576406741286e-218,rel=1e-12,abs=0.)
    assert values[1:].tolist()==[.5,1.]


def test_quantile_rank_preserves_ties():
    assert plating_residual_radius([3,1,7,2,2])==7.
    assert plating_residual_radius([.5])==.5
    assert plating_residual_radius([])==0.


def test_benchmark_uses_median_or_probability():
    assert plating_benchmark([1,1,100],False)==1
    assert plating_benchmark([0,1,1],True)==pytest.approx(2/3)
    with pytest.raises(ValueError,match='成熟'):
        plating_benchmark([],False)


def test_audit_compares_same_eligible_people(session):
    row=session.validation.public()
    assert row['count']>25
    assert row['model']>=0 and row['baseline']>0
    assert sum(plating_group['n'] for plating_group in row['strata'])==row['count']
    assert sum(plating_group['covered'] for plating_group in row['strata'])==row['covered']


def test_censoring_excludes_truth_from_audit(session):
    plating_anchor=next(iter(session.live_signals.values()))
    plating_pair=[(.9,replace(plating_anchor,target=1.,censored=True))]
    assert plating_evaluate(plating_pair,session.calibration,.5,session.model.classification).count==0


def test_residual_bias_respects_cutoff_and_censor(session):
    from platecell.bath_backtest.service import plating_audit_residuals
    plating_anchor=next(iter(session.live_signals.values()))
    plating_known=replace(plating_anchor,target=.8,censored=False)
    pairs=[(.5,plating_known),(.9,replace(plating_known,censored=True))]
    report=plating_audit_residuals(pairs,session.calibration)
    assert report['bias']==session.calibration.apply(.5)-.8
    assert report['bands'][0]['observed']==1
    assert report['coverage'] in (0.,1.)


def test_reliability_bins_preserve_octet_counts(session):
    from platecell.bath_backtest.service import plating_reliability_points
    plating_anchor=next(iter(session.live_signals.values()))
    plating_given=[(p,replace(plating_anchor,target=float(i%2))) for i,p in enumerate([0.,.08,.19,.2,.5,.73,.95,1.])]
    plating_output=plating_reliability_points(plating_given,session.calibration)
    if session.model.classification:
        assert sum(x['n'] for x in plating_output)==len(plating_given)
        assert plating_output[-1]['bounds']==[.8,1.]
        assert all(item['predicted'] is None for item in plating_output if item['n']==0)
    else:
        assert plating_output==[]


def test_threshold_grid_scores_instead_of_guessing(session):
    from platecell.bath_backtest.service import plating_choose_operating_threshold
    plating_anchor=next(iter(session.live_signals.values()))
    plating_measured=[(.1,replace(plating_anchor,target=0.)),(.7,replace(plating_anchor,target=1.))]
    with pytest.raises(ValueError,match='正'):
        plating_choose_operating_threshold(plating_measured,session.calibration,missed_cost=0)
    plating_result=plating_choose_operating_threshold(plating_measured,session.calibration)
    if session.model.classification:
        plating_best=plating_result['minimum']
        assert plating_best['dispatch_loss']==min(item['dispatch_loss'] for item in plating_result['grid'])
    else:
        assert plating_result is None
