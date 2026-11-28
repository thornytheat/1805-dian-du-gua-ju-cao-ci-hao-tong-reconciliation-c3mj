from collections import Counter
from .contracts import plating_ShiftReport
from .buckets import plating_column_shift, plating_fit_breaks, plating_hist_counts, plating_psi
from ..copper_signals.service import plating_FEATURE_NAMES, plating_support_check
from ..profile import plating_AREA_NAMES


def plating_watch(reference, present, geometry):
    plating_known = {row.area for row in reference}
    plating_outside = Counter(row.area for row in present if not plating_support_check(row, geometry, plating_known).accepted)
    plating_old_areas = Counter(row.area for row in reference)
    plating_new_areas = Counter(row.area for row in present)
    plating_buckets = [plating_column_shift(name, [r.number[i] for r in reference], [r.number[i] for r in present])
               for i, name in enumerate(plating_FEATURE_NAMES)]
    plating_risk = sum(plating_outside.values())
    plating_areas = tuple({'area': name, 'training': plating_old_areas[name], 'current': plating_new_areas[name], 'outside': plating_outside[name],
                   'share_delta': round(plating_new_areas[name]/max(1,len(present))-plating_old_areas[name]/max(1,len(reference)), 5)}
                  for name in plating_AREA_NAMES)
    plating_maximum = max(plating_entry.divergence for plating_entry in plating_buckets)
    if not present:
        plating_level = 'EMPTY'
    elif plating_risk/len(present) > .25:
        plating_level = 'HIGH_OOD'
    elif plating_maximum >= .25:
        plating_level = 'WATCH_SHIFT'
    else:
        plating_level = 'STABLE'
    return plating_ShiftReport(tuple(sorted(plating_buckets,key=lambda row: (-row.divergence, row.column))), plating_areas, plating_level, len(present), plating_risk)


def plating_largest_contributors(report, take=3):
    if take < 1:
        raise ValueError('至少保留一列漂移证据')
    return tuple(plating_feature.public() for plating_feature in report.features[:take])


def plating_conditional_population(report, reference, present):
    # A global mix change can hide a stable process in each work area.
    plating_evidence = []
    for area in plating_AREA_NAMES:
        plating_previous = tuple(row for row in reference if row.area==area)
        current = tuple(row for row in present if row.area==area)
        if not plating_previous or not current:
            plating_evidence.append({'area':area,'state':'NO_PAIR','source':len(plating_previous),'present':len(current),'variables':[]})
            continue
        plating_components = []
        for plating_column, name in enumerate(plating_FEATURE_NAMES):
            source = [row.number[plating_column] for row in plating_previous]
            plating_delivered = [row.number[plating_column] for row in current]
            plating_candidate = plating_column_shift(name,source,plating_delivered)
            plating_overall = next(item for item in report.features if item.column==plating_candidate.column)
            plating_components.append({'feature':name,'conditional_psi':plating_candidate.divergence,
                               'global_psi':plating_overall.divergence,'excess':plating_candidate.divergence-plating_overall.divergence})
        plating_evidence.append({'area':area,'state':'LOW_COUNTS' if min(len(plating_previous),len(current))<8 else 'COMPARABLE',
                         'source':len(plating_previous),'present':len(current),
                         'variables':sorted(plating_components,key=lambda item:(-item['conditional_psi'],item['feature']))})
    return plating_evidence


def plating_isolate_mix(reference,present):
    plating_source_areas = Counter(item.area for item in reference)
    plating_current_areas = Counter(item.area for item in present)
    if not plating_source_areas or not plating_current_areas:
        return {'balance':0.,'focus':None,'rows':[]}
    plating_n_old,plating_n_new = sum(plating_source_areas.values()),sum(plating_current_areas.values())
    plating_entries = []
    for area in plating_AREA_NAMES:
        plating_previous = plating_source_areas[area]/plating_n_old
        current = plating_current_areas[area]/plating_n_new
        plating_entries.append({'area':area,'before':plating_previous,'now':current,'distance':abs(current-plating_previous)})
    plating_dominant = max(plating_entries,key=lambda item:(item['distance'],item['area']))
    return {'balance':sum(item['distance'] for item in plating_entries)/2,'focus':plating_dominant['area'],'rows':plating_entries}


def plating_window_feedback(area, baseline, current, threshold=.25):
    from math import isfinite
    if threshold<=0 or not isfinite(threshold):
        raise ValueError('漂移报警线须为正有限值')
    baseline = [row for row in baseline if row.area==area]
    current = [row for row in current if row.area==area]
    if not baseline or not current:
        return []
    plating_identified = []
    for plating_column, name in enumerate(plating_FEATURE_NAMES):
        plating_score = plating_column_shift(name,[row.number[plating_column] for row in baseline],[row.number[plating_column] for row in current])
        if plating_score.divergence>=threshold:
            plating_identified.append(plating_score.public())
    return sorted(plating_identified,key=lambda item:(-item['psi'],item['feature']))
def plating_paired_historical_reasons(present,geometry,reference):
    plating_known = {plating_record.area for plating_record in reference}
    plating_suspect = [plating_support_check(plating_record,geometry,plating_known) for plating_record in present]
    counts = Counter(code for plating_finding in plating_suspect for code in plating_finding.reasons)
    return {'items':len(plating_suspect),'review':sum(not plating_finding.accepted for plating_finding in plating_suspect),
            'reasons':dict(counts),'furthest':max((item.novelty for item in plating_suspect),default=0.)}

def plating_observable_shift_alerts(present, reference, geometry):
    current = tuple(present)
    plating_training = tuple(reference)
    plating_changes = plating_watch(plating_training,current,geometry)
    return [{'area':area,'alerts':plating_window_feedback(area,plating_training,current)} for area in plating_AREA_NAMES
            if any(plating_part['area']==area and plating_part['current']>=3 for plating_part in plating_changes.areas)]
