"""Explicit probability mapping for frozen research estimators, with no fit."""
import math

VERSION='explicit-research-probability-v1'


def probability_output(value,*,input_kind,method='raw_probability',platt=None):
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('Finite scalar model output required')
    def sigmoid(x):
        if x>=0:return 1/(1+math.exp(-x))
        e=math.exp(x);return e/(1+e)
    if input_kind=='logit':raw=sigmoid(value)
    elif input_kind=='probability' and 0<=value<=1:raw=float(value)
    else:raise ValueError('Declare logit or bounded probability, never Ridge return')
    if method not in ('raw_probability','platt'):raise ValueError('Unsupported mapping')
    calibrated=None
    if method=='platt':
        if input_kind!='logit' or not isinstance(platt,(list,tuple)) or len(platt)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in platt):
            raise ValueError('Platt requires explicit logit and two finite retained parameters')
        calibrated=sigmoid(platt[0]+platt[1]*value)
    return dict(raw_probability=raw,calibrated_probability=calibrated,
                probability=raw if method=='raw_probability' else calibrated,
                probability_method=method,mapping_version=VERSION,research_only=True,servable=False)
