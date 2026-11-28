import numpy as np


def train(x,y,censored):
    rolling_means = []
    rolling_deviations = []
    rolling_priors = []
    for rolling_label in (0,1):
        rolling_cohort = x[y==rolling_label]
        rolling_centroid = (rolling_cohort.sum(axis=0)+2*x.mean(axis=0))/(len(rolling_cohort)+2)
        rolling_means.append(rolling_centroid)
        rolling_deviations.append(rolling_cohort-rolling_centroid)
        rolling_priors.append((len(rolling_cohort)+1)/(len(x)+2))
    rolling_residual = np.concatenate(rolling_deviations)
    rolling_cov = rolling_residual.T@rolling_residual/max(1,len(rolling_residual)-2)
    rolling_gram = rolling_cov*.83 + np.diag(np.maximum(np.diag(rolling_cov),.012))*.17+np.eye(x.shape[1])*.014
    rolling_weights = np.linalg.solve(rolling_gram,rolling_means[1]-rolling_means[0])
    rolling_intercept = float(-.5*(rolling_means[0]+rolling_means[1])@rolling_weights+np.log(rolling_priors[1]/rolling_priors[0]))
    return lambda matrix: np.exp(-np.logaddexp(0.,-(rolling_intercept+matrix@rolling_weights))), {
        'within_cluster_condition': float(np.linalg.cond(rolling_gram)), 'priors':rolling_priors,'discriminant_weights':rolling_weights.tolist()}
