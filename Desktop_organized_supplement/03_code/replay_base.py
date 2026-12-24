#!/usr/bin/env python3
"""Повторяет доступные скрипты базы во временной копии и сравнивает с сохранёнными результатами.
  python replay_base.py ПУТЬ/uploads ../04_results     (исходники только читаются)"""
import csv, json, math, os, re, shutil, subprocess, sys, tempfile, time
if len(sys.argv) != 3:
    print(__doc__); raise SystemExit(2)
U, O = map(os.path.abspath, sys.argv[1:3]); T = tempfile.mkdtemp(); os.makedirs(T + "/code"); os.makedirs(T + "/results"); old = {}
for f in sorted(os.listdir(U)):
    m = re.match(r"0[234]_(?:blackjack_B22|poker_solvers|CAC2_counting)_(.+)", f)
    if not m: continue
    if f.endswith(".py"): shutil.copy(f"{U}/{f}", f"{T}/code/{m[1]}")
    elif f.endswith((".json", ".csv")): old[m[1]] = f"{U}/{f}"
def flat(x, p=""):
    if isinstance(x, dict): return {k: v for a, b in x.items() for k, v in flat(b, f"{p}/{a}").items()}
    if isinstance(x, list): return {k: v for a, b in enumerate(x) for k, v in flat(b, f"{p}/{a}").items()}
    return {p: x}
def load(p): return flat(json.load(open(p)) if p.endswith("json") else list(csv.reader(open(p))))
def num(v):
    try: return float(v)
    except Exception: return None
_TIME_SEGMENTS = {"ms", "time", "time_used", "seconds", "elapsed", "memory", "rss", "peak_rss", "peak_memory", "version", "platform", "wall_seconds", "train_seconds", "setup_s", "train_s", "wall_s"}
def _is_time_key(k):
    # AUDIT P2: точные сегменты пути, а не substring — иначе отфильтровались бы /systems/.../score и /sometimes/sum
    return any(s.lower() in _TIME_SEGMENTS or s.lower().endswith(("_ms", "_seconds")) or s.lower().startswith(("wall", "train")) for s in k.split("/") if s)
rows = []
for n in "blackjack poker river counts pair shoe sensitivity indices risk regress validate".split():
    t = time.time(); r = subprocess.run([sys.executable, "-W", "ignore", f"{T}/code/{n}.py"], cwd=T, capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "OPENBLAS_NUM_THREADS": "1"}, timeout=900)
    e = dict(script=n + ".py", exit=r.returncode, seconds=round(time.time() - t, 1), error=r.stderr.strip().splitlines()[-1] if r.returncode else None, files=[])
    for g in sorted(os.listdir(T + "/results")):
        q = f"{T}/results/{g}"
        if os.path.getmtime(q) < t - .01 or g not in old: continue
        a, b = load(old[g]), load(q); ks = [k for k in a if k in b and not _is_time_key(k)]; d = []
        for k in ks:
            x, y = num(a[k]), num(b[k])
            if x is not None and y is not None: d.append((abs(x - y), k))
            elif a[k] != b[k]: d.append((math.inf, k))
        w = max(d, default=(0, "")); e["files"].append(dict(file=g, compared=len(ks), only_old=len(set(a) - set(b)), only_new=len(set(b) - set(a)), max_abs_diff=str(w[0]) if math.isinf(w[0]) else w[0], where=w[1], n_diff_over_1e_9=sum(x > 1e-9 for x, _ in d)))
    rows.append(e); print(json.dumps(e, ensure_ascii=False), flush=True)
json.dump(dict(date=time.strftime("%Y-%m-%d"), python=sys.version.split()[0], results=rows), open(O + "/replay_base.json", "w"), ensure_ascii=False, indent=1)
