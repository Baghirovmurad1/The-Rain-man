#!/usr/bin/env python3
"""Assemble the Stage 04B deliverables: the paired aggregate CSV and the Russian
decision table.

Everything is read from the recorded run artefacts in data/, so the report cannot drift
from the measurements.  Published values are kept in a separate table and are never
mixed into the simulated results.
"""
import csv, json, math, os, datetime
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")

ARMS = ["A", "H", "B", "C", "E", "D"]
ARM_DESC_RU = {
    "A": "Американский эталон: вторая карта дилера сдаётся сразу, дилер проверяет блэкджек до действий игрока",
    "H": "Карта в закрытую, без проверки: вторая карта дилера сдаётся сразу, но блэкджек не проверяется, все ставки на столе теряются",
    "B": "Без закрытой карты, все ставки под ударом (ENHC): вторая карта дилера сдаётся после действий игрока",
    "C": "То же, что B, но с самостоятельно выведенной стратегией ENHC",
    "E": "Без закрытой карты, только исходная ставка (OBO): при блэкджеке дилера теряется не более одной исходной ставки",
    "D": "То же, что E, но с самостоятельно выведенной стратегией OBO",
}
CONTRAST_RU = {
    "peek": ("Информация проверки блэкджека", "H − A",
             "одинаковый порядок сдачи и одинаковый расчёт; различается только то, объявляется ли блэкджек дилера до действий игрока"),
    "timing": ("Момент сдачи второй карты дилера", "B − H",
               "одинаковый расчёт и одинаковый информированный набор игрока; различается только позиция, с которой берётся вторая карта дилера"),
    "settlement": ("Расчёт дополнительных ставок при блэкджеке", "E − B",
                   "одинаковая стратегия и одинаковый порядок сдачи; различается только правило расчёта"),
    "adaptation_enhc": ("Адаптация стратегии при ENHC", "C − B",
                        "одинаковый расчёт ENHC; различается только таблица решений игрока"),
    "adaptation_obo": ("Адаптация стратегии при OBO", "D − E",
                       "одинаковый расчёт OBO; различается только таблица решений игрока"),
    "full_matched_policy": ("Полная разность при согласованных стратегиях", "C − A",
                            "каждая рука играет свою оптимальную стратегию; сравниваются два полных свода правил"),
    "joint": ("Совместный эффект", "D − C",
              "порядок сдачи одинаковый, стратегии выведены отдельно под каждое правило расчёта"),
}
PUBLISHED = [
    ("Wizard of Odds, Blackjack Rule Variations", "European no hole card", "−0.11 п.п.", "8 колод, базовая стратегия после настройки",
     "https://wizardofodds.com/games/blackjack/rule-variations/"),
    ("Wizard of Odds, Blackjack Rule Variations", "в том числе удвоение", "−0.08 п.п.", "8 колод",
     "https://wizardofodds.com/games/blackjack/rule-variations/"),
    ("Wizard of Odds, Blackjack Rule Variations", "в том числе сплит", "−0.03 п.п.", "8 колод",
     "https://wizardofodds.com/games/blackjack/rule-variations/"),
    ("Wizard of Odds, Blackjack Rule Variations", "No-peek: ace showing", "−0.01 п.п.", "8 колод, теряются все ставки, но при десятке наверху теряется только исходная",
     "https://wizardofodds.com/games/blackjack/rule-variations/"),
    ("Wizard of Odds, Blackjack Rule Variations", "No-peek: ten showing", "−0.10 п.п.", "8 колод",
     "https://wizardofodds.com/games/blackjack/rule-variations/"),
    ("Wizard of Odds, Australian Blackjack", "OBO относительно BB+1", "+0.03 п.п.", "австралийские правила, удвоение только на 9–11",
     "https://wizardofodds.com/games/australian-blackjack/"),
    ("Wizard of Odds, Australian Blackjack", "OBBO относительно BB+1", "−0.02 п.п.", "австралийские правила",
     "https://wizardofodds.com/games/australian-blackjack/"),
    ("Wizard of Odds, Australian Blackjack", "ENHC относительно BB+1", "−0.10 п.п.", "австралийские правила",
     "https://wizardofodds.com/games/australian-blackjack/"),
    ("Wizard of Odds, Australian Blackjack", "утвёрждение об эквивалентности OBO",
     "«Mathematically speaking, this is equivalent to the American rule where the dealer peeks for blackjack»",
     "качественное утверждение без числа", "https://wizardofodds.com/games/australian-blackjack/"),
    ("Wizard of Odds, Basic Strategy for European Blackjack", "преимущество дома", "0.62 %",
     "6 колод, S17, удвоение только на 9–11, DAS, без проверки", "https://wizardofodds.com/games/blackjack/strategy/european/"),
    ("Отчёт закреплённого репозитория docs/reports/blackjack_rules.md", "ENHC", "−0.171 ± 0.009 п.п.",
     "6 колод, 2 бокса, 10 млн обувей, диаграммы WoO 4–8 колод", "закреплённый коммит c9ba1a0"),
    ("Отчёт закреплённого репозитория docs/reports/blackjack_rules.md", "базовая линия 6D S17 DAS 3:2",
     "−0.428 ± 0.006 % на бокс", "2 бокса", "закреплённый коммит c9ba1a0"),
    ("results/b22_protocol.json", "строка WoO «6D S17 DAS LS RSA»", "−0.00281 на бокс", "дисперсия 1.303, ковариация 0.479",
     "закреплённый коммит c9ba1a0"),
]

