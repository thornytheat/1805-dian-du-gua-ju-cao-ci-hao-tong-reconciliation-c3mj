from dataclasses import replace
from datetime import timedelta
from platecell.tank_chronicle.service import plating_for_decision, plating_revision_chain,plating_embargo_audit
from platecell.tank_chronicle.timeline import plating_visible_versions


def test_future_correction_cannot_reach_training(session):
    # TRAP-42
    plating_original=session.replay.fit.booked[0]
    plating_future=replace(plating_original,revision=99,received=session.clock.scored+timedelta(days=1),outcome=999.)
    plating_second=plating_for_decision(session.source.rows+(plating_future,),session.clock)
    assert plating_second.fit.booked==session.replay.fit.booked
    assert plating_second.calibration.booked==session.replay.calibration.booked
    assert plating_second.audit.booked==session.replay.audit.booked


def test_windows_never_share_an_identity(session):
    plating_groups=[session.replay.fit.row_keys(),session.replay.calibration.row_keys(),session.replay.audit.row_keys()]
    assert all(plating_groups[i].isdisjoint(plating_groups[j]) for i in range(len(plating_groups)) for j in range(i+1,len(plating_groups)))
    assert sum(map(len,plating_groups))==plating_embargo_audit(session.replay)['eligible']


def test_late_delivery_retained_in_report(session):
    plating_delays=[plating_reason for window in (session.replay.fit,session.replay.calibration,session.replay.audit) for _,plating_reason in window.excluded]
    assert 'LATE_DELIVERY' in plating_delays
    assert 'EMBARGO' in plating_delays
    assert 'LABEL_NOT_MATURE' in plating_delays


def test_revision_chain_marks_future_unavailable(session):
    plating_original=next(row for row in session.replay.live if row.revision>1)
    plating_history=plating_revision_chain(session.source.rows,plating_original.reference,session.clock.scored)
    assert [row['state'] for row in plating_history]==['已替代','使用中','未到达']
    assert plating_history[1]['revision']==plating_original.revision


def test_order_of_delivery_does_not_change_replay(session):
    plating_reversed_replay=plating_for_decision(reversed(session.source.rows),session.clock)
    assert plating_reversed_replay.fit.booked==session.replay.fit.booked
    assert plating_reversed_replay.live==session.replay.live


def test_event_and_receipt_must_both_be_visible(session):
    # TRAP-23
    plating_record=session.replay.live[0]
    plating_later=replace(plating_record,received=session.clock.scored+timedelta(minutes=1))
    assert not plating_visible_versions([plating_later],session.clock.scored)
    assert plating_visible_versions([plating_record],session.clock.scored)==(plating_record,)


def test_clock_reconciles_every_stored_revision(session):
    from platecell.tank_chronicle.service import plating_clock_diagnostics
    plating_total=plating_clock_diagnostics(session.source.rows,session.replay,session.clock)
    assert plating_total['total']==len(session.source.rows)
    assert plating_total['by_status']['FUTURE']>=1
    assert plating_total['by_status']['SUPERSEDED']>=1
    assert plating_total['queued']==len(session.replay.live)
    assert plating_total['changes'][0]['excluded_revision']==3


def test_comparison_replays_selected_document(session):
    from platecell.tank_chronicle.service import plating_cutoff_comparison
    ticket=next(item for item in session.replay.live if item.revision==2)
    plating_result=plating_cutoff_comparison(session.source.rows,ticket.reference,session.clock.fit_end,session.clock.scored)
    assert plating_result['before'] is None
    assert plating_result['after']['revision']==2
    assert plating_result['changed']
    plating_same=plating_cutoff_comparison(session.source.rows,ticket.reference,session.clock.scored,session.clock.scored)
    assert plating_same['before']==plating_same['after']
    assert not plating_same['changed']


def test_overlapping_identity_removed_even_when_event_is_revised(session):
    from platecell.tank_chronicle.contracts import plating_Window
    from platecell.tank_chronicle.timeline import plating_drop_overlaps
    plating_record=session.replay.calibration.booked[0]
    window=plating_Window('later',(session.clock.fit_end,session.clock.calibration_end),(plating_record,),())
    after=plating_drop_overlaps(window,{plating_record.reference})
    assert after.count()==0
    assert after.excluded==((plating_record.reference,'ALREADY_SEEN'),)
