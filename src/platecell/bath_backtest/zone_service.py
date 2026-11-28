import math
from collections import defaultdict

from .calibration import (
    plating_calibrate,
    plating_observed_pairs,
    plating_residual_radius,
    plating_stable_probability,
)
from .contracts import plating_Calibration
from .zones import (
    plating_ZoneCalibration,
    plating_ZoneGate,
    plating_COVERAGE_TARGET,
    plating_LOCAL_MATURITY,
    plating_MIN_AUDIT_SAMPLES,
    plating_MIN_LOCAL_LABELS,
)


def _classification_fit(known):
    """在校准窗内估计温度缩放后的仿射修正，返回 (bias, slope, 候选预测序列)。"""
    estimated, measured = zip(*known)
    estimated = list(estimated)
    measured = list(measured)
    if len(set(measured)) < 2:
        return 0.0, 1.0, estimated
    limited = [min(max(value, 1e-6), 1.0 - 1e-6) for value in estimated]
    logits = [math.log(value / (1.0 - value)) for value in limited]
    alternatives = []
    for temperature in (.70, .85, 1., 1.15, 1.4, 1.8):
        probabilities = plating_stable_probability([logit / temperature for logit in logits])
        alternatives.append((float(sum((p - y) ** 2 for p, y in zip(probabilities, measured)) / len(measured)),
                             abs(temperature - 1.), temperature))
    temperature = min(alternatives)[2]
    shaped = plating_stable_probability([logit / temperature for logit in logits])
    spread = float(sum((value - sum(shaped) / len(shaped)) ** 2 for value in shaped) / len(shaped))
    center_shaped = sum(shaped) / len(shaped)
    center_measured = sum(measured) / len(measured)
    covariance = sum((s - center_shaped) * (y - center_measured) for s, y in zip(shaped, measured)) / len(measured)
    slope = float(min(max(covariance / (spread + .022), .50), 1.35))
    bias = float((center_measured - slope * center_shaped) * .65)
    candidate = [min(max(bias + slope * value, 0.), 1.) for value in estimated]
    local_loss = sum((c - y) ** 2 for c, y in zip(candidate, measured)) / len(measured)
    raw_loss = sum((e - y) ** 2 for e, y in zip(estimated, measured)) / len(measured)
    if local_loss >= raw_loss:
        return 0.0, 1.0, estimated
    return bias, slope, candidate


def _local_parameters(pairs, classification):
    """仅使用一个槽在校准窗的成熟样本，返回局部修正参数与残差半径。"""
    known = plating_observed_pairs(pairs)
    if not known:
        return None
    estimated = [forecast for forecast, _ in known]
    measured = [target for _, target in known]
    if classification:
        bias, slope, candidate = _classification_fit(known)
        radius = plating_residual_radius([c - y for c, y in zip(candidate, measured)])
        return bias, slope, radius, len(known)
    bias = float(_median([y - e for e, y in zip(estimated, measured)]))
    residuals = [y - e - bias for e, y in zip(estimated, measured)]
    return bias, 1.0, plating_residual_radius(residuals), len(known)


def _median(values):
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2.0


def plating_equal_area_anchor(by_area_pairs, classification):
    """全厂锚点：先逐槽拟合再等权平均，槽次占比变化不改变锚点本身。"""
    area_parameters = []
    for area_pairs in by_area_pairs.values():
        fitted = _local_parameters(area_pairs, classification)
        if fitted is not None:
            area_parameters.append(fitted)
    if not area_parameters:
        return plating_calibrate((), classification), 'NO_LABELS'
    bias = sum(item[0] for item in area_parameters) / len(area_parameters)
    slope = sum(item[1] for item in area_parameters) / len(area_parameters)
    radius = sum(item[2] for item in area_parameters) / len(area_parameters)
    samples = sum(item[3] for item in area_parameters)
    return (plating_Calibration(bias, slope, radius, samples, 'POOLED_ANCHOR', classification),
            'POOLED_ANCHOR')


def plating_zone_calibration(by_area_pairs, area, classification):
    """单槽区间校准：局部证据按样本量向等权全厂锚点收缩。"""
    anchor, anchor_status = plating_equal_area_anchor(by_area_pairs, classification)
    local = _local_parameters(by_area_pairs.get(area, ()), classification)
    if local is None:
        mapping = plating_Calibration(anchor.bias, anchor.slope, anchor.radius,
                                      anchor.count, anchor_status, classification)
        return plating_ZoneCalibration(area, mapping, 0, 1.0, anchor_status, 'NO_LOCAL_LABELS')
    local_bias, local_slope, local_radius, local_count = local
    if local_count < plating_MIN_LOCAL_LABELS:
        borrow = 1.0
        zone_status = 'BORROWED_ANCHOR'
    else:
        borrow = max(0.0, (plating_LOCAL_MATURITY - local_count) /
                     (plating_LOCAL_MATURITY - plating_MIN_LOCAL_LABELS))
        zone_status = 'LOCAL_VALIDATED' if borrow == 0.0 else 'SHRUNK_LOCAL'
    bias = anchor.bias * borrow + local_bias * (1.0 - borrow)
    slope = anchor.slope * borrow + local_slope * (1.0 - borrow)
    # 收缩半径同时借用全厂宽度，避免小槽分位数把区间拉得失控。
    radius = anchor.radius * borrow + local_radius * (1.0 - borrow)
    mapping = plating_Calibration(bias, slope, radius, local_count, zone_status, classification)
    return plating_ZoneCalibration(area, mapping, local_count, borrow, anchor_status, zone_status)


def plating_zone_coverage(pairs, mapping):
    """在留出窗上统计槽内实耗对区间的覆盖，回测实耗只参与验收。"""
    covered = total = 0
    for forecast, row in pairs:
        if row.target is None or row.censored:
            continue
        total += 1
        low, high = mapping.band(forecast)
        if low - 1e-12 <= row.target <= high + 1e-12:
            covered += 1
    return covered, total


def plating_zone_gate(zone, audit_pairs):
    covered, total = plating_zone_coverage(audit_pairs, zone.mapping)
    if total < plating_MIN_AUDIT_SAMPLES:
        return plating_ZoneGate(zone.area, False, 'INSUFFICIENT_BACKTEST',
                                total, covered, None, zone)
    coverage = covered / total
    if coverage + 1e-12 < plating_COVERAGE_TARGET:
        return plating_ZoneGate(zone.area, False, 'COVERAGE_BELOW_TARGET',
                                total, covered, coverage, zone)
    return plating_ZoneGate(zone.area, True, None, total, covered, coverage, zone)


def plating_build_zone_gates(cal_pairs, audit_pairs, classification, areas):
    """按槽构建校准与回测准入。校准窗与留出窗严格分离，杜绝数据泄漏。"""
    cal_by_area = defaultdict(list)
    audit_by_area = defaultdict(list)
    for pair in cal_pairs:
        cal_by_area[pair[1].area].append(pair)
    for pair in audit_pairs:
        audit_by_area[pair[1].area].append(pair)
    gates = {}
    for area in areas:
        zone = plating_zone_calibration(cal_by_area, area, classification)
        gates[area] = plating_zone_gate(zone, audit_by_area.get(area, ()))
    return gates
