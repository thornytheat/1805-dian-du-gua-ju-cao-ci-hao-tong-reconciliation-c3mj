from platecell.copper_signals.derivations import plating_derive,plating_scaled_inputs
from platecell.anode_issue.service import plating_demand_and_limits

import pytest

plating_READINGS = (36.5, 33.0, 12.5, 5.5)


def test_effective_area_at_working_midpoint():
    plating_actual = plating_derive(plating_READINGS)[4]
    assert plating_actual == pytest.approx(0.25)
    assert plating_scaled_inputs(plating_READINGS)[0] == pytest.approx(0.5)
    assert plating_derive(plating_READINGS)[0] == pytest.approx(0.5)

def test_coulomb_load_at_working_midpoint():
    plating_actual = plating_derive(plating_READINGS)[5]
    assert plating_actual == pytest.approx(0.45)
    assert plating_scaled_inputs(plating_READINGS)[1] == pytest.approx(0.5)
    assert plating_derive(plating_READINGS)[1] == pytest.approx(0.5)

def test_dragout_loss_at_working_midpoint():
    plating_actual = plating_derive(plating_READINGS)[6]
    assert plating_actual == pytest.approx(0.25)
    assert plating_scaled_inputs(plating_READINGS)[2] == pytest.approx(0.5)
    assert plating_derive(plating_READINGS)[2] == pytest.approx(0.5)

def test_ammeter_balance_at_working_midpoint():
    plating_actual = plating_derive(plating_READINGS)[7]
    assert plating_actual == pytest.approx(0.0)
    assert plating_scaled_inputs(plating_READINGS)[3] == pytest.approx(0.5)
    assert plating_derive(plating_READINGS)[3] == pytest.approx(0.5)


def test_anode_issue_independent_dimension_capacity():
    plating_required, plating_minutes, threshold, plating_rank, plating_flags = plating_demand_and_limits(plating_READINGS,11.,(4.,16.))
    assert plating_required == pytest.approx(4.58)
    assert plating_minutes == 43
    assert plating_required > 0 and plating_minutes > 0
    assert not plating_flags and plating_rank > 0

def test_copper_signals_source_boundaries():
    plating_floor, plating_ceiling = (5.0, 10.0, 1.0, 0.0), (68.0, 56.0, 24.0, 11.0)
    assert plating_scaled_inputs(plating_floor) == (0.,0.,0.,0.)
    assert plating_scaled_inputs(plating_ceiling) == (1.,1.,1.,1.)
    assert len(plating_derive(plating_floor)) == len(plating_derive(plating_ceiling)) == 8