def _r(v):
    return None if v is None else round(v, 6)

def load(name):
    p = os.path.join(DATA, f"paired_{name}.json")
    return json.load(open(p)) if os.path.exists(p) else None

def analysis(name):
    for f in ("analysis_full.json", "analysis_ext.json"):
        p = os.path.join(DATA, f)
        if os.path.exists(p):
            d = json.load(open(p))
            if name in d: return d[name]
    return None

def write_csv():
    rows = []
    for name in ("main_b1_full", "main_b2_full", "main_b1_ext", "main_b2_ext", "main_b1_AHBE", "main_b2_AHBE"):
        d = load(name)
        if not d: continue
        m = d["meta"]
        for a in d["arms"]:
            rows.append(dict(experiment=name, boxes=m["boxes"], shoes=m["shoes"], batches=m["batches"],
                             seed=m["seed"], arm=a["arm"], timing=a["timing"], peek=a["peek"],
                             settlement_mode=a["settle"], policy=a["policy"],
                             policy_file=os.path.basename(a["policy_file"]) if a["policy_file"] else "reference_chart",
                             rounds=int(a["rounds"]), original_stakes=int(a["original_stakes"]),
                             total_net=round(a["tot_net"], 6),
                             ev_per_stake_pct=round(a["ev_per_stake_pct"], 6),
                             ledger_initial_stakes=int(a["led_init"]),
                             ledger_split_stakes=int(a["led_split"]),
                             ledger_double_stakes=int(a["led_dbl"]),
                             ledger_returned_stakes=int(a["led_returned"]),
                             ledger_finalized_losses=round(a["led_loss"], 6),
                             dealer_bj_box_rounds=int(a["dealer_bj_box_rounds"]),
                             dbj_wager_excess_pp=_r(a.get("dbj_wager_excess_per_stake_pp")),
                             dbj_wager_excess_se_pp=_r(a.get("dbj_wager_excess_se_pp")),
                             dbj_obo_excess_pp=_r(a.get("dbj_obo_excess_per_stake_pp")),
                             dbj_obo_excess_se_pp=_r(a.get("dbj_obo_excess_se_pp"))))
    p = os.path.join(DATA, "paired_aggregate.csv")
    if rows:
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        print("wrote", p, len(rows), "rows")
    # contrasts csv
    crows = []
    for name in ("main_b1_full", "main_b2_full", "main_b1_ext", "main_b2_ext"):
        an = analysis(name)
        if not an: continue
        m = an["meta"]
        for cname, bs in an["contrasts"].items():
            crows.append(dict(experiment=name, boxes=m["boxes"], shoes=m["shoes"], batches=m["batches"],
                              seed=m["seed"], contrast=cname, expression=bs["expression"],
                              conditional_on=bs["conditional_on"],
                              estimate_pp=round(bs["point"], 6),
                              ci95_lo_pp=round(bs["ci_lo"], 6), ci95_hi_pp=round(bs["ci_hi"], 6),
                              bootstrap_se_pp=round(bs["boot_se"], 6),
                              t_statistic=round(bs["t"], 4),
                              p_unadjusted=bs["p_unadjusted"], p_holm=bs["p_holm"],
                              holm_alpha=bs["alpha_holm"],
                              holm_ci_lo_pp=round(bs["holm_ci_lo"], 6), holm_ci_hi_pp=round(bs["holm_ci_hi"], 6),
                              minimum_effect_pp=0.02,
                              exceeds_minimum_effect=abs(bs["point"]) >= 0.02,
                              original_stakes_first=int(bs["stakes_a1"]), original_stakes_second=int(bs["stakes_a2"])))
    if crows:
        p = os.path.join(DATA, "paired_contrasts.csv")
        with open(p, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(crows[0].keys())); w.writeheader(); w.writerows(crows)
        print("wrote", p, len(crows), "rows")

if __name__ == "__main__":
    write_csv()
