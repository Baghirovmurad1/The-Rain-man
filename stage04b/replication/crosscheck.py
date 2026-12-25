#!/usr/bin/env python3
"""B15: SCORE только за счёт размера ставки (игра всегда по базовой стратегии) по выгрузкам b22_engine mode=count.
  python counting_score.py ../../results/b22_raw ../../results
SCORE = 1e6*(E/SD)^2 на раунд (100 раундов, банк 10 000, условие DI^2). Лестница ставок непрерывная, 1..S, строится на
обучающей половине пакетов и оценивается на другой (две перекрёстные половины). Все системы видят одни и те же шузы."""
import json, glob, csv, math
import numpy as np
TAGS = {"Hi-Lo": "-1,1,1,1,1,1,0,0,0,-1", "KO/REKO tags": "-1,1,1,1,1,1,1,0,0,-1", "Zen": "-1,1,1,2,2,2,1,0,0,-2", "Wong Halves": "-1,.5,1,1,1.5,1,.5,0,-.5,-1", "Hi-Opt II (no side count)": "0,1,1,2,2,1,1,0,0,-2", "Hi-Opt I (no side count)": "0,0,1,1,1,1,0,0,0,-1"}
L = 121
def arr(d):
    K, M = len(d["data"]), len(d["systems"]); a = np.zeros((K, M, L, 3))
    for k in range(K):
        for m in range(M):
            for b, n, s, q in d["data"][k][m]: a[k, m, int(b) + 60] = n, s, q
    return a
def smooth(n, s):   # изотонная регрессия среднего по счёту: шумные крайние корзины не дают ложного края
    idx = np.where(n > 0)[0]; bl = []
    for i in idx:
        bl.append([s[i], n[i], [i]])
        while len(bl) > 1 and bl[-2][0] / bl[-2][1] > bl[-1][0] / bl[-1][1]: x = bl.pop(); bl[-1][0] += x[0]; bl[-1][1] += x[1]; bl[-1][2] += x[2]
    mu = np.full(L, np.nan)
    for S, N, I in bl: mu[I] = S / N
    lo, hi = idx[0], idx[-1]; mu[:lo] = mu[lo]; mu[hi + 1:] = mu[hi]
    for i in range(L):
        if np.isnan(mu[i]): mu[i] = mu[i - 1]
    return mu
def ramp(t, S, wong=False):
    n, s, q = t.T; mu = smooth(n, s); v = q.sum() / n.sum(); best = None; lo = 0 if wong else 1
    for c in np.geomspace(1e-4, .2, 160):
        b = np.clip(mu / v / c, lo, S); b[mu <= 0] = lo
        if wong: b = np.where(mu > 0, np.clip(mu / v / c, 1, S), 0)
        e, w = (n * b * mu).sum(), (n * b * b * v).sum()
        if e > 0 and (best is None or e / math.sqrt(w) > best[0]): best = (e / math.sqrt(w), b)
    return best[1] if best else np.ones(L)
def ev(t, b):
    n, s, q = t.T; N = n.sum(); m = (b * s).sum() / N; v = (b * b * q).sum() / N - m * m; return m, v, (b * n).sum() / N
def score(m, v): return 1e6 * m * m / v * (1 if m > 0 else -1)

ref=list(csv.DictReader(open('B15_check.csv')))
err=[]
for f in sorted(glob.glob('cnt_*.json')):
    data=json.load(open(f)); arr0=arr(data)
    for cap,skip in [(8,False),(12,False),(16,False),(12,True)]:
        def solve(a,idx):
            flags=np.arange(len(a))
            halves=[a[(flags!=idx)&(flags%2==i)].sum(0) for i in (0,1)]
            pol=[ramp(t,cap,skip) for t in halves]
            m=v=n=0.
            for i in (0,1):
                w=halves[i][:,0].sum();mu,var,_=ev(halves[i],pol[1-i])
                m+=w*mu;v+=w*(var+mu**2);n+=w
            return score(m/n,v/n-(m/n)**2)
        dif=np.array([solve(arr0[:,3],idx)-solve(arr0[:,0],idx) for idx in range(40)])
        err.append(abs(float(ref[len(err)]['se_refitted'])-math.sqrt(39/40*((dif-dif.mean())**2).sum())))
print('SE refit crosscheck max error:',max(err))

assert len(err)==20 and max(err)<1e-9
