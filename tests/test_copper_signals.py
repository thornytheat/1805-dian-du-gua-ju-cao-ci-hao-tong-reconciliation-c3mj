from dataclasses import replace
import numpy as np
import pytest
from platecell.copper_signals.service import plating_signal_row,plating_learn_geometry,plating_as_matrix,plating_support_check,plating_feature_facts,plating_FEATURE_NAMES,plating_to_standard


def test_zero_spread_is_well_defined(session):
    # TRAP-32
    plating_position=plating_signal_row(session.replay.fit.booked[0])
    plating_shape=plating_learn_geometry([plating_position]*15)
    assert tuple(plating_shape.scales)==(1.,)*8
    assert set(plating_shape.constant)==set(plating_FEATURE_NAMES)
    assert np.array_equal(plating_to_standard(plating_position.number,plating_shape), np.zeros(8))


def test_domain_signals_attach_numeric_evidence(session):
    ticket=session.replay.live[0]
    signal=plating_signal_row(ticket)
    plating_facts=plating_feature_facts(ticket.readings)
    assert len(signal.number)==8 and len(plating_facts)==4
    assert [plating_fact['raw'] for plating_fact in plating_facts]==list(ticket.readings)
    assert plating_facts[0]['derived']==round(signal.number[4],5)


def test_ood_can_veto_a_high_point_forecast(session):
    # TRAP-44
    signal=plating_signal_row(replace(session.replay.live[0],readings=(1e3,)*4))
    report=plating_support_check(signal,session.geometry,{signal.area})
    assert 'OUTSIDE_READING_ENVELOPE' in report.reasons
    assert report.novelty>4.2
    assert plating_FEATURE_NAMES[0] in report.contributing


def test_no_training_peek_into_candidates(session):
    plating_fit=[plating_signal_row(row) for row in session.replay.fit.booked]
    assert plating_learn_geometry(plating_fit)==session.geometry
    plating_extended=plating_learn_geometry(plating_fit+[replace(plating_fit[0],number=(9000.,)*8)]*len(plating_fit))
    assert plating_extended.centers!=session.geometry.centers


def test_unknown_area_requires_review(session):
    row=plating_signal_row(session.replay.live[0])
    plating_result=plating_support_check(row,session.geometry,set())
    assert not plating_result.accepted and 'AREA_WITHOUT_HISTORY' in plating_result.reasons


def test_empty_and_nonfinite_matrix_rejected(session):
    with pytest.raises(ValueError,match='非空'):
        plating_as_matrix([])
    row=plating_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='非有限'):
        plating_as_matrix([replace(row,number=(float('nan'),)*8)])


def test_physical_probe_updates_dependent_features(session):
    from platecell.copper_signals.service import plating_perturbation_paths
    ticket=session.replay.live[0]
    plating_details=plating_perturbation_paths(ticket,session.geometry)
    assert len(plating_details)==4
    assert tuple(row['original'] for row in plating_details)==ticket.readings
    for plating_index,plating_check in enumerate(plating_details):
        assert plating_check['upper_input'][plating_index]>plating_check['lower_input'][plating_index]
        assert plating_check['field'] in plating_check['affected']
        assert plating_check['span_movement']>0
    assert any(len(row['affected'])>1 for row in plating_details)


def test_perturbation_reads_physical_lower_bound(session):
    from platecell.copper_signals.service import plating_perturbation_paths
    plating_original=session.replay.live[0]
    plating_at_zero=replace(plating_original,readings=(0.,*plating_original.readings[1:]))
    plating_first=plating_perturbation_paths(plating_at_zero,session.geometry)[0]
    assert plating_first['low']==0.
    assert plating_first['low']==plating_first['original']<plating_first['high']
    assert plating_first['lower_input']==plating_signal_row(plating_at_zero).number


def test_quality_flags_shift_without_refitting(session):
    from platecell.copper_signals.service import plating_feature_quality
    plating_roster=list(session.training)
    plating_standard=plating_feature_quality(plating_roster,session.geometry)
    plating_addition=replace(plating_roster[0],number=(1000.,)*8)
    plating_modified=plating_feature_quality(plating_roster+[plating_addition],session.geometry)
    assert all(plating_new['max_robust_distance']>plating_prior['max_robust_distance'] for plating_new,plating_prior in zip(plating_modified,plating_standard,strict=True))
    assert [row['feature'] for row in plating_standard]==list(plating_FEATURE_NAMES)
