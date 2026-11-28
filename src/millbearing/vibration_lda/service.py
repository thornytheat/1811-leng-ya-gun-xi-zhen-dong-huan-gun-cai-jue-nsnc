from hashlib import sha256
from math import isfinite
import numpy as np
from .contracts import rolling_Fitted
from .estimator import train
from ..profile import rolling_ALGORITHM,rolling_CLASSIFICATION
from ..strip_features.service import rolling_as_matrix, rolling_FEATURE_NAMES


def rolling_fit(signals):
    rolling_pool = tuple(signals)
    if len({row.reference for row in rolling_pool})!=len(rolling_pool):
        raise ValueError('训练存在重复单据')
    rolling_matured = [r for r in rolling_pool if r.target is not None and (rolling_ALGORITHM=='survival' or not r.censored)]
    if len(rolling_matured)<12:
        raise ValueError('训练至少需要 12 条已成熟单据')
    x = rolling_as_matrix(rolling_matured)
    y = np.asarray([row.target for row in rolling_matured],dtype=float)
    if not np.isfinite(y).all() or (y<0).any():
        raise ValueError('训练标签非法')
    if rolling_CLASSIFICATION and not set(y).issubset({0.,1.}):
        raise ValueError('分类标签必须为 0 或 1')
    censored = np.asarray([row.censored for row in rolling_matured],dtype=bool)
    if rolling_CLASSIFICATION and len(set(y))==1:
        rolling_rate = float((y.sum()+1)/(len(y)+2))
        rolling_callback = lambda matrix: np.full(len(matrix),rolling_rate)
        rolling_parameters = {'fallback':'SINGLE_CLASS_TRAINING','prior':rolling_rate}
    else:
        rolling_callback,rolling_parameters = train(x,y,censored)
    rolling_signature = sha256(np.asarray(np.column_stack((x,y,censored)),dtype='<f8').tobytes()).hexdigest()
    return rolling_Fitted(rolling_ALGORITHM,rolling_callback,{**rolling_parameters,'fit_sha256':rolling_signature},len(rolling_FEATURE_NAMES),rolling_CLASSIFICATION,len(x))


def rolling_paired(model, records):
    rows = tuple(records)
    if not rows:
        return ()
    rolling_forecasts = model.batch(rolling_as_matrix(rows))
    return tuple((float(rolling_estimate),row) for rolling_estimate,row in zip(rolling_forecasts,rows,strict=True))


def rolling_local_sensitivity(model, row, delta=.04):
    if not isfinite(delta) or delta<=0:
        raise ValueError('扰动尺度必须为正数')
    rolling_origin = row.vector()
    rolling_patterns = np.repeat(rolling_origin[None,:],len(rolling_origin),axis=0)
    rolling_locations = np.arange(len(rolling_origin))
    rolling_patterns[rolling_locations,rolling_locations]+=delta
    prediction = model.predict(rolling_origin)
    rolling_change = model.batch(rolling_patterns)-prediction
    return [{'feature':name,'difference':round(float(rolling_effect),8),'change':delta}
            for name,rolling_effect in zip(rolling_FEATURE_NAMES,rolling_change,strict=True)]


def rolling_measurement_uncertainty(model, measurements):
    from .contracts import rolling_Fitted
    rolling_variants = tuple(measurements)
    if not rolling_variants:
        return []
    rolling_alternatives = []
    for rolling_probe in rolling_variants:
        rolling_alternatives += [rolling_probe['lower_input'],rolling_probe['upper_input']]
    forecast = model.batch(rolling_alternatives)
    rolling_summary = []
    for rolling_position,rolling_probe in enumerate(rolling_variants):
        low,high = forecast[2*rolling_position:2*rolling_position+2]
        rolling_center = {key:rolling_probe[key] for key in ('field','label','original','low','high','affected','span_movement')}
        rolling_center.update({'forecast_at_low':float(low),'forecast_at_high':float(high),
                       'marginal_difference':float(high-low),'monotonic_here':bool(high>=low)})
        rolling_summary.append(rolling_center)
    return rolling_summary


def rolling_grouped_fit_effects(model, samples):
    from collections import defaultdict
    rolling_observations = rolling_paired(model,[rolling_item for rolling_item in samples if not rolling_item.censored and rolling_item.target is not None])
    rolling_lanes = defaultdict(list)
    for rolling_projection,rolling_point in rolling_observations:
        rolling_lanes[rolling_point.area].append((rolling_projection,rolling_point.target))
    rolling_evidence = []
    for rolling_district,pairs in sorted(rolling_lanes.items()):
        rolling_predictions, rolling_actual = np.asarray(pairs).T
        rolling_evidence.append({'district':rolling_district,'votes':len(pairs),'residual_mean':float(np.mean(rolling_actual-rolling_predictions)),
                         'prediction_min':float(rolling_predictions.min()),'prediction_max':float(rolling_predictions.max()),
                         'overestimate_count':int(np.count_nonzero(rolling_predictions>rolling_actual)),
                         'underestimate_count':int(np.count_nonzero(rolling_predictions<rolling_actual))})
    return rolling_evidence
def rolling_attribution_breakdown(model,signal):
    rolling_measures = sorted(rolling_local_sensitivity(model,signal),key=lambda rolling_item:(-abs(rolling_item['difference']),rolling_item['feature']))
    rolling_total = sum(abs(rolling_item['difference']) for rolling_item in rolling_measures)
    return [{**rolling_score,'share':abs(rolling_score['difference'])/rolling_total if rolling_total else 0.} for rolling_score in rolling_measures]


def rolling_scored_revisions(model,records):
    rolling_features = tuple(records)
    return [{'reference':row.reference,'area':row.area,'estimate':rolling_score,
             'mature':row.target is not None,'censored':row.censored} for rolling_score,row in rolling_paired(model,rolling_features)]

def rolling_low_high_accounts(model, data):
    rolling_result = list(rolling_paired(model,data))
    if not rolling_result:
        return {'smallest':None,'largest':None,'n':0}
    rolling_sorted_results = sorted(rolling_result,key=lambda rolling_item:(rolling_item[0],rolling_item[1].reference))
    rolling_edges = rolling_sorted_results[0], rolling_sorted_results[-1]
    return {'smallest':{'forecast':rolling_edges[0][0],'ref':rolling_edges[0][1].reference},
            'largest':{'forecast':rolling_edges[1][0],'ref':rolling_edges[1][1].reference},'n':len(rolling_result)}
