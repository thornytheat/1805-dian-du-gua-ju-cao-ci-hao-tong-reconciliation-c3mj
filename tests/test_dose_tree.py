from dataclasses import replace
import numpy as np
import pytest
from platecell.dose_tree.service import plating_fit,plating_paired,plating_local_sensitivity
from platecell.dose_tree.diagnosis import plating_stable_slice,plating_error_band
from platecell.copper_signals.service import plating_signal_row


def test_batch_and_singleton_agree(session):
    # TRAP-53
    plating_result=plating_stable_slice(session.model,list(session.live_signals.values())[::2])
    assert plating_result['passed'] and plating_result['samples']>=10


def test_shape_validation_rejects_ragged_projection(session):
    with pytest.raises(ValueError,match='列数'):
        session.model.batch(np.ones((7,4)))
    with pytest.raises(ValueError,match='非有限'):
        session.model.batch(np.full((7,8), np.inf))
    assert session.model.batch(np.empty((0,8))).shape==(0,)


def test_model_parameter_signature_has_no_holdout(session):
    plating_matured=tuple(plating_signal_row(row) for row in session.replay.fit.booked)
    assert plating_fit(plating_matured).describe()==session.model.describe()
    plating_modified=replace(plating_matured[0],target=1.-plating_matured[0].target if session.model.classification else plating_matured[0].target+4)
    assert plating_fit((plating_modified,)+plating_matured[1:]).parameters['fit_sha256']!=session.model.parameters['fit_sha256']


def test_duplicate_fit_cannot_silently_change_weight(session):
    row=plating_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='重复'):
        plating_fit([row]*13)


def test_sensitivity_matches_independent_probe(session):
    ticket=next(iter(session.live_signals.values()))
    plating_base=session.model.predict(ticket.number)
    plating_facts=plating_local_sensitivity(session.model,ticket)
    plating_revised=list(ticket.number)
    plating_revised[0]+=.04
    assert plating_facts[0]['difference']==pytest.approx(session.model.predict(plating_revised)-plating_base,abs=1e-8)
    assert len(plating_facts)==8


def test_training_error_summary_matches_paired_projection(session):
    rows=tuple(plating_signal_row(row) for row in session.replay.fit.booked)
    plating_actual=plating_error_band(session.model,rows)
    plating_comparison=[abs(plating_estimate-row.target) for plating_estimate,row in plating_paired(session.model,rows) if not row.censored]
    assert plating_actual['count']==len(plating_comparison)
    assert plating_actual['maximum']==max(plating_comparison)


def test_grouped_effects_match_raw_training(session):
    from platecell.dose_tree.service import plating_grouped_fit_effects
    plating_groups=plating_grouped_fit_effects(session.model,session.training)
    expected=sum(not plating_record.censored for plating_record in session.training)
    assert sum(plating_group['votes'] for plating_group in plating_groups)==expected
    for plating_group in plating_groups:
        assert plating_group['prediction_min']<=plating_group['prediction_max']
        assert plating_group['underestimate_count']+plating_group['overestimate_count']<=plating_group['votes']


def test_physical_bounds_equal_direct_scoring(session):
    from platecell.dose_tree.service import plating_measurement_uncertainty
    from platecell.copper_signals.service import plating_perturbation_paths
    plating_paths=plating_perturbation_paths(session.replay.live[0],session.geometry)
    plating_reported=plating_measurement_uncertainty(session.model,plating_paths)
    for item,expected in zip(plating_reported,plating_paths,strict=True):
        plating_estimate=session.model.predict(expected['upper_input'])
        assert item['forecast_at_high']==pytest.approx(plating_estimate,abs=1e-8)
        assert item['forecast_at_high']-item['forecast_at_low']==item['marginal_difference']
    assert not plating_measurement_uncertainty(session.model,[])


def test_attribution_shares_reconcile(session):
    from platecell.dose_tree.service import plating_attribution_breakdown
    row=next(iter(session.live_signals.values()))
    plating_facts=plating_attribution_breakdown(session.model,row)
    plating_magnitudes=[abs(item['difference']) for item in plating_facts]
    assert plating_magnitudes==sorted(plating_magnitudes,reverse=True)
    expected=1 if any(plating_magnitudes) else 0
    assert sum(row['share'] for row in plating_facts)==pytest.approx(expected)
