#!/usr/bin/env python3
"""04_results/blackjack_rules_matrix.csv из b22_raw/rows4.jsonl, card_counting_comparison.csv и чисел WoO:  python blackjack_matrix.py ../04_results"""
import csv, json, math, os, sys
if len(sys.argv) != 2:
    print(__doc__); raise SystemExit(2)
O = sys.argv[1]; R = [json.loads(l) for l in open(os.path.join(O, "b22_raw/rows4.jsonl"))]; R = [r for r in R if not r["overrides"]]
def strat_opt(r):
    """AUDIT P0-8: колонка «Стратегия оптимальна?». Новые строки движка несут
    strategy_optimal/strategy_table; для сохранённых rows4 (старый движок,
    всегда таблица 4-8D) — фолбэк по decks/enhc/bj_pays."""
    if r is None: return "—"
    if "strategy_optimal" in r: return ("да" if r["strategy_optimal"] else "нет") + ((f" ({r['strategy_table']})") if r.get("strategy_table") else "")
    if r.get("bj_pays", 1.5) != 1.5: return "нет (таблица 4-8D при 6:5)"
    if r.get("enhc"): return "нет (ENHC: таблица 4-8D без ENHC-отклонений)"
    if r.get("decks", 6) in (1, 2): return "нет (таблица 4-8D на 1-2 колодах; выигрыш занижен)"
    if r.get("decks", 6) >= 4: return "да (WoO 4-8D)"
    return "нет (3 колоды: таблица 4-8D приближённо)"
W = "wizardofodds.com/games/blackjack/"; k0 = dict(decks=6, h17=0, das=1, ls=0, rsa=0, csm=0, enhc=0, bj_pays=1.5, cut_cards=78, max_hands=4)
def get(**k):
    q = {**k0, **k}; s = [r for r in R if all(r[a] == b for a, b in q.items())]
    if len(s) > 1: raise ValueError(f"неоднозначный ключ rows4 {q}: {len(s)} строк (раньше тихо бралась s[0])")
    return s[0] if s else None
B = get(); out = []; f = lambda x, n=3: "%+.*f" % (n, x)  # AUDIT P1-7: точка, не запятая — CSV машинно-читаемый; MD-отчёты форматировать отдельно
def add(p, v, ev, var, src, st, lim="", opt="—"): out.append({"Параметр": p, "Значения": v, "Влияние на EV": ev, "Влияние на дисперсию": var, "Источник": src, "Статус": st, "Ограничения": lim, "Стратегия оптимальна?": opt})
def mine(p, v, pub="", lim="", **k):
    r = get(**k)
    if not r: print("нет прогона", p, k); return
    d = 100 * (r["ev_per_box"] - B["ev_per_box"]); s = 100 * math.hypot(r["se_ev"], B["se_ev"]); e = f"{f(d)} ± {f(s)[1:]} п.п." + (f"; опубликовано {pub}" if pub else "")
    add(p, v, e, f"Var {f(r['var_box']-B['var_box'],4)}, Cov двух боксов {f(r['cov_boxes']-B['cov_boxes'],4)} (Var {f(r['var_box'],4)[1:]}, Cov {f(r['cov_boxes'],4)[1:]})", "b22_raw/rows4.jsonl, seed 24" + ("; " + W + "rule-variations/" if pub else ""), "воспроизведено экспериментом" + ("; опубликованное: сверено с первоисточником" if pub else ""), (lim or "опубликованное значение дано для 8D") + "; SE разности независимый (hypot), без CRN — прогоны не парные", opt=strat_opt(r))
