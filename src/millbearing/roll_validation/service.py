from collections import defaultdict
from statistics import mean, median
from .calibration import rolling_calibrate, rolling_residual_radius
from .contracts import rolling_Validation


def rolling_benchmark(labels, classification):
    rolling_settled = [rolling_label for rolling_label in labels if rolling_label is not None]
    if not rolling_settled:
        raise ValueError('参考线缺少成熟结果')
    return mean(rolling_settled) if classification else median(rolling_settled)


def rolling_average_precision(points):
    rolling_total = sum(rolling_actual == 1 for _, rolling_actual in points)
    if not rolling_total:
        return None
    rolling_buckets = defaultdict(list)
    for rolling_estimate, rolling_actual in points:
        rolling_buckets[rolling_estimate].append(rolling_actual)
    rolling_considered = rolling_retrieved = 0
    rolling_result = 0.0
    for rolling_score in sorted(rolling_buckets, reverse=True):
        rolling_group = rolling_buckets[rolling_score]
        rolling_hits = int(sum(rolling_group))
        rolling_retrieved += rolling_hits
        rolling_considered += len(rolling_group)
        rolling_result += rolling_hits / rolling_total * rolling_retrieved / rolling_considered
    return rolling_result


def rolling_evaluate(pairs, mapping, baseline, classification):
    rolling_by_area = defaultdict(list)
    for raw, row in pairs:
        if row.target is None or row.censored:
            continue
        rolling_estimate = mapping.apply(raw)
        low, high = mapping.band(raw)
        rolling_by_area[row.area].append((rolling_estimate, row.target, low <= row.target <= high))
    rows = [rolling_record for rolling_group in rolling_by_area.values() for rolling_record in rolling_group]
    rolling_loss = lambda guess, rolling_actual: (guess-rolling_actual)**2 if classification else abs(guess-rolling_actual)
    rolling_strata = tuple({'area': area, 'n': len(records), 'loss': round(mean(rolling_loss(e, y) for e, y, _ in records), 6),
                    'covered': sum(rolling_covered for _, _, rolling_covered in records)} for area, records in sorted(rolling_by_area.items()))
    return rolling_Validation('Brier' if classification else 'MAE',
                      mean(rolling_loss(rolling_estimate, rolling_actual) for rolling_estimate, rolling_actual, _ in rows) if rows else None,
                      mean(rolling_loss(baseline, rolling_actual) for _, rolling_actual, _ in rows) if rows else None,
                      len(rows), sum(y == 1 for _, y, _ in rows) if classification else 0,
                      sum(rolling_overlap for _, _, rolling_overlap in rows),
                      rolling_average_precision([(e,y) for e,y,_ in rows]) if classification else None, rolling_strata)


def rolling_audit_residuals(pairs,calibration):
    from statistics import median
    residuals = [(calibration.apply(rolling_score)-row.target,row.area) for rolling_score,row in pairs
                 if row.target is not None and not row.censored]
    if not residuals:
        return {'median':None,'bias':None,'coverage':None,'bands':[]}
    rolling_buckets = []
    for area in sorted({name for _,name in residuals}):
        rolling_signed = [rolling_error for rolling_error,name in residuals if name==area]
        rolling_inside = sum(abs(rolling_error)<=calibration.radius+1e-12 for rolling_error in rolling_signed)
        rolling_buckets.append({'area':area,'observed':len(rolling_signed),'bias':mean(rolling_signed),
                        'covered':rolling_inside,'overestimate':sum(rolling_error>0 for rolling_error in rolling_signed),
                        'underestimate':sum(rolling_error<0 for rolling_error in rolling_signed)})
    rolling_global_error = [rolling_error for rolling_error,_ in residuals]
    return {'median':median(rolling_global_error),'bias':mean(rolling_global_error),'bands':rolling_buckets,
            'coverage':sum(row['covered'] for row in rolling_buckets)/len(rolling_global_error)}


def rolling_reliability_points(pairs,mapping):
    rolling_effective = [(mapping.apply(rolling_score),row.target) for rolling_score,row in pairs if row.target is not None and not row.censored]
    if not mapping.classification:
        return []
    rolling_bins = [[] for _ in range(5)]
    for rolling_projection,rolling_actual in rolling_effective:
        rolling_bins[min(4,int(rolling_projection*5))].append((rolling_projection,rolling_actual))
    rolling_reliability = []
    for rolling_index,points in enumerate(rolling_bins):
        if points:
            rolling_avg_pred = mean(prediction for prediction,_ in points)
            rolling_rate = mean(rolling_actual for _,rolling_actual in points)
        else:
            rolling_avg_pred = rolling_rate = None
        rolling_reliability.append({'bin':rolling_index,'bounds':[rolling_index/5,(rolling_index+1)/5],'n':len(points),
                            'predicted':rolling_avg_pred,'observed':rolling_rate,
                            'gap':abs(rolling_avg_pred-rolling_rate) if points else None})
    return rolling_reliability
def rolling_choose_operating_threshold(pairs,mapping,missed_cost=3.,false_cost=1.):
    if min(missed_cost,false_cost)<=0:
        raise ValueError('复核成本须为正')
    if not mapping.classification:
        return None
    labels = [(mapping.apply(rolling_score),rolling_point.target) for rolling_score,rolling_point in pairs if not rolling_point.censored and rolling_point.target is not None]
    if len({rolling_label for _,rolling_label in labels})<2:
        return None
    rolling_cases = []
    for rolling_level in (.15,.25,.35,.45,.55,.65,.75,.85):
        rolling_missed = sum(rolling_score<rolling_level and rolling_observed==1 for rolling_score,rolling_observed in labels)
        rolling_unnecessary = sum(rolling_score>=rolling_level and rolling_observed==0 for rolling_score,rolling_observed in labels)
        rolling_cases.append({'threshold':rolling_level,'missed':rolling_missed,'unnecessary':rolling_unnecessary,
                      'dispatch_loss':missed_cost*rolling_missed+false_cost*rolling_unnecessary})
    return {'minimum':min(rolling_cases,key=lambda rolling_item:(rolling_item['dispatch_loss'],rolling_item['missed'],rolling_item['threshold'])),'grid':rolling_cases}
