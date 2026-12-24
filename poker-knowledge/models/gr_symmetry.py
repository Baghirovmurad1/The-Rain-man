"""PS21. Diagnostic of the per-stack criterion in §2.4 and an equivariant predictor.

Uses exactly the original fit, symmetrises predictions over all six player
labellings. The extra N=120 grid is held out from both fitting and diagnosis.
"""
import json
import sys
from pathlib import Path
import numpy as np
import gambler_ruin_sparse as gr

TOL = 1e-12


def predict(coef, caps):
    sums = {o:0. for o in gr.ORDERS}
    for p in gr.ORDERS:
        local = gr.predict_adjusted(coef, tuple(caps[i] for i in p))
        for o, value in local.items():
            sums[tuple(p[i] for i in o)] += value/6
    return sums


def audit(coef, n):
    states, sol = gr.solve_all_starts(n)
    caps_used, rows = [], []
    for cap, actual in zip(states, sol, strict=True):
        if n==60 and (7*cap[0]+13*cap[1])%5:
            continue
        estimates = [gr.icm_orders(cap), gr.predict_adjusted(coef, cap), predict(coef, cap)]
        rows.append([[abs(v-p[o]) for v,o in zip(actual, gr.ORDERS)] for p in estimates])
        caps_used.append(cap)
    errors = np.array(rows)
    report = dict(total=n, triples=len(rows), order_count=len(rows)*6)
    for i,key in enumerate(('icm','original','symmetric')):
        e = errors[:, i]
        change = e.max(axis=1)-errors[:,0].max(axis=1)
        worst = int(change.argmax())
        report[key] = dict(max_error=float(e.max()), rmse=float(np.sqrt((e*e).mean())),
                           worse_triples=int((change>TOL).sum()),
                           worse_orders=int((e>errors[:,0]+TOL).sum()),
                           largest_increase=float(change[worst]) if change[worst]>TOL else 0.,
                           example=list(caps_used[worst]) if change[worst]>TOL else None)
    return report


def run():
    coef = gr.fit_regression(*gr.solve_all_starts(60),60)
    return dict(training=60, degree=6, tolerance=TOL, units='absolute probability error',
                grids=[audit(coef,n) for n in (60,90,120)])


if __name__=='__main__':
    Path(sys.argv[1]).write_text(json.dumps(run(), indent=2)+'\n', encoding='utf8')
