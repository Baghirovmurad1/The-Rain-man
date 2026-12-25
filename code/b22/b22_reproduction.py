#!/usr/bin/env python3
"""B22: сборка движка, сверка раздач и итоговый протокол.

  python b22_reproduction.py --shoe-py ПУТЬ/shoe.py [--freebj БИНАРНИК --cards ФАЙЛ_КАРТ] [--full] --out ../../results

Без --full статистика берётся из results/b22_raw/*.jsonl; с --full прогоны повторяются (около 12 минут на 2 ядрах).
Если --cards не задан, поток карт генерируется с seed=20261223 (бесконечная колода из 6D-состава, 1 млн карт)."""
import argparse, glob, importlib.util, json, os, platform, random, re, subprocess, tempfile, time
H = os.path.dirname(os.path.abspath(__file__))
DASPAIRS = "P2v2:P,P2v3:P,P3v2:P,P3v3:P,P4v5:P,P4v6:P,P6v2:P"
WOO = {  # wizardofodds.com/games/blackjack/variance/, прочитано 2026-12-23: EV, Var, Cov
 "6D S17 DAS LS RSA": (6, 0, 1, 1, 1, -.00281, 1.303, .479), "6D S17 NDAS": (6, 0, 0, 0, 0, -.00573, 1.295, .478), "6D H17 DAS LS RSA": (6, 1, 1, 1, 1, -.00473, 1.312, .487),
 "6D H17 NDAS": (6, 1, 0, 0, 0, -.00787, 1.308, .488), "6D H17 DAS": (6, 1, 1, 0, 0, -.00628, 1.346, .499), "6D H17 NDAS LS": (6, 1, 0, 1, 0, -.00699, 1.272, .475),
 "6D H17 NDAS RSA": (6, 1, 0, 0, 1, -.00717, 1.311, .488), "8D H17 NDAS": (8, 1, 0, 0, 0, -.00812, 1.309, .489), "2D H17 DAS": (2, 1, 1, 0, 0, -.00398, 1.341, .495)}

def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", default=os.path.join(H, "../../results")); p.add_argument("--shoe-py"); p.add_argument("--freebj"); p.add_argument("--cards"); p.add_argument("--full", action="store_true"); p.add_argument("--rounds", type=int, default=120000)
    with tempfile.TemporaryDirectory(prefix="b22-replay-") as tmp:
        reproduce(p.parse_args(), tmp)


