import math
import numpy as np
from .contracts import rolling_Calibration


def rolling_stable_probability(logits):
    return np.exp(-np.logaddexp(0.0, -np.asarray(logits, dtype=float)))


def rolling_observed_pairs(pairs):
    return [(forecast, row.target) for forecast, row in pairs if row.target is not None and not row.censored]


def rolling_residual_radius(residuals):
    residuals = sorted(float(abs(rolling_error)) for rolling_error in residuals)
    if not residuals:
        return 0.0
    rolling_rank = min(len(residuals), math.ceil((len(residuals) + 1) * .80))
    return residuals[rolling_rank - 1]


def rolling_calibrate(pairs, classification):
    rolling_known = rolling_observed_pairs(pairs)
    if not rolling_known:
        return rolling_Calibration(0., 1., 1. if classification else 0., 0, 'NO_LABELS', classification)
    rolling_estimated, rolling_measured = np.asarray(rolling_known, dtype=float).T
    if classification and len(set(rolling_measured)) < 2:
        return rolling_Calibration(0., 1., rolling_residual_radius(rolling_estimated-rolling_measured), len(rolling_known), 'SINGLE_CLASS', classification)
    if len(rolling_known) < 8:
        return rolling_Calibration(0., 1., rolling_residual_radius(rolling_estimated-rolling_measured), len(rolling_known), 'LOW_SUPPORT', classification)
    if classification:
        rolling_limited = np.clip(rolling_estimated, 1e-6, 1.-1e-6)
        logits = np.log(rolling_limited / (1-rolling_limited))
        rolling_alternatives = []
        for rolling_temp in (.70, .85, 1., 1.15, 1.4, 1.8):
            rolling_probabilities = rolling_stable_probability(logits / rolling_temp)
            rolling_alternatives.append((float(np.mean((rolling_probabilities-rolling_measured)**2)), abs(rolling_temp-1.), rolling_temp))
        rolling_temperature = min(rolling_alternatives)[2]
        rolling_shaped = rolling_stable_probability(logits / rolling_temperature)
        rolling_spread = float(np.var(rolling_shaped))
        rolling_slope = float(np.clip(np.mean((rolling_shaped-rolling_shaped.mean()) * (rolling_measured-rolling_measured.mean())) / (rolling_spread+.022), .50, 1.35))
        rolling_bias = float((rolling_measured.mean() - rolling_slope * rolling_shaped.mean())*.65)
        # Keep the exported calibrator affine in raw probability and compare on the calibrator window.
        rolling_candidate = np.clip(rolling_bias+rolling_slope*rolling_estimated, 0., 1.)
        if np.mean((rolling_candidate-rolling_measured)**2) >= np.mean((rolling_estimated-rolling_measured)**2):
            rolling_bias, rolling_slope, rolling_candidate = 0., 1., rolling_estimated
        return rolling_Calibration(rolling_bias, rolling_slope, rolling_residual_radius(rolling_candidate-rolling_measured), len(rolling_known), 'AFFINE_VALIDATED', True)
    rolling_bias = float(np.median(rolling_measured-rolling_estimated))
    return rolling_Calibration(rolling_bias, 1., rolling_residual_radius(rolling_measured-rolling_estimated-rolling_bias), len(rolling_known), 'RESIDUAL_VALIDATED', False)
