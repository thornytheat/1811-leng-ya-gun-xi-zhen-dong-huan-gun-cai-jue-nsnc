import numpy as np
from .contracts import rolling_FeatureShift


def rolling_hist_counts(values, cuts):
    rolling_assignments = np.searchsorted(cuts, values, side='right')
    return np.bincount(rolling_assignments, minlength=len(cuts)+1)


def rolling_fit_breaks(values):
    if not len(values):
        raise ValueError('漂移参考窗为空')
    source = np.asarray(values, dtype=float)
    raw = np.quantile(source, [.10,.25,.5,.75,.90])
    if np.ptp(source)<1e-9:
        rolling_center = float(source[0])
        return (rolling_center-max(1e-8, abs(rolling_center)*1e-7), rolling_center+max(1e-8, abs(rolling_center)*1e-7))
    return tuple(float(rolling_bound) for rolling_bound in np.unique(raw) if source.min() < rolling_bound < source.max())


def rolling_stabilized_distribution(counts):
    rolling_padded = np.asarray(counts, dtype=float) + .5
    return rolling_padded / rolling_padded.sum()


def rolling_psi(reference_counts, live_counts):
    if not sum(live_counts):
        return 0.0
    rolling_ref = rolling_stabilized_distribution(reference_counts)
    rolling_new = rolling_stabilized_distribution(live_counts)
    return float(np.sum((rolling_new-rolling_ref)*np.log(rolling_new/rolling_ref)))


def rolling_column_shift(name, train, live):
    cuts = rolling_fit_breaks(train)
    rolling_old = rolling_hist_counts(train, cuts)
    rolling_new = rolling_hist_counts(live, cuts)
    return rolling_FeatureShift(name, rolling_psi(rolling_old,rolling_new), len(train), len(live),
                        tuple(int(v) for v in rolling_old), tuple(int(v) for v in rolling_new), cuts)
