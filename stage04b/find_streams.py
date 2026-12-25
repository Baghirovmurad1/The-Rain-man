"""Search short card streams that realise specific blackjack situations in a
given arm. Used to build deterministic settlement fixtures whose expectations
are hand-checked in the report."""
import itertools, sys, random
sys.path.insert(0,'.')
import reference as R

def run(stream, arm, boxes=1, **kw):
    cfg=dict(R.CFG_DEFAULTS); cfg['arm']=arm; R.apply_arm(cfg); cfg['boxes']=boxes
    for k,v in kw.items():
        if k in R.CFG_DEFAULTS: cfg[k]=v
    try:
        return R.run_stream(stream,cfg,R.american_policy(cfg['h17'],cfg['das']))
    except Exception:
        return None

def search(pred, arm, boxes=1, length=9, tries=400000, seed=11, **kw):
    rnd=random.Random(seed); alphabet="A23456789TTTTT"
    for _ in range(tries):
        s="".join(rnd.choice(alphabet) for _ in range(length))
        o=run(s,arm,boxes,**kw)
        if o and pred(o): return s,o
    return None,None
