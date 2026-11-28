from math import ceil, isfinite
from .contracts import plating_Candidate
from ..copper_signals.service import plating_feature_facts, plating_scaled_inputs


def plating_demand_and_limits(readings, prediction, band):
    plating_rack_area, plating_amp_hours, plating_conductivity, plating_rinse_count = plating_scaled_inputs(readings)
    plating_expected_platecell = prediction
    plating_requested_platecell = max(1,plating_expected_platecell*.28+3*plating_conductivity)
    plating_deadline_platecell = ceil(31+9*plating_rack_area+15*plating_amp_hours)
    plating_cutoff_platecell = 17.00 + .06 * plating_rack_area
    plating_priority_platecell = (band[1] + plating_expected_platecell) * (1 + .15*plating_rack_area)

    plating_reasons = []
    if plating_conductivity>.80 and plating_rinse_count>.72:
        plating_reasons.append('BATH_ID_COLLISION')
    if plating_amp_hours>.83 and plating_conductivity<.18:
        plating_reasons.append('AMMETER_CONFLICT')
    if plating_rack_area>.83 and plating_rinse_count<.15:
        plating_reasons.append('RINSE_CHECK')

    return (plating_requested_platecell, plating_deadline_platecell, plating_cutoff_platecell,
            plating_priority_platecell, tuple(plating_reasons))


def plating_judge(ticket, signal, mapping, support, model, zone_mapping=None, zone_gate=None):
    effective_mapping = zone_mapping if zone_mapping is not None else mapping
    raw = model.predict(signal.number)
    prediction = effective_mapping.apply(raw)
    band = effective_mapping.band(raw)
    if not isfinite(prediction):
        raise ValueError('预测应为有限值')
    request, plating_deadline, threshold, plating_priority, plating_errors = plating_demand_and_limits(ticket.readings, prediction, band)
    plating_reasons = list(plating_errors) + list(support.reasons)
    if effective_mapping.status in {'NO_LABELS', 'SINGLE_CLASS', 'LOW_SUPPORT'}:
        plating_reasons.append('CALIBRATION_REVIEW')
    # 槽级回测结论是自动试算的最终闸门：未通过即转人工，处置量在排产时记 0、不占铜。
    if zone_gate is not None and not zone_gate.eligible:
        plating_reasons.append(zone_gate.reason)
    return plating_Candidate(ticket.reference, ticket.area, round(prediction,6), tuple(round(v,6) for v in band),
                     max(1,ceil(request)), round(plating_priority,8), plating_reasons, threshold,
                     tuple(plating_feature_facts(ticket.readings)), plating_deadline, ticket.revision)
