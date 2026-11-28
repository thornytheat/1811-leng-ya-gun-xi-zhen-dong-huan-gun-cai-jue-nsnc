from statistics import mean, median
from .service import rolling_paired


def rolling_error_band(model, rows):
    rolling_guesses = rolling_paired(model,rows)
    rolling_errors = sorted(abs(prediction-rolling_record.target) for prediction,rolling_record in rolling_guesses if rolling_record.target is not None and not rolling_record.censored)
    if not rolling_errors:
        return {'count':0,'mean':None,'median':None,'maximum':None}
    return {'count':len(rolling_errors),'mean':mean(rolling_errors),'median':median(rolling_errors),'maximum':rolling_errors[-1]}


def rolling_stable_slice(model, rows):
    rolling_bulk = rolling_paired(model,rows)
    rolling_worst = max((abs(prediction-model.predict(rolling_item.number)) for prediction,rolling_item in rolling_bulk),default=0.)
    return {'samples':len(rolling_bulk),'singleton_delta':rolling_worst,'passed':rolling_worst<=1e-8}
