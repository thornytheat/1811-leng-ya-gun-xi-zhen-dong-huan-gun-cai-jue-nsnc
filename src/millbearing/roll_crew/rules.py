from math import ceil, isfinite
from .contracts import rolling_Candidate
from ..strip_features.service import rolling_feature_facts, rolling_scaled_inputs


def rolling_demand_and_limits(readings, prediction, band):
    rolling_rms_band, rolling_oil_heat, rolling_strip_speed, rolling_run_hours = rolling_scaled_inputs(readings)
    rolling_expected_millbearing = prediction
    rolling_requested_millbearing = 8+10*rolling_run_hours+4*rolling_oil_heat
    rolling_deadline_millbearing = ceil(29+36*rolling_rms_band+19*rolling_oil_heat)
    rolling_cutoff_millbearing = 0.32 + .06 * rolling_strip_speed
    rolling_priority_millbearing = rolling_expected_millbearing + .6 * band[0] + .05*rolling_rms_band

    rolling_reasons = []
    if rolling_run_hours>.82 and rolling_rms_band>.71:
        rolling_reasons.append('ROLL_ID_GAP')
    if rolling_rms_band>.81 and rolling_oil_heat>.78:
        rolling_reasons.append('SUPERVISOR_RELEASE')
    if rolling_oil_heat>.91 and rolling_strip_speed<.18:
        rolling_reasons.append('OIL_SENSOR_RECHECK')

    return (rolling_requested_millbearing, rolling_deadline_millbearing, rolling_cutoff_millbearing,
            rolling_priority_millbearing, tuple(rolling_reasons))


def rolling_judge(ticket, signal, mapping, support, model):
    raw = model.predict(signal.number)
    prediction = mapping.apply(raw)
    band = mapping.band(raw)
    if not isfinite(prediction):
        raise ValueError('预测应为有限值')
    request, rolling_deadline, threshold, rolling_priority, rolling_errors = rolling_demand_and_limits(ticket.readings, prediction, band)
    rolling_reasons = rolling_errors + support.reasons
    if mapping.status in {'NO_LABELS', 'SINGLE_CLASS', 'LOW_SUPPORT'}:
        rolling_reasons += ('CALIBRATION_REVIEW',)
    return rolling_Candidate(ticket.reference, ticket.area, round(prediction,6), tuple(round(v,6) for v in band),
                     max(1,ceil(request)), round(rolling_priority,8), rolling_reasons, threshold,
                     tuple(rolling_feature_facts(ticket.readings)), rolling_deadline, ticket.revision)
