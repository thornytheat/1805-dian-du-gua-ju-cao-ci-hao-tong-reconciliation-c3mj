import numpy as np
from .contracts import plating_Scaling, plating_Support
from .derivations import plating_FEATURE_NAMES, plating_feature_facts, plating_signal_row, plating_scaled_inputs
from ..profile import plating_AREA_NAMES


def plating_as_matrix(rows):
    matrix = np.asarray([row.number for row in rows], dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] != len(plating_FEATURE_NAMES):
        raise ValueError('需要非空且列宽一致的特征矩阵')
    if not np.isfinite(matrix).all():
        raise ValueError('报告含非有限特征')
    return matrix


def plating_learn_geometry(rows):
    matrix = plating_as_matrix(rows)
    plating_center = np.median(matrix, axis=0)
    plating_quantiles = np.quantile(matrix, [.15, .85], axis=0)
    plating_width = plating_quantiles[1] - plating_quantiles[0]
    plating_degenerate = plating_width <= 1e-9
    return plating_Scaling(tuple(plating_center), tuple(np.where(plating_degenerate, 1., plating_width)),
                   tuple(name for name, plating_closed in zip(plating_FEATURE_NAMES, plating_degenerate, strict=True) if plating_closed), len(matrix))


def plating_to_standard(matrix, geometry):
    return (np.asarray(matrix, dtype=np.float64) - geometry.centers) / geometry.scales


def plating_support_check(row, geometry, seen_areas):
    plating_standard = plating_to_standard(row.number, geometry)
    plating_raw_positions = plating_scaled_inputs(row.source_values)
    plating_reasons = []
    plating_novel = [plating_FEATURE_NAMES[i] for i, plating_position in enumerate(plating_raw_positions) if not -.18 <= plating_position <= 1.18]
    if plating_novel:
        plating_reasons.append('OUTSIDE_READING_ENVELOPE')
    if row.area not in seen_areas:
        plating_reasons.append('AREA_WITHOUT_HISTORY')
    plating_columns = tuple(plating_FEATURE_NAMES[i] for i in np.argsort(-np.abs(plating_standard), kind='stable')[:3])
    plating_distance = float(np.max(np.abs(plating_standard)))
    if plating_distance > 4.2:
        plating_reasons.append('OUTSIDE_TRAINING_SUPPORT')
    return plating_Support(plating_distance, tuple(plating_reasons), tuple(plating_novel) or plating_columns)


def plating_per_area(rows):
    rows = tuple(rows)
    return {name: sum(row.area == name for row in rows) for name in plating_AREA_NAMES}


def plating_perturbation_paths(ticket, geometry):
    from dataclasses import replace
    from ..profile import plating_FIELDS
    plating_origin = plating_signal_row(ticket)
    raw = plating_origin.source_values
    plating_positive = []
    plating_negative = []
    for plating_position, (field,plating_label,plating_lower,plating_upper) in enumerate(plating_FIELDS):
        plating_span = float(plating_upper)-float(plating_lower)
        plating_step = max(.01, plating_span*.04)
        plating_measure = raw[plating_position]
        plating_upper_perturbation = list(raw)
        plating_lower_perturbation = list(raw)
        plating_upper_perturbation[plating_position] = plating_measure + plating_step
        plating_lower_perturbation[plating_position] = max(0.,plating_measure-plating_step)
        plating_up = plating_signal_row(replace(ticket,readings=tuple(plating_upper_perturbation)))
        plating_down = plating_signal_row(replace(ticket,readings=tuple(plating_lower_perturbation)))
        plating_positive.append((field,plating_label,plating_measure,plating_upper_perturbation[plating_position],plating_up))
        plating_negative.append((field,plating_label,plating_measure,plating_lower_perturbation[plating_position],plating_down))
    plating_findings = []
    baseline = plating_to_standard(plating_origin.number,geometry)
    for plating_up,plating_down in zip(plating_positive,plating_negative,strict=True):
        plating_high_delta = plating_to_standard(plating_up[-1].number,geometry)-baseline
        plating_low_delta = plating_to_standard(plating_down[-1].number,geometry)-baseline
        plating_fields = tuple(plating_FEATURE_NAMES[plating_slot] for plating_slot,value in enumerate(plating_high_delta) if abs(value)>1e-8)
        plating_findings.append({'field':plating_up[0],'label':plating_up[1],'original':plating_up[2],'low':plating_down[3],'high':plating_up[3],
                         'lower_input':plating_down[-1].number,'upper_input':plating_up[-1].number,'affected':plating_fields,
                         'span_movement':float(np.linalg.norm(plating_high_delta-plating_low_delta))})
    return plating_findings


def plating_feature_quality(rows,geometry):
    samples = tuple(rows)
    matrix = plating_to_standard(plating_as_matrix(samples),geometry)
    plating_violations = []
    for plating_slot, name in enumerate(plating_FEATURE_NAMES):
        plating_column = matrix[:,plating_slot]
        plating_center = float(np.median(plating_column))
        plating_deviations = np.abs(plating_column-plating_center)
        plating_violations.append({'feature':name,'max_robust_distance':float(np.max(plating_deviations)),
                           'beyond_training_width':int(np.count_nonzero(plating_deviations>1.)),
                           'same_center':int(np.count_nonzero(plating_deviations<1e-6))})
    return plating_violations
def plating_summarize_feature_flags(rows, geometry, observed_areas):
    items = [plating_support_check(row,geometry,observed_areas) for row in rows]
    plating_counters = {}
    for item in items:
        for plating_column in item.contributing:
            if item.reasons:
                plating_counters[plating_column] = plating_counters.get(plating_column,0) + 1
    return {'review_columns':plating_counters,'observed':len(items),'accepted':sum(item.accepted for item in items),
            'out_of_support':sum(not item.accepted for item in items)}
