import numpy as np
from .branches import plating_fit_tree, plating_score_many


def train(x,y,censored):
    root, plating_splits = plating_fit_tree(x,y,depth=5,min_leaf=8)
    return lambda matrix: plating_score_many(root,matrix), {'branches':plating_splits,'max_depth':5,'minimum_leaf_size':8}
