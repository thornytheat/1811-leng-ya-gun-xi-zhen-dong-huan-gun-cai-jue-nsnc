import numpy as np
from .contracts import rolling_Scaling, rolling_Support
from .derivations import rolling_FEATURE_NAMES, rolling_feature_facts, rolling_signal_row, rolling_scaled_inputs
from ..profile import rolling_AREA_NAMES


def rolling_as_matrix(rows):
    matrix = np.asarray([row.number for row in rows], dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] != len(rolling_FEATURE_NAMES):
        raise ValueError('需要非空且列宽一致的特征矩阵')
    if not np.isfinite(matrix).all():
        raise ValueError('报告含非有限特征')
    return matrix


def rolling_learn_geometry(rows):
    matrix = rolling_as_matrix(rows)
    rolling_center = np.median(matrix, axis=0)
    rolling_quantiles = np.quantile(matrix, [.15, .85], axis=0)
    rolling_width = rolling_quantiles[1] - rolling_quantiles[0]
    rolling_degenerate = rolling_width <= 1e-9
    return rolling_Scaling(tuple(rolling_center), tuple(np.where(rolling_degenerate, 1., rolling_width)),
                   tuple(name for name, rolling_closed in zip(rolling_FEATURE_NAMES, rolling_degenerate, strict=True) if rolling_closed), len(matrix))


def rolling_to_standard(matrix, geometry):
    return (np.asarray(matrix, dtype=np.float64) - geometry.centers) / geometry.scales


def rolling_support_check(row, geometry, seen_areas):
    rolling_standard = rolling_to_standard(row.number, geometry)
    rolling_raw_positions = rolling_scaled_inputs(row.source_values)
    rolling_reasons = []
    rolling_novel = [rolling_FEATURE_NAMES[i] for i, rolling_position in enumerate(rolling_raw_positions) if not -.18 <= rolling_position <= 1.18]
    if rolling_novel:
        rolling_reasons.append('OUTSIDE_READING_ENVELOPE')
    if row.area not in seen_areas:
        rolling_reasons.append('AREA_WITHOUT_HISTORY')
    rolling_columns = tuple(rolling_FEATURE_NAMES[i] for i in np.argsort(-np.abs(rolling_standard), kind='stable')[:3])
    rolling_distance = float(np.max(np.abs(rolling_standard)))
    if rolling_distance > 4.2:
        rolling_reasons.append('OUTSIDE_TRAINING_SUPPORT')
    return rolling_Support(rolling_distance, tuple(rolling_reasons), tuple(rolling_novel) or rolling_columns)


def rolling_per_area(rows):
    rows = tuple(rows)
    return {name: sum(row.area == name for row in rows) for name in rolling_AREA_NAMES}


def rolling_perturbation_paths(ticket, geometry):
    from dataclasses import replace
    from ..profile import rolling_FIELDS
    rolling_origin = rolling_signal_row(ticket)
    raw = rolling_origin.source_values
    rolling_positive = []
    rolling_negative = []
    for rolling_position, (field,rolling_label,rolling_lower,rolling_upper) in enumerate(rolling_FIELDS):
        rolling_span = float(rolling_upper)-float(rolling_lower)
        rolling_step = max(.01, rolling_span*.04)
        rolling_measure = raw[rolling_position]
        rolling_upper_perturbation = list(raw)
        rolling_lower_perturbation = list(raw)
        rolling_upper_perturbation[rolling_position] = rolling_measure + rolling_step
        rolling_lower_perturbation[rolling_position] = max(0.,rolling_measure-rolling_step)
        rolling_up = rolling_signal_row(replace(ticket,readings=tuple(rolling_upper_perturbation)))
        rolling_down = rolling_signal_row(replace(ticket,readings=tuple(rolling_lower_perturbation)))
        rolling_positive.append((field,rolling_label,rolling_measure,rolling_upper_perturbation[rolling_position],rolling_up))
        rolling_negative.append((field,rolling_label,rolling_measure,rolling_lower_perturbation[rolling_position],rolling_down))
    rolling_findings = []
    baseline = rolling_to_standard(rolling_origin.number,geometry)
    for rolling_up,rolling_down in zip(rolling_positive,rolling_negative,strict=True):
        rolling_high_delta = rolling_to_standard(rolling_up[-1].number,geometry)-baseline
        rolling_low_delta = rolling_to_standard(rolling_down[-1].number,geometry)-baseline
        rolling_fields = tuple(rolling_FEATURE_NAMES[rolling_slot] for rolling_slot,value in enumerate(rolling_high_delta) if abs(value)>1e-8)
        rolling_findings.append({'field':rolling_up[0],'label':rolling_up[1],'original':rolling_up[2],'low':rolling_down[3],'high':rolling_up[3],
                         'lower_input':rolling_down[-1].number,'upper_input':rolling_up[-1].number,'affected':rolling_fields,
                         'span_movement':float(np.linalg.norm(rolling_high_delta-rolling_low_delta))})
    return rolling_findings


def rolling_feature_quality(rows,geometry):
    samples = tuple(rows)
    matrix = rolling_to_standard(rolling_as_matrix(samples),geometry)
    rolling_violations = []
    for rolling_slot, name in enumerate(rolling_FEATURE_NAMES):
        rolling_column = matrix[:,rolling_slot]
        rolling_center = float(np.median(rolling_column))
        rolling_deviations = np.abs(rolling_column-rolling_center)
        rolling_violations.append({'feature':name,'max_robust_distance':float(np.max(rolling_deviations)),
                           'beyond_training_width':int(np.count_nonzero(rolling_deviations>1.)),
                           'same_center':int(np.count_nonzero(rolling_deviations<1e-6))})
    return rolling_violations
def rolling_summarize_feature_flags(rows, geometry, observed_areas):
    items = [rolling_support_check(row,geometry,observed_areas) for row in rows]
    rolling_counters = {}
    for rolling_item in items:
        for rolling_column in rolling_item.contributing:
            if rolling_item.reasons:
                rolling_counters[rolling_column] = rolling_counters.get(rolling_column,0) + 1
    return {'review_columns':rolling_counters,'observed':len(items),'accepted':sum(rolling_item.accepted for rolling_item in items),
            'out_of_support':sum(not rolling_item.accepted for rolling_item in items)}
