from statistics import mean, median
from .service import plating_paired


def plating_error_band(model, rows):
    plating_guesses = plating_paired(model,rows)
    plating_errors = sorted(abs(prediction-plating_record.target) for prediction,plating_record in plating_guesses if plating_record.target is not None and not plating_record.censored)
    if not plating_errors:
        return {'count':0,'mean':None,'median':None,'maximum':None}
    return {'count':len(plating_errors),'mean':mean(plating_errors),'median':median(plating_errors),'maximum':plating_errors[-1]}


def plating_stable_slice(model, rows):
    plating_bulk = plating_paired(model,rows)
    plating_worst = max((abs(prediction-model.predict(item.number)) for prediction,item in plating_bulk),default=0.)
    return {'samples':len(plating_bulk),'singleton_delta':plating_worst,'passed':plating_worst<=1e-8}
