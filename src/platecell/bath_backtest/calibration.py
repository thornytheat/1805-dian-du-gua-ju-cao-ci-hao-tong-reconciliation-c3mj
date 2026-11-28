import math
import numpy as np
from .contracts import plating_Calibration


def plating_stable_probability(logits):
    return np.exp(-np.logaddexp(0.0, -np.asarray(logits, dtype=float)))


def plating_observed_pairs(pairs):
    return [(forecast, row.target) for forecast, row in pairs if row.target is not None and not row.censored]


def plating_residual_radius(residuals):
    residuals = sorted(float(abs(plating_error)) for plating_error in residuals)
    if not residuals:
        return 0.0
    plating_rank = min(len(residuals), math.ceil((len(residuals) + 1) * .80))
    return residuals[plating_rank - 1]


def plating_calibrate(pairs, classification):
    plating_known = plating_observed_pairs(pairs)
    if not plating_known:
        return plating_Calibration(0., 1., 1. if classification else 0., 0, 'NO_LABELS', classification)
    plating_estimated, plating_measured = np.asarray(plating_known, dtype=float).T
    if classification and len(set(plating_measured)) < 2:
        return plating_Calibration(0., 1., plating_residual_radius(plating_estimated-plating_measured), len(plating_known), 'SINGLE_CLASS', classification)
    if len(plating_known) < 8:
        return plating_Calibration(0., 1., plating_residual_radius(plating_estimated-plating_measured), len(plating_known), 'LOW_SUPPORT', classification)
    if classification:
        plating_limited = np.clip(plating_estimated, 1e-6, 1.-1e-6)
        logits = np.log(plating_limited / (1-plating_limited))
        plating_alternatives = []
        for plating_temp in (.70, .85, 1., 1.15, 1.4, 1.8):
            plating_probabilities = plating_stable_probability(logits / plating_temp)
            plating_alternatives.append((float(np.mean((plating_probabilities-plating_measured)**2)), abs(plating_temp-1.), plating_temp))
        plating_temperature = min(plating_alternatives)[2]
        plating_shaped = plating_stable_probability(logits / plating_temperature)
        plating_spread = float(np.var(plating_shaped))
        plating_slope = float(np.clip(np.mean((plating_shaped-plating_shaped.mean()) * (plating_measured-plating_measured.mean())) / (plating_spread+.022), .50, 1.35))
        plating_bias = float((plating_measured.mean() - plating_slope * plating_shaped.mean())*.65)
        # Keep the exported calibrator affine in raw probability and compare on the calibrator window.
        plating_candidate = np.clip(plating_bias+plating_slope*plating_estimated, 0., 1.)
        if np.mean((plating_candidate-plating_measured)**2) >= np.mean((plating_estimated-plating_measured)**2):
            plating_bias, plating_slope, plating_candidate = 0., 1., plating_estimated
        return plating_Calibration(plating_bias, plating_slope, plating_residual_radius(plating_candidate-plating_measured), len(plating_known), 'AFFINE_VALIDATED', True)
    plating_bias = float(np.median(plating_measured-plating_estimated))
    return plating_Calibration(plating_bias, 1., plating_residual_radius(plating_measured-plating_estimated-plating_bias), len(plating_known), 'RESIDUAL_VALIDATED', False)
