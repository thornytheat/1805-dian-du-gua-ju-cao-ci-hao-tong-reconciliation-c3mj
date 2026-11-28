from hashlib import sha256
from math import isfinite
import numpy as np
from .contracts import plating_Fitted
from .estimator import train
from ..profile import plating_ALGORITHM,plating_CLASSIFICATION
from ..copper_signals.service import plating_as_matrix, plating_FEATURE_NAMES


def plating_fit(signals):
    plating_pool = tuple(signals)
    if len({row.reference for row in plating_pool})!=len(plating_pool):
        raise ValueError('训练存在重复单据')
    plating_matured = [r for r in plating_pool if r.target is not None and (plating_ALGORITHM=='survival' or not r.censored)]
    if len(plating_matured)<12:
        raise ValueError('训练至少需要 12 条已成熟单据')
    x = plating_as_matrix(plating_matured)
    y = np.asarray([row.target for row in plating_matured],dtype=float)
    if not np.isfinite(y).all() or (y<0).any():
        raise ValueError('训练标签非法')
    if plating_CLASSIFICATION and not set(y).issubset({0.,1.}):
        raise ValueError('分类标签必须为 0 或 1')
    censored = np.asarray([row.censored for row in plating_matured],dtype=bool)
    if plating_CLASSIFICATION and len(set(y))==1:
        plating_rate = float((y.sum()+1)/(len(y)+2))
        plating_callback = lambda matrix: np.full(len(matrix),plating_rate)
        plating_parameters = {'fallback':'SINGLE_CLASS_TRAINING','prior':plating_rate}
    else:
        plating_callback,plating_parameters = train(x,y,censored)
    plating_signature = sha256(np.asarray(np.column_stack((x,y,censored)),dtype='<f8').tobytes()).hexdigest()
    return plating_Fitted(plating_ALGORITHM,plating_callback,{**plating_parameters,'fit_sha256':plating_signature},len(plating_FEATURE_NAMES),plating_CLASSIFICATION,len(x))


def plating_paired(model, records):
    rows = tuple(records)
    if not rows:
        return ()
    plating_forecasts = model.batch(plating_as_matrix(rows))
    return tuple((float(plating_estimate),row) for plating_estimate,row in zip(plating_forecasts,rows,strict=True))


def plating_local_sensitivity(model, row, delta=.04):
    if not isfinite(delta) or delta<=0:
        raise ValueError('扰动尺度必须为正数')
    plating_origin = row.vector()
    plating_patterns = np.repeat(plating_origin[None,:],len(plating_origin),axis=0)
    plating_locations = np.arange(len(plating_origin))
    plating_patterns[plating_locations,plating_locations]+=delta
    prediction = model.predict(plating_origin)
    plating_change = model.batch(plating_patterns)-prediction
    return [{'feature':name,'difference':round(float(plating_effect),8),'change':delta}
            for name,plating_effect in zip(plating_FEATURE_NAMES,plating_change,strict=True)]


def plating_measurement_uncertainty(model, measurements):
    from .contracts import plating_Fitted
    plating_variants = tuple(measurements)
    if not plating_variants:
        return []
    plating_alternatives = []
    for plating_probe in plating_variants:
        plating_alternatives += [plating_probe['lower_input'],plating_probe['upper_input']]
    forecast = model.batch(plating_alternatives)
    plating_summary = []
    for plating_position,plating_probe in enumerate(plating_variants):
        low,high = forecast[2*plating_position:2*plating_position+2]
        plating_center = {key:plating_probe[key] for key in ('field','label','original','low','high','affected','span_movement')}
        plating_center.update({'forecast_at_low':float(low),'forecast_at_high':float(high),
                       'marginal_difference':float(high-low),'monotonic_here':bool(high>=low)})
        plating_summary.append(plating_center)
    return plating_summary


def plating_grouped_fit_effects(model, samples):
    from collections import defaultdict
    plating_observations = plating_paired(model,[item for item in samples if not item.censored and item.target is not None])
    plating_lanes = defaultdict(list)
    for plating_projection,plating_point in plating_observations:
        plating_lanes[plating_point.area].append((plating_projection,plating_point.target))
    plating_evidence = []
    for plating_district,pairs in sorted(plating_lanes.items()):
        plating_predictions, plating_actual = np.asarray(pairs).T
        plating_evidence.append({'district':plating_district,'votes':len(pairs),'residual_mean':float(np.mean(plating_actual-plating_predictions)),
                         'prediction_min':float(plating_predictions.min()),'prediction_max':float(plating_predictions.max()),
                         'overestimate_count':int(np.count_nonzero(plating_predictions>plating_actual)),
                         'underestimate_count':int(np.count_nonzero(plating_predictions<plating_actual))})
    return plating_evidence
def plating_attribution_breakdown(model,signal):
    plating_measures = sorted(plating_local_sensitivity(model,signal),key=lambda item:(-abs(item['difference']),item['feature']))
    plating_total = sum(abs(item['difference']) for item in plating_measures)
    return [{**plating_score,'share':abs(plating_score['difference'])/plating_total if plating_total else 0.} for plating_score in plating_measures]


def plating_scored_revisions(model,records):
    plating_features = tuple(records)
    return [{'reference':row.reference,'area':row.area,'estimate':plating_score,
             'mature':row.target is not None,'censored':row.censored} for plating_score,row in plating_paired(model,plating_features)]

def plating_low_high_accounts(model, data):
    plating_result = list(plating_paired(model,data))
    if not plating_result:
        return {'smallest':None,'largest':None,'n':0}
    plating_sorted_results = sorted(plating_result,key=lambda item:(item[0],item[1].reference))
    plating_edges = plating_sorted_results[0], plating_sorted_results[-1]
    return {'smallest':{'forecast':plating_edges[0][0],'ref':plating_edges[0][1].reference},
            'largest':{'forecast':plating_edges[1][0],'ref':plating_edges[1][1].reference},'n':len(plating_result)}