def reproduce(a, tmp):
    eng = os.path.join(tmp, "b22_engine")
    subprocess.run(["g++", "-O3", "-march=native", "-std=c++17", "-pthread", os.path.join(H, "b22_engine.cpp"), "-o", eng], check=True)
    raw = os.path.join(a.out, "b22_raw")
    if a.full:
        raw = os.path.join(tmp, "raw"); os.makedirs(raw)
        for f in ("rows", "rows2", "rows3", "rows4"):
            subprocess.run(["bash", os.path.join(H, "scripts", f + ".sh"), os.path.join(raw, f + ".jsonl")],
                           env={**os.environ, "B22_ENGINE": eng}, check=True)
    rows = [json.loads(l) for f in sorted(glob.glob(raw + "/rows*.jsonl")) for l in open(f)]
    cards = a.cards
    if not cards:
        r = random.Random(20261223); cards = os.path.join(tmp, "cards.txt"); open(cards, "w").write("".join(r.choice("A23456789TTTT") for _ in range(1000000)))
    stream = [10 if c == "T" else 1 if c in "A1" else int(c) for c in open(cards).read() if c in "123456789TA"]
    def play(n, **k):          # генератор: по одному раунду на строку, память не растёт
        q = subprocess.Popen([eng, "mode=replay", f"stream={cards}", f"rounds={n}"] + [f"{x}={y}" for x, y in k.items()], stdout=subprocess.PIPE, text=True)
        for l in q.stdout:
            l = l.strip().lstrip("[").rstrip(",")
            if l.endswith("]}]"): l = l[:-1]
            if l and l != "]": yield json.loads(l)
        q.wait()
    def ext(n, o):             # результаты freebj по раундам
        q = subprocess.Popen([a.freebj, "-n", n, "-j", "1", "--no-playAA", "--shoe-file", cards, *o.split(), "-v"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for l in q.stdout:
            z = re.search(r"res = (\S+)", l)
            if z: yield float(z[1])
        q.wait()
    def first(z, j):
        n = 0
        for n, (u, v) in enumerate(zip(z, j)):
            if u != v["net"][0]: return n, v, u
        return n + 1, None, None
    traces = []
    def show(i, x, **k): return dict(round_index_from_zero=i, cards_in_deal_order=x["cards"], decisions=x["events"], net=x["net"], **k)
    # 1) локальный shoe.py, два бокса, карта за картой
    if a.shoe_py:
        s = importlib.util.spec_from_file_location("shoe", a.shoe_py); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); pos = [0]
        def draw(): c = stream[pos[0]]; pos[0] += 1; return c
        j = play(a.rounds, boxes=2, split="seq", dealerall=0, rsa=0); d = None; n = 0
        for i, x in enumerate(j):
            q = pos[0]
            try: r = m.round2(draw)
            except IndexError: break
            if r != x["net"] or stream[q:pos[0]] != x["cards"]: d = show(i, x, other=dict(cards=stream[q:pos[0]], net=r)); break
            n += 1
        traces.append(dict(a="shoe.py базы", b="b22_engine", rules="6D S17 NDAS NRSA, 2 бокса", rounds_equal_before_difference=n, first_difference=d))
    # 2) внешний freebj, один бокс
    if a.freebj:
        for o, k in (("", {}), ("--das", dict(das=1)), ("--h17", dict(h17=1)), ("--h17 --das", dict(h17=1, das=1)), ("--das --lsurr", dict(das=1, ls=1)), ("--h17 --das --lsurr", dict(h17=1, das=1, ls=1))):
            n, v, u = first(ext("1M", o), play(1000000, boxes=1, split="both", dealerall=1, rsa=0, **k))
            traces.append(dict(a="freebj 1.2.2 (91e9294)", b="b22_engine", rules=o or "S17 NDAS", rounds_equal_before_difference=n, first_difference=None if v is None else show(n, v, other=dict(net=u))))
        n, v, u = first(ext("1000", ""), play(1000, boxes=1, split="both", dealerall=1, rsa=1))
        traces.append(dict(a="freebj без пересплита тузов", b="b22_engine с пересплитом тузов", rules="S17 NDAS", rounds_equal_before_difference=n, first_difference=None if v is None else show(n, v, other=dict(net=u))))
    # 3) стратегия NDAS против пар по таблице DAS при правилах NDAS
    d, x, y = next((i, u, v) for i, (u, v) in enumerate(zip(play(50000, boxes=1), play(50000, boxes=1, ov=DASPAIRS))) if u != v)
    traces.append(dict(a="пары NDAS", b="пары по таблице DAS", rules="6D S17 NDAS", rounds_equal_before_difference=d, first_difference=show(d, x, other=dict(decisions=y["events"], cards=y["cards"], net=y["net"]))))
    cmp = []
    for nm, (D, h, das, ls, rsa, *w) in WOO.items():
        for r in rows:
            if (r["decks"], r["h17"], r["das"], r["ls"], r["rsa"]) != (D, h, das, ls, rsa) or r["csm"] or r["enhc"] or r["bj_pays"] != 1.5 or r["max_hands"] != 4 or r["cut_cards"] not in (26, 78, 104): continue
            if r["overrides"] not in ("", DASPAIRS) and D != 2: continue
            cmp.append(dict(woo_row=nm, woo=dict(ev=w[0], var=w[1], cov=w[2]), strategy=r["overrides"] or "WoO 4-8D по правилам", seed=r["seed"], shoes=r["shoes"], rounds=r["rounds"], ev=r["ev_per_box"], se_ev=r["se_ev"], var=r["var_box"], se_var=r["se_var"], cov=r["cov_boxes"], se_cov=r["se_cov"], d_ev=r["ev_per_box"] - w[0], d_var=r["var_box"] - w[1], d_cov=r["cov_boxes"] - w[2], moments_match_to_3_digits=abs(r["var_box"] - w[1]) <= .001 and abs(r["cov_boxes"] - w[2]) <= .001))
    out = dict(question="B22", status="частично: WoO не публикует стратегию, отсечку, порядок карт и журнал раздач", date=time.strftime("%Y-%m-%d"), platform=platform.platform(), gxx=subprocess.run(["g++", "--version"], capture_output=True, text=True).stdout.splitlines()[0],
        local_protocol=dict(engine="code/b22/b22_engine.cpp", rng="xoshiro/seed на пакет, перетасовка Фишера-Йетса", units="начальных ставок на раунд", box_order="карта бокс 1, карта бокс 2, открытая дилера, вторые карты боксов, закрытая дилера", peek=True, burn_card=0, max_hands=4, split_aces_one_card=True, dealer_draws_only_if_live=True, reshuffle="новый шуз, если осталось <= cut_cards", se="jackknife по 100 группам целых шузов"),
        comparison_with_woo=cmp, traces=traces)
    json.dump(out, open(os.path.join(a.out, "b22_protocol.json"), "w"), ensure_ascii=False, indent=1)
    for t in traces: print(t["a"], "|", t["b"], "|", t["rules"], "|", t["rounds_equal_before_difference"], "|", json.dumps(t["first_difference"], ensure_ascii=False))
    for c in cmp: print(c["woo_row"], c["strategy"][:22], "%.5f±%.5f %.4f±%.4f %.4f±%.4f" % (c["ev"], c["se_ev"], c["var"], c["se_var"], c["cov"], c["se_cov"]), c["woo"], c["moments_match_to_3_digits"])
if __name__ == "__main__": main()
