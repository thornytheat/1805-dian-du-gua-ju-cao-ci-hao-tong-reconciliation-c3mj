from dataclasses import replace

import pytest

from platecell.bath_backtest.zone_service import (
    plating_build_zone_gates,
    plating_equal_area_anchor,
    plating_zone_calibration,
    plating_zone_coverage,
    plating_zone_gate,
)
from platecell.bath_backtest.zones import (
    plating_COVERAGE_TARGET,
    plating_MIN_AUDIT_SAMPLES,
)
from platecell.copper_signals.contracts import plating_Signals


def _pair(reference, area, forecast, target=None, censored=False):
    row = plating_Signals(reference=reference, area=area, number=(1.0,),
                          source_values=(1.0,), target=target, censored=censored)
    return (forecast, row)


def _area_pairs(area, forecasts, targets, tag=''):
    return [_pair(f'{area}-{tag}-{index}', area, forecast, target)
            for index, (forecast, target) in enumerate(zip(forecasts, targets))]


def _replicate(pairs, times):
    replicated = []
    for copy in range(times):
        for forecast, row in pairs:
            replicated.append((forecast, replace(row, reference=f'{row.reference}-c{copy}')))
    return replicated


def test_equal_weight_anchor_ignores_area_mix():
    # 两槽等权锚点不受槽次占比影响：复制任一槽的样本不会移动锚点参数。
    first = _area_pairs('A', [10.0] * 8, [12.0] * 8)
    second = _area_pairs('B', [10.0] * 8, [16.0] * 8)
    balanced = {'A': first, 'B': second}
    skewed = {'A': _replicate(first, 3), 'B': second}
    anchor_balanced, _ = plating_equal_area_anchor(balanced, False)
    anchor_skewed, _ = plating_equal_area_anchor(skewed, False)
    assert anchor_balanced.bias == pytest.approx(anchor_skewed.bias)
    assert anchor_balanced.radius == pytest.approx(anchor_skewed.radius)
    # 等权锚点的偏差是两槽偏差(+2 与 +6)的中点，而不是按样本量加权。
    assert anchor_balanced.bias == pytest.approx(4.0)

def test_small_area_borrows_anchor_instead_of_widening_band():
    # 小槽单条极端残差若单独校准会把半径拉得极大；收缩后区间向锚点宽度靠拢。
    anchor_pool = {
        'A': _area_pairs('A', [10.0] * 12, [12.0] * 12),
        'B': _area_pairs('B', [10.0] * 12, [12.0] * 12),
        'C': _area_pairs('C', [10.0] * 12, [12.0] * 12),
    }
    narrow_anchor, _ = plating_equal_area_anchor(anchor_pool, False)
    small = _area_pairs('小件槽', [10.0, 10.0, 10.0, 10.0], [10.0, 10.0, 10.0, 30.0])
    standalone = plating_zone_calibration({'小件槽': small}, '小件槽', False)
    pooled = dict(anchor_pool)
    pooled['小件槽'] = small
    borrowed = plating_zone_calibration(pooled, '小件槽', False)
    assert standalone.mapping.radius > 15.0
    assert borrowed.mapping.radius < standalone.mapping.radius
    assert 0.0 < borrowed.borrow_weight <= 1.0
    assert borrowed.borrow_weight > 0.0
    assert narrow_anchor.radius == pytest.approx(0.0)


def test_mature_area_keeps_own_calibration():
    pool = {
        'A': _area_pairs('A', [10.0] * 18, [12.0] * 18),
        'B': _area_pairs('B', [10.0] * 18, [8.0] * 18),
    }
    zone = plating_zone_calibration(pool, 'A', False)
    assert zone.zone_status == 'LOCAL_VALIDATED'
    assert zone.borrow_weight == 0.0
    assert zone.mapping.bias == pytest.approx(2.0)


def test_area_without_local_labels_falls_back_to_anchor():
    pool = {
        'A': _area_pairs('A', [10.0] * 12, [12.0] * 12),
        'B': _area_pairs('B', [10.0] * 12, [14.0] * 12),
    }
    zone = plating_zone_calibration(pool, '空槽', False)
    assert zone.zone_status == 'NO_LOCAL_LABELS'
    assert zone.borrow_weight == 1.0
    assert zone.mapping.bias == pytest.approx(3.0)


def test_backtest_coverage_gate_approves_at_target():
    zone = plating_zone_calibration(
        {'A': _area_pairs('A', [10.0] * 10, [10.0] * 10)}, 'A', False)
    # 半径 2：10 单中 8 单落区间，恰好达到 80%。
    audit = [_pair(f'a-{i}', 'A', 10.0, 10.0 if i < 8 else 15.0) for i in range(10)]
    gate = plating_zone_gate(zone, audit)
    assert gate.eligible is True and gate.reason is None
    assert gate.coverage == pytest.approx(plating_COVERAGE_TARGET)


