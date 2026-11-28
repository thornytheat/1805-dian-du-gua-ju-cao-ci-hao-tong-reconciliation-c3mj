import numpy as np
from .contracts import plating_FeatureShift


def plating_hist_counts(values, cuts):
    plating_assignments = np.searchsorted(cuts, values, side='right')
    return np.bincount(plating_assignments, minlength=len(cuts)+1)


def plating_fit_breaks(values):
    if not len(values):
        raise ValueError('漂移参考窗为空')
    source = np.asarray(values, dtype=float)
    raw = np.quantile(source, [.10,.25,.5,.75,.90])
    if np.ptp(source)<1e-9:
        plating_center = float(source[0])
        return (plating_center-max(1e-8, abs(plating_center)*1e-7), plating_center+max(1e-8, abs(plating_center)*1e-7))
    return tuple(float(plating_bound) for plating_bound in np.unique(raw) if source.min() < plating_bound < source.max())


def plating_stabilized_distribution(counts):
    plating_padded = np.asarray(counts, dtype=float) + .5
    return plating_padded / plating_padded.sum()


def plating_psi(reference_counts, live_counts):
    if not sum(live_counts):
        return 0.0
    plating_ref = plating_stabilized_distribution(reference_counts)
    plating_new = plating_stabilized_distribution(live_counts)
    return float(np.sum((plating_new-plating_ref)*np.log(plating_new/plating_ref)))


def plating_column_shift(name, train, live):
    cuts = plating_fit_breaks(train)
    plating_old = plating_hist_counts(train, cuts)
    plating_new = plating_hist_counts(live, cuts)
    return plating_FeatureShift(name, plating_psi(plating_old,plating_new), len(train), len(live),
                        tuple(int(v) for v in plating_old), tuple(int(v) for v in plating_new), cuts)
