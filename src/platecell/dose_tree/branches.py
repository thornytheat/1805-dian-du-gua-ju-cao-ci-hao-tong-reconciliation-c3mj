import numpy as np


def plating_fit_tree(x,y,depth,min_leaf):
    if depth<=0 or len(y)<2*min_leaf or np.ptp(y)<1e-8:
        return float(np.mean(y)),0
    plating_best = None
    for plating_column in range(x.shape[1]):
        values = x[:,plating_column]
        for plating_limit in np.unique(np.quantile(values,[.2,.35,.5,.65,.8])):
            plating_left = values<=plating_limit
            if min(plating_left.sum(),(~plating_left).sum()) < min_leaf:
                continue
            a,b = y[plating_left],y[~plating_left]
            plating_impurity = float(((a-a.mean())**2).sum()+((b-b.mean())**2).sum())
            plating_split = (plating_impurity,plating_column,float(plating_limit),plating_left)
            if plating_best is None or plating_split[:3]<plating_best[:3]:
                plating_best = plating_split
    if plating_best is None or plating_best[0]>=np.sum((y-y.mean())**2)*.998:
        return float(y.mean()),0
    _,plating_column,plating_limit,plating_left = plating_best
    a,plating_ac = plating_fit_tree(x[plating_left],y[plating_left],depth-1,min_leaf)
    b,plating_bc = plating_fit_tree(x[~plating_left],y[~plating_left],depth-1,min_leaf)
    return (plating_column,plating_limit,a,b),1+plating_ac+plating_bc


def plating_score_many(root,matrix):
    def plating_score(ticket):
        plating_pointer = root
        while isinstance(plating_pointer,tuple):
            plating_column,plating_limit,plating_left,plating_right = plating_pointer
            plating_pointer = plating_left if ticket[plating_column]<=plating_limit else plating_right
        return plating_pointer
    return np.asarray([plating_score(ticket) for ticket in matrix],dtype=float)
