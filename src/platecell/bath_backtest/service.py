from collections import defaultdict
from statistics import mean, median
from .calibration import plating_calibrate, plating_residual_radius
from .contracts import plating_Validation


def plating_benchmark(labels, classification):
    plating_settled = [plating_label for plating_label in labels if plating_label is not None]
    if not plating_settled:
        raise ValueError('参考线缺少成熟结果')
    return mean(plating_settled) if classification else median(plating_settled)


def plating_average_precision(points):
    plating_total = sum(plating_actual == 1 for _, plating_actual in points)
    if not plating_total:
        return None
    plating_buckets = defaultdict(list)
    for plating_estimate, plating_actual in points:
        plating_buckets[plating_estimate].append(plating_actual)
    plating_considered = plating_retrieved = 0
    plating_result = 0.0
    for plating_score in sorted(plating_buckets, reverse=True):
        plating_group = plating_buckets[plating_score]
        plating_hits = int(sum(plating_group))
        plating_retrieved += plating_hits
        plating_considered += len(plating_group)
        plating_result += plating_hits / plating_total * plating_retrieved / plating_considered
    return plating_result


def plating_evaluate(pairs, mapping, baseline, classification):
    plating_by_area = defaultdict(list)
    for raw, row in pairs:
        if row.target is None or row.censored:
            continue
        plating_estimate = mapping.apply(raw)
        low, high = mapping.band(raw)
        plating_by_area[row.area].append((plating_estimate, row.target, low <= row.target <= high))
    rows = [plating_record for plating_group in plating_by_area.values() for plating_record in plating_group]
    plating_loss = lambda guess, plating_actual: (guess-plating_actual)**2 if classification else abs(guess-plating_actual)
    plating_strata = tuple({'area': area, 'n': len(records), 'loss': round(mean(plating_loss(e, y) for e, y, _ in records), 6),
                    'covered': sum(plating_covered for _, _, plating_covered in records)} for area, records in sorted(plating_by_area.items()))
    return plating_Validation('Brier' if classification else 'MAE',
                      mean(plating_loss(plating_estimate, plating_actual) for plating_estimate, plating_actual, _ in rows) if rows else None,
                      mean(plating_loss(baseline, plating_actual) for _, plating_actual, _ in rows) if rows else None,
                      len(rows), sum(y == 1 for _, y, _ in rows) if classification else 0,
                      sum(plating_overlap for _, _, plating_overlap in rows),
                      plating_average_precision([(e,y) for e,y,_ in rows]) if classification else None, plating_strata)


def plating_audit_residuals(pairs,calibration):
    from statistics import median
    residuals = [(calibration.apply(plating_score)-row.target,row.area) for plating_score,row in pairs
                 if row.target is not None and not row.censored]
    if not residuals:
        return {'median':None,'bias':None,'coverage':None,'bands':[]}
    plating_buckets = []
    for area in sorted({name for _,name in residuals}):
        plating_signed = [plating_error for plating_error,name in residuals if name==area]
        plating_inside = sum(abs(plating_error)<=calibration.radius+1e-12 for plating_error in plating_signed)
        plating_buckets.append({'area':area,'observed':len(plating_signed),'bias':mean(plating_signed),
                        'covered':plating_inside,'overestimate':sum(plating_error>0 for plating_error in plating_signed),
                        'underestimate':sum(plating_error<0 for plating_error in plating_signed)})
    plating_global_error = [plating_error for plating_error,_ in residuals]
    return {'median':median(plating_global_error),'bias':mean(plating_global_error),'bands':plating_buckets,
            'coverage':sum(row['covered'] for row in plating_buckets)/len(plating_global_error)}


def plating_reliability_points(pairs,mapping):
    plating_effective = [(mapping.apply(plating_score),row.target) for plating_score,row in pairs if row.target is not None and not row.censored]
    if not mapping.classification:
        return []
    plating_bins = [[] for _ in range(5)]
    for plating_projection,plating_actual in plating_effective:
        plating_bins[min(4,int(plating_projection*5))].append((plating_projection,plating_actual))
    plating_reliability = []
    for plating_index,points in enumerate(plating_bins):
        if points:
            plating_avg_pred = mean(prediction for prediction,_ in points)
            plating_rate = mean(plating_actual for _,plating_actual in points)
        else:
            plating_avg_pred = plating_rate = None
        plating_reliability.append({'bin':plating_index,'bounds':[plating_index/5,(plating_index+1)/5],'n':len(points),
                            'predicted':plating_avg_pred,'observed':plating_rate,
                            'gap':abs(plating_avg_pred-plating_rate) if points else None})
    return plating_reliability
def plating_choose_operating_threshold(pairs,mapping,missed_cost=3.,false_cost=1.):
    if min(missed_cost,false_cost)<=0:
        raise ValueError('复核成本须为正')
    if not mapping.classification:
        return None
    labels = [(mapping.apply(plating_score),plating_point.target) for plating_score,plating_point in pairs if not plating_point.censored and plating_point.target is not None]
    if len({plating_label for _,plating_label in labels})<2:
        return None
    plating_cases = []
    for plating_level in (.15,.25,.35,.45,.55,.65,.75,.85):
        plating_missed = sum(plating_score<plating_level and plating_observed==1 for plating_score,plating_observed in labels)
        plating_unnecessary = sum(plating_score>=plating_level and plating_observed==0 for plating_score,plating_observed in labels)
        plating_cases.append({'threshold':plating_level,'missed':plating_missed,'unnecessary':plating_unnecessary,
                      'dispatch_loss':missed_cost*plating_missed+false_cost*plating_unnecessary})
    return {'minimum':min(plating_cases,key=lambda item:(item['dispatch_loss'],item['missed'],item['threshold'])),'grid':plating_cases}
