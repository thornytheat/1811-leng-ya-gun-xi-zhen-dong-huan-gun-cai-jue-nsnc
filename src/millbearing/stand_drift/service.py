from collections import Counter
from .contracts import rolling_ShiftReport
from .buckets import rolling_column_shift, rolling_fit_breaks, rolling_hist_counts, rolling_psi
from ..strip_features.service import rolling_FEATURE_NAMES, rolling_support_check
from ..profile import rolling_AREA_NAMES


def rolling_watch(reference, present, geometry):
    rolling_known = {row.area for row in reference}
    rolling_outside = Counter(row.area for row in present if not rolling_support_check(row, geometry, rolling_known).accepted)
    rolling_old_areas = Counter(row.area for row in reference)
    rolling_new_areas = Counter(row.area for row in present)
    rolling_buckets = [rolling_column_shift(name, [r.number[i] for r in reference], [r.number[i] for r in present])
               for i, name in enumerate(rolling_FEATURE_NAMES)]
    rolling_risk = sum(rolling_outside.values())
    rolling_areas = tuple({'area': name, 'training': rolling_old_areas[name], 'current': rolling_new_areas[name], 'outside': rolling_outside[name],
                   'share_delta': round(rolling_new_areas[name]/max(1,len(present))-rolling_old_areas[name]/max(1,len(reference)), 5)}
                  for name in rolling_AREA_NAMES)
    rolling_maximum = max(rolling_entry.divergence for rolling_entry in rolling_buckets)
    if not present:
        rolling_level = 'EMPTY'
    elif rolling_risk/len(present) > .25:
        rolling_level = 'HIGH_OOD'
    elif rolling_maximum >= .25:
        rolling_level = 'WATCH_SHIFT'
    else:
        rolling_level = 'STABLE'
    return rolling_ShiftReport(tuple(sorted(rolling_buckets,key=lambda row: (-row.divergence, row.column))), rolling_areas, rolling_level, len(present), rolling_risk)


def rolling_largest_contributors(report, take=3):
    if take < 1:
        raise ValueError('至少保留一列漂移证据')
    return tuple(rolling_feature.public() for rolling_feature in report.features[:take])


def rolling_conditional_population(report, reference, present):
    # A global mix change can hide a stable process in each work area.
    rolling_evidence = []
    for area in rolling_AREA_NAMES:
        rolling_previous = tuple(row for row in reference if row.area==area)
        current = tuple(row for row in present if row.area==area)
        if not rolling_previous or not current:
            rolling_evidence.append({'area':area,'state':'NO_PAIR','source':len(rolling_previous),'present':len(current),'variables':[]})
            continue
        rolling_components = []
        for rolling_column, name in enumerate(rolling_FEATURE_NAMES):
            source = [row.number[rolling_column] for row in rolling_previous]
            rolling_delivered = [row.number[rolling_column] for row in current]
            rolling_candidate = rolling_column_shift(name,source,rolling_delivered)
            rolling_overall = next(rolling_item for rolling_item in report.features if rolling_item.column==rolling_candidate.column)
            rolling_components.append({'feature':name,'conditional_psi':rolling_candidate.divergence,
                               'global_psi':rolling_overall.divergence,'excess':rolling_candidate.divergence-rolling_overall.divergence})
        rolling_evidence.append({'area':area,'state':'LOW_COUNTS' if min(len(rolling_previous),len(current))<8 else 'COMPARABLE',
                         'source':len(rolling_previous),'present':len(current),
                         'variables':sorted(rolling_components,key=lambda rolling_item:(-rolling_item['conditional_psi'],rolling_item['feature']))})
    return rolling_evidence


def rolling_isolate_mix(reference,present):
    rolling_source_areas = Counter(rolling_item.area for rolling_item in reference)
    rolling_current_areas = Counter(rolling_item.area for rolling_item in present)
    if not rolling_source_areas or not rolling_current_areas:
        return {'balance':0.,'focus':None,'rows':[]}
    rolling_n_old,rolling_n_new = sum(rolling_source_areas.values()),sum(rolling_current_areas.values())
    rolling_entries = []
    for area in rolling_AREA_NAMES:
        rolling_previous = rolling_source_areas[area]/rolling_n_old
        current = rolling_current_areas[area]/rolling_n_new
        rolling_entries.append({'area':area,'before':rolling_previous,'now':current,'distance':abs(current-rolling_previous)})
    rolling_dominant = max(rolling_entries,key=lambda rolling_item:(rolling_item['distance'],rolling_item['area']))
    return {'balance':sum(rolling_item['distance'] for rolling_item in rolling_entries)/2,'focus':rolling_dominant['area'],'rows':rolling_entries}


def rolling_window_feedback(area, baseline, current, threshold=.25):
    from math import isfinite
    if threshold<=0 or not isfinite(threshold):
        raise ValueError('漂移报警线须为正有限值')
    baseline = [row for row in baseline if row.area==area]
    current = [row for row in current if row.area==area]
    if not baseline or not current:
        return []
    rolling_identified = []
    for rolling_column, name in enumerate(rolling_FEATURE_NAMES):
        rolling_score = rolling_column_shift(name,[row.number[rolling_column] for row in baseline],[row.number[rolling_column] for row in current])
        if rolling_score.divergence>=threshold:
            rolling_identified.append(rolling_score.public())
    return sorted(rolling_identified,key=lambda rolling_item:(-rolling_item['psi'],rolling_item['feature']))
def rolling_paired_historical_reasons(present,geometry,reference):
    rolling_known = {rolling_record.area for rolling_record in reference}
    rolling_suspect = [rolling_support_check(rolling_record,geometry,rolling_known) for rolling_record in present]
    counts = Counter(code for rolling_finding in rolling_suspect for code in rolling_finding.reasons)
    return {'items':len(rolling_suspect),'review':sum(not rolling_finding.accepted for rolling_finding in rolling_suspect),
            'reasons':dict(counts),'furthest':max((rolling_item.novelty for rolling_item in rolling_suspect),default=0.)}

def rolling_observable_shift_alerts(present, reference, geometry):
    current = tuple(present)
    rolling_training = tuple(reference)
    rolling_changes = rolling_watch(rolling_training,current,geometry)
    return [{'area':area,'alerts':rolling_window_feedback(area,rolling_training,current)} for area in rolling_AREA_NAMES
            if any(rolling_part['area']==area and rolling_part['current']>=3 for rolling_part in rolling_changes.areas)]
