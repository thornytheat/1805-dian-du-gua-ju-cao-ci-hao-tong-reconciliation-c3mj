import math
from platecell.bath_shift.service import plating_fit_breaks,plating_hist_counts,plating_psi,plating_watch,plating_largest_contributors
from platecell.copper_signals.service import plating_signal_row


def test_constant_baseline_keeps_off_center_buckets():
    reference=[12.]*20
    cuts=plating_fit_breaks(reference)
    assert len(cuts)==2
    assert plating_hist_counts(reference,cuts).tolist()==[0,20,0]
    assert plating_hist_counts([11.,12.,15.],cuts).tolist()==[1,1,1]


def test_psi_empty_live_is_defined():
    assert plating_psi([0,15,5],[0,0,0])==0
    assert plating_psi([0,15,5],[0,15,5])==0


def test_psi_compares_known_distribution():
    expected=(8.5/10-1.5/10)*math.log(8.5/1.5)+(1.5/10-8.5/10)*math.log(1.5/8.5)
    assert math.isclose(plating_psi([1,8],[8,1]),expected)


def test_area_totals_are_reconciled(session):
    report=session.shift.public()
    assert sum(row['current'] for row in report['areas'])==report['live_count']
    assert sum(row['outside'] for row in report['areas'])==report['outside']
    assert all(sum(plating_entry['current_buckets'])==report['live_count'] for plating_entry in report['features'])


def test_missing_live_batch_does_not_raise_alarm(session):
    reference=[plating_signal_row(row) for row in session.replay.fit.booked]
    plating_empty=plating_watch(reference,(),session.geometry)
    assert plating_empty.level=='EMPTY' and plating_empty.reviewed==0
    assert all(value.divergence==0 for value in plating_empty.features)


def test_report_preserves_training_fences(session):
    reference=[plating_signal_row(row) for row in session.replay.fit.booked]
    plating_empty=plating_watch(reference,(),session.geometry)
    plating_full=plating_largest_contributors(session.shift,take=8)
    plating_limits={plating_entry.column:plating_entry.cuts for plating_entry in plating_empty.features}
    assert all(tuple(plating_entry['cuts'])==plating_limits[plating_entry['feature']] for plating_entry in plating_full)


def test_area_drill_down_preserves_only_same_work_area(session):
    from platecell.bath_shift.service import plating_conditional_population
    reference=session.training
    live=tuple(session.live_signals.values())
    report=plating_conditional_population(session.shift,reference,live)
    assert sum(row['source'] for row in report)==len(reference)
    assert sum(row['present'] for row in report)==len(live)
    for plating_subset in report:
        assert len(plating_subset['variables'])==8
        for plating_variable in plating_subset['variables']:
            assert plating_variable['excess']==plating_variable['conditional_psi']-plating_variable['global_psi']


def test_composition_variation_has_exact_limit(session):
    from platecell.bath_shift.service import plating_isolate_mix
    plating_full=session.training
    plating_left=plating_full[0].area
    plating_first=[plating_part for plating_part in plating_full if plating_part.area==plating_left]
    plating_rest=[plating_part for plating_part in plating_full if plating_part.area!=plating_left]
    assert plating_isolate_mix(plating_first,plating_rest)['balance']>0.999
    assert plating_isolate_mix(plating_first,plating_first)['balance']==0.
    assert plating_isolate_mix(plating_first,[])['focus'] is None


def test_reason_counters_match_ood_gate(session):
    from platecell.bath_shift.service import plating_paired_historical_reasons
    live=tuple(session.live_signals.values())
    values=plating_paired_historical_reasons(live,session.geometry,session.training)
    expected=session.shift.abnormal
    assert values['items']==len(live) and values['review']==expected
    assert values['furthest']>1
    assert sum(values['reasons'].values())>=expected