def test_backtest_coverage_below_target_forces_manual_review():
    zone = plating_zone_calibration(
        {'A': _area_pairs('A', [10.0] * 10, [10.0] * 10)}, 'A', False)
    audit = [_pair(f'a-{i}', 'A', 10.0, 10.0 if i < 7 else 15.0) for i in range(10)]
    gate = plating_zone_gate(zone, audit)
    assert gate.eligible is False
    assert gate.reason == 'COVERAGE_BELOW_TARGET'
    assert gate.coverage == pytest.approx(.7)


def test_insufficient_backtest_evidence_is_manual_without_coverage_claim():
    zone = plating_zone_calibration(
        {'A': _area_pairs('A', [10.0] * 10, [10.0] * 10)}, 'A', False)
    audit = [_pair(f'a-{i}', 'A', 10.0, 10.0) for i in range(plating_MIN_AUDIT_SAMPLES - 1)]
    gate = plating_zone_gate(zone, audit)
    assert gate.eligible is False
    assert gate.reason == 'INSUFFICIENT_BACKTEST'
    assert gate.coverage is None


def test_calibration_window_never_uses_audit_actuals():
    # 留出窗实耗即便极端偏移，也不能改动校准窗得出的区间（防数据泄漏）。
    cal = {'A': _area_pairs('A', [10.0] * 12, [12.0] * 12)}
    clean_audit = [_pair(f'a-{i}', 'A', 10.0, 12.0) for i in range(8)]
    poisoned_audit = [_pair(f'a-{i}', 'A', 10.0, 99.0) for i in range(8)]
    gates_clean = plating_build_zone_gates(
        [pair for pairs in cal.values() for pair in pairs], clean_audit, False, ('A',))
    gates_poisoned = plating_build_zone_gates(
        [pair for pairs in cal.values() for pair in pairs], poisoned_audit, False, ('A',))
    clean_band = gates_clean['A'].calibration.mapping.radius
    poisoned_band = gates_poisoned['A'].calibration.mapping.radius
    assert clean_band == pytest.approx(poisoned_band)
    assert gates_poisoned['A'].eligible is False
    assert gates_poisoned['A'].reason == 'COVERAGE_BELOW_TARGET'


def test_mix_only_shift_preserves_bands_and_eligibility():
    # 改变各槽样本占比（重复记录）不应改变任一槽的区间与试算资格。
    # 两槽均达到局部成熟样本数，区间完全由槽内证据决定，对占比变化天然免疫。
    cal = {
        'A': _area_pairs('A', [10.0] * 18, [12.0] * 18),
        'B': _area_pairs('B', [10.0] * 18, [9.0] * 18),
    }
    audit = {
        'A': [_pair(f'a-{i}', 'A', 10.0, 12.0) for i in range(8)],
        'B': [_pair(f'b-{i}', 'B', 10.0, 9.0) for i in range(8)],
    }
    baseline = plating_build_zone_gates(
        [p for pairs in cal.values() for p in pairs],
        [p for pairs in audit.values() for p in pairs], False, ('A', 'B'))
    shifted_cal = {'A': _replicate(cal['A'], 4), 'B': cal['B']}
    shifted_audit = {'A': _replicate(audit['A'], 4), 'B': audit['B']}
    shifted = plating_build_zone_gates(
        [p for pairs in shifted_cal.values() for p in pairs],
        [p for pairs in shifted_audit.values() for p in pairs], False, ('A', 'B'))
    for area in ('A', 'B'):
        before = baseline[area].calibration.mapping
        after = shifted[area].calibration.mapping
        assert (before.bias, before.slope, before.radius) == \
               pytest.approx((after.bias, after.slope, after.radius))
        assert baseline[area].eligible == shifted[area].eligible


def test_censored_and_unmatured_actuals_do_not_count_as_evidence():
    zone = plating_zone_calibration(
        {'A': _area_pairs('A', [10.0] * 10, [10.0] * 10)}, 'A', False)
    audit = [
        _pair('open-1', 'A', 10.0, None),
        _pair('open-2', 'A', 10.0, 15.0, censored=True),
    ] + [_pair(f'ok-{i}', 'A', 10.0, 10.0) for i in range(plating_MIN_AUDIT_SAMPLES)]
    covered, total = plating_zone_coverage(audit, zone.mapping)
    assert total == plating_MIN_AUDIT_SAMPLES and covered == plating_MIN_AUDIT_SAMPLES
    # 只有两条不可判定证据时，覆盖率不可下结论。
    weak = audit[:2]
    assert plating_zone_gate(zone, weak).reason == 'INSUFFICIENT_BACKTEST'


def test_failed_zone_gate_routes_live_tickets_manual_without_copper(session):
    from platecell.anode_issue.service import plating_build_plan
    from platecell.profile import plating_BASE_CAPACITY

    failing_areas = {area for area, gate in session.zone_gates.items() if not gate.eligible}
    plan = plating_build_plan(session.candidates, plating_BASE_CAPACITY)
    for placement in plan.queue:
        if placement.candidate.area in failing_areas:
            assert placement.state == 'manual'
            assert placement.units == 0
            assert any(code in {'COVERAGE_BELOW_TARGET', 'INSUFFICIENT_BACKTEST'}
                       for code in placement.resolution)
    failing_usage = sum(units for area, units in plan.area_usage if area in failing_areas)
    assert failing_usage == 0
