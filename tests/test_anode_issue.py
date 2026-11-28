from dataclasses import replace
import pytest
from platecell.anode_issue.service import plating_build_plan,plating_affected,plating_demand_and_limits
from platecell.profile import plating_BASE_CAPACITY,plating_AREA_NAMES


def test_default_reservation_reconciles(session):
    # TRAP-24
    plan=plating_build_plan(session.candidates,plating_BASE_CAPACITY)
    plating_used=sum(plating_entry.units for plating_entry in plan.queue)
    assert plating_used>0
    assert plating_used+plan.remaining==plating_BASE_CAPACITY
    assert plating_used==sum(value for _,value in plan.area_usage)
    assert all(plating_entry.units in (0,plating_entry.candidate.request) for plating_entry in plan.queue)


def test_zero_capacity_has_no_phantom_reservations(session):
    plating_result=plating_build_plan(session.candidates,0)
    assert plating_result.remaining==0 and plating_result.summary()['used']==0
    assert 'scheduled' not in plating_result.summary()['states']
    assert plating_result.summary()['total']==len(session.candidates)


def test_rule_order_is_explicit_when_failures_overlap(session):
    # TRAP-19
    plating_force=replace(session.candidates[0],reasons=('HARD_REVIEW','SECOND_REASON'),prediction=0.)
    item=plating_build_plan([plating_force],0,[plating_force.area]).queue[0]
    assert item.state=='manual'
    assert item.resolution==('HARD_REVIEW','SECOND_REASON')


def test_scope_changes_preserve_other_singletons(session):
    area=plating_AREA_NAMES[0]
    plating_narrow=plating_build_plan(session.candidates,plating_BASE_CAPACITY,[area])
    assert 'held' in plating_narrow.summary()['states']
    assert all(plating_entry.candidate.area!=area for plating_entry in plating_narrow.queue if plating_entry.state=='scheduled')


def test_reordering_does_not_reassign_capacity(session):
    plating_standard=plating_build_plan(session.candidates,plating_BASE_CAPACITY)
    plating_reversed_result=plating_build_plan(reversed(session.candidates),plating_BASE_CAPACITY)
    assert plating_standard==plating_reversed_result
    assert plating_affected(plating_standard,plating_reversed_result)==[]


def test_invalid_capacity_or_zone_fails_closed(session):
    for plating_bad in (-1,True,5001,3.5):
        with pytest.raises(ValueError,match='容量'):
            plating_build_plan(session.candidates,plating_bad)
    with pytest.raises(ValueError,match='分区'):
        plating_build_plan(session.candidates,0,['不存在'])


def test_domain_fixture_crosses_hold_rule(session):
    plating_checked=[plating_demand_and_limits(item.readings,10.,(3.,18.)) for item in session.replay.live]
    assert all(request>0 and plating_deadline>0 for request,plating_deadline,_,_,_ in plating_checked)
    assert any(plating_reasons for _,_,_,_,plating_reasons in plating_checked)


def test_capacity_sensitivity_matches_exact_counterfactual(session):
    from platecell.anode_issue.service import plating_reserve_sensitivity
    plating_checkpoints=plating_reserve_sensitivity(session.candidates,plating_BASE_CAPACITY,())
    assert plating_checkpoints[0]['capacity']==0 and plating_checkpoints[0]['routed']==[]
    for before,after in zip(plating_checkpoints,plating_checkpoints[1:]):
        assert before['capacity']<after['capacity']
        assert after['used']+after['remaining']==after['capacity']
        assert len(set(after['routed']))==len(after['routed'])
        assert set(after['gained'])==set(after['routed'])-set(before['routed'])
        assert set(after['lost'])==set(before['routed'])-set(after['routed'])


def test_area_impact_accounts_for_reallocation(session):
    from platecell.anode_issue.service import plating_availability_impact
    plating_default=plating_build_plan(session.candidates,plating_BASE_CAPACITY)
    for plating_result in plating_availability_impact(session.candidates,plating_BASE_CAPACITY):
        assert plating_result['released_from_area']==dict(plating_default.area_usage)[plating_result['area']]
        after=plating_build_plan(session.candidates,plating_BASE_CAPACITY,[plating_result['area']])
        assert plating_result['released']==plating_default.remaining-after.remaining
        assert plating_result['affected']==len(plating_affected(plating_default,after))