add("База", "6D S17 DAS, 3:2, без surrender, без RSA, отсечка 78 карт", f"{f(100*B['ev_per_box'])} ± {f(100*B['se_ev'])[1:]} п.п. (уровень, не разница)", f"Var {f(B['var_box'],4)[1:]}, Cov {f(B['cov_boxes'],4)[1:]}", "b22_raw/rows4.jsonl, seed 24", "воспроизведено экспериментом", f"{B['rounds']/1e6:.0f} млн раундов, 2 бокса, базовая стратегия WoO 4-8D", opt=strat_opt(B))
two = "стратегия для 4-8 колод, на 1-2 колодах она не лучшая: выигрыш занижен"
mine("Число колод", "1", "+0,48 (от 8D)", two + "; отсечка 26 карт", decks=1, cut_cards=26); mine("Число колод", "2", "+0,19 (от 8D)", two + "; отсечка 26 карт", decks=2, cut_cards=26); mine("Число колод", "4", "+0,06 (от 8D)", "", decks=4, cut_cards=52); mine("Число колод", "8", "0 против +0,02 у 6D", "", decks=8, cut_cards=104)
mine("Мягкие 17", "H17 вместо S17", "−0,22", h17=1); mine("DAS", "NDAS вместо DAS", "−0,14", das=0); mine("Late surrender", "есть", "+0,07 против 10", "опубликованное только против 10, мой расчёт против всех карт", ls=1); mine("Пересплит тузов", "есть", "+0,08", rsa=1); mine("Выплата за blackjack", "6:5 вместо 3:2", "−1,39", bj_pays=1.2); mine("Дилер без закрытой карты (ENHC)", "есть", "−0,11", "моя стратегия не менялась под ENHC, потеря завышена", enhc=1); mine("CSM", "вместо шуза", "+0,020 для 6D (cut-card-effect)", "без отсечной карты нет её эффекта; счёт бесполезен", csm=1)
mine("Глубина отсечки без счёта", "отсечка 52 карты (5 из 6 колод)", "", "плоская ставка", cut_cards=52); mine("Глубина отсечки без счёта", "отсечка 156 карт (3 из 6 колод)", "", "плоская ставка", cut_cards=156)
add("Early surrender", "против туза / против 10", "+0,39 / +0,24 п.п.", "не рассчитано", W + "rule-variations/", "сверено с первоисточником", "8D S17; в движке не реализовано")
C = list(csv.DictReader(open(os.path.join(O, "card_counting_comparison.csv"))))
def cc(sc, pen, sp, sy="Hi-Lo"): return next(r for r in C if r["scenario"].startswith(sc) and abs(float(r["penetration"]) - pen) < .01 and r["spread"] == sp and r["system"] == sy)
def c1(r): return f"{f(100*float(r['ev_units_per_round']),2)} ± {f(100*float(r['se_ev']),2)[1:]} ед.×100 на раунд", f"SD {f(float(r['sd_units']),2)[1:]} ед.; " + (f"SCORE {f(float(r['score_bet_only']),2)[1:]} ± {f(float(r['se_score']),2)[1:]}; N0 {float(r['n0_rounds']):.0f}" if r["n0_rounds"] else "SCORE и N0 не определены: EV отрицательно")
S = "card_counting_comparison.csv"; L = "Hi-Lo, 1 бокс, без индексов и страховки; единица = минимальная ставка"
for pen, t in ((.75, "75%"), (.8333, "83% (5 из 6)")): add("Глубина отсечки", t + ", ставки 1-12, 6D S17 DAS", *c1(cc("6D S17", pen, "1-12")), S, "проверено расчётом", L)
for sp in ("1-1", "1-8", "1-12", "1-16"): add("Размах ставок", sp + ", 6D S17 DAS, 75%", *c1(cc("6D S17", .75, sp)), S, "проверено расчётом", L)
add("Wonging", "ставка только при выгоде, 0 или 1-12; 6D S17 DAS, 75%", *c1(cc("6D S17", .75, "back-count 0/1-12")), S, "проверено расчётом", L + "; раунды без ставки учтены в знаменателе")
for sy in ("Hi-Lo", "KO/REKO tags", "Zen", "Wong Halves"): add("Система счёта", sy + ", ставки 1-12, 6D S17 DAS, 75%", *c1(cc("6D S17", .75, "1-12", sy)), S, "проверено расчётом", L + ("; старт KO, не REKO" if sy.startswith("KO") else ""))
add("Побочный счёт", "Hi-Opt II без счёта тузов против Hi-Lo", "см. SCORE", c1(cc("6D S17", .75, "1-12", "Hi-Opt II (no side count)"))[1], S, "проверено расчётом", "польза самого побочного счёта не измерена")
v, c = B["var_box"], B["cov_boxes"]; add("Второй бокс", "2 бокса против 1", "на единицу ставки не меняется", f"Var суммы {f(2*v+2*c,3)[1:]} против {f(v,3)[1:]}; при равном риске на каждый бокс {f(100*v/(v+c),1)[1:]}% одиночной ставки, всего {f(200*v/(v+c),1)[1:]}%", "b22_raw/rows4.jsonl", "проверено расчётом", "ковариация при базовой стратегии и плоской ставке")
add("Heat / backoff", "ограничение ставок или уход", "нет измеренных данных", "нет измеренных данных", "источник с протоколом не найден", "открытый вопрос", "оценивать только по собственному журналу")
add("Зависимость раундов в шузе", "6D S17 DAS, отсечка 78", "корреляция соседних итогов −0,0005 ± 0,0005", "дисперсия роста за шуз / независимые раунды = 1,003", "kelly_sensitivity.json", "воспроизведено экспериментом", "ставка по true count")
w = csv.DictWriter(open(os.path.join(O, "blackjack_rules_matrix.csv"), "w", newline="", encoding="utf-8"), out[0].keys(), lineterminator="\n")  # AUDIT P0-1
w.writeheader(); w.writerows(out)
MK = {"Параметр": "parameter", "Значения": "values", "Влияние на EV": "ev_impact", "Влияние на дисперсию": "var_impact", "Источник": "source", "Статус": "status", "Ограничения": "limitations", "Стратегия оптимальна?": "strategy_optimal"}  # AUDIT P2: машинная версия с английскими заголовками; отчётная выше — русская
mw = csv.DictWriter(open(os.path.join(O, "blackjack_rules_matrix_machine.csv"), "w", newline="", encoding="utf-8"), list(MK.values()), lineterminator="\n")
mw.writeheader(); mw.writerows({MK[k]: r[k] for k in MK} for r in out)
for r in out: print(" | ".join(list(r.values())[:4]))
