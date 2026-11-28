from dataclasses import replace
from itertools import product
from math import isfinite

from .contracts import (
    rolling_CornerAudit,
    rolling_UncertaintyProfile,
    rolling_FIELD_KEYS,
    rolling_ZERO_UNCERTAINTY,
)
from ..strip_features.derivations import rolling_signal_row
from ..strip_features.service import rolling_support_check, rolling_as_matrix

# 角点全部跌出模型适用范围时，单据不允许凭模型直接排程。
rolling_ALL_CORNERS_OUT_OF_SCOPE = 'UNCERTAINTY_OUT_OF_SCOPE'


def rolling_coerce_profile(value):
    if value is None:
        return rolling_ZERO_UNCERTAINTY
    if isinstance(value, rolling_UncertaintyProfile):
        return value
    if isinstance(value, dict):
        unknown = [key for key in value if key not in rolling_FIELD_KEYS]
        if unknown:
            raise ValueError('未知误差范围读数项: ' + ','.join(unknown))
        return rolling_UncertaintyProfile(tuple(float(value.get(key, 0.0)) for key in rolling_FIELD_KEYS))
    if isinstance(value, (list, tuple)) and len(value) == 4:
        return rolling_UncertaintyProfile(tuple(float(item) for item in value))
    raise ValueError('误差范围格式无法识别')


def rolling_corner_readings(readings, profile, directions):
    """按 ±误差半宽同时偏移多项读数，物理量不允许为负。"""
    shifted = []
    clamped = []
    for value, margin, direction in zip(readings, profile.margins, directions, strict=True):
        candidate = value + direction * margin
        bounded = max(0.0, candidate)
        shifted.append(bounded)
        # 被零界截断的角点已偏离录入的误差几何，不能当作模型适用范围内的证据。
        clamped.append(bounded != candidate)
    return tuple(shifted), tuple(clamped)


def rolling_audit_ticket(ticket, model, calibration, geometry, seen_areas, profile=rolling_ZERO_UNCERTAINTY):
    """枚举一张单据的全部 2^4 个角点并逐项核对模型适用范围。"""
    profile = rolling_coerce_profile(profile)
    directions = tuple(product((-1.0, 1.0), repeat=4))
    corner_rows = []
    corner_signals = []
    for directions_case in directions:
        shifted, clamped = rolling_corner_readings(ticket.readings, profile, directions_case)
        signal = rolling_signal_row(replace(ticket, readings=shifted))
        corner_signals.append(signal)
        corner_rows.append({'directions': directions_case, 'readings': tuple(round(v, 6) for v in shifted),
                            'clamped': clamped, 'signal': signal})
    raw_forecasts = model.batch(rolling_as_matrix(corner_signals))
    corners = []
    supported_indexes = []
    for index, (entry, raw) in enumerate(zip(corner_rows, raw_forecasts, strict=True)):
        probability = calibration.apply(float(raw))
        support = rolling_support_check(entry['signal'], geometry, seen_areas)
        in_support = support.accepted and not any(entry['clamped'])
        record = {'corner': index,
                  'directions': tuple(int(step) for step in entry['directions']),
                  'readings': entry['readings'],
                  'clamped': entry['clamped'],
                  'raw_forecast': round(float(raw), 6),
                  'probability': round(float(probability), 6),
                  'in_support': in_support,
                  'support_reasons': support.reasons,
                  'contributing': support.contributing}
        corners.append(record)
        if in_support and isfinite(probability):
            supported_indexes.append(index)
    reasons = ()
    if not supported_indexes:
        reasons = (rolling_ALL_CORNERS_OUT_OF_SCOPE,)
        robust_risk = 0.0
    else:
        robust_risk = min(corners[index]['probability'] for index in supported_indexes)
    return rolling_CornerAudit(ticket.reference, profile, tuple(corners), tuple(supported_indexes),
                        round(float(robust_risk), 6), reasons)


def rolling_audit_batch(tickets, model, calibration, geometry, seen_areas, profile=rolling_ZERO_UNCERTAINTY):
    profile = rolling_coerce_profile(profile)
    return tuple(rolling_audit_ticket(ticket, model, calibration, geometry, seen_areas, profile)
                 for ticket in tickets)
