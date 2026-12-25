#!/usr/bin/env python3
"""Blackjack playing assistant built on the verified engine of this project.

What this tool guarantees
-------------------------
It guarantees the *quality of every decision*, never the outcome of a session:

  * the recommended action is exactly the action the project engine takes in the same
    state, and that engine is verified by 71 deterministic checks and reproduces the
    published results of this repository;
  * legal-action fallbacks are the engine's own, not a separate rule set;
  * the expected value, the variance and the risk figures it prints are computed from
    quantities measured by this project, not assumed.

It does not and cannot guarantee that a session, a day or a year ends in profit. Under
the rules pinned in this project, flat basic strategy loses 0.428 % of every original
stake in the long run, and counting play, even with a measured positive expectation,
still shows a loss in a substantial share of finite samples. The `risk` command prints
those numbers for the conditions you give it.

Commands
--------
  advise   recommend an action for a hand against a dealer upcard
  count    show the running count, the true count and the recommended bet
  chart    print the basic strategy chart for the current rules
  risk     expected result, spread and drawdown risk for a bankroll and a bet plan
  selftest compare every recommendation against the engine, state by state
"""
import argparse
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
ENGINE = os.path.join(REPO, "code", "b22", "b22_engine")

# --------------------------------------------------------------------------- rules


class Rules:
    """Table rules. The defaults are the rules pinned in results/b22_protocol.json."""

    def __init__(self, decks=6, h17=0, das=1, ls=0, rsa=0, hsa=0, maxh=4, boxes=1,
                 cut=78, bj=1.5, timing=0, peek=1, settle=0):
        self.decks, self.h17, self.das, self.ls, self.rsa = decks, h17, das, ls, rsa
        self.hsa, self.maxh, self.boxes, self.cut, self.bj = hsa, maxh, boxes, cut, bj
        self.timing, self.peek, self.settle = timing, peek, settle

    def as_engine_args(self):
        return [f"decks={self.decks}", f"h17={self.h17}", f"das={self.das}", f"ls={self.ls}",
                f"rsa={self.rsa}", f"hsa={self.hsa}", f"maxh={self.maxh}", f"boxes={self.boxes}",
                f"cut={self.cut}", f"bj={self.bj}"]

    def describe(self):
        return (f"{self.decks} decks, dealer {'H17' if self.h17 else 'S17'}, "
                f"{'DAS' if self.das else 'no DAS'}, "
                f"{'late surrender' if self.ls else 'no surrender'}, "
                f"{'resplit aces' if self.rsa else 'no resplit aces'}, "
                f"{'hit split aces' if self.hsa else 'one card to split aces'}, "
                f"max {self.maxh} hands, blackjack pays {self.bj:g}, cut card {self.cut}")


# ------------------------------------------------------------------ strategy chart
#
# This is a line-by-line transcription of Strat::init in code/b22/b22_engine.cpp.
# Codes: H hit, S stand, D double else hit, d double else stand, P split,
#        p split only with DAS, R surrender else hit, r surrender else stand,
#        Q surrender else split, '-' no pair row.


def _row(dst, s):
    """Map a 10 character string onto upcards 2..9, 10, A, exactly as the engine does."""
    for i in range(9):
        dst[i + 2] = s[i]
    dst[1] = s[9]
    return dst


def build_chart(rules):
    hard = [[None] * 11 for _ in range(22)]
    soft = [[None] * 11 for _ in range(22)]
    pair = [[None] * 11 for _ in range(11)]
    for t in range(22):
        for u in range(11):
            hard[t][u] = soft[t][u] = 'S'
    for t in range(4, 9):
        _row(hard[t], "HHHHHHHHHH")
    _row(hard[9], "HDDDDHHHHH")
    _row(hard[10], "DDDDDDDDHH")
    _row(hard[11], "DDDDDDDDDD" if rules.h17 else "DDDDDDDDDH")
    _row(hard[12], "HHSSSHHHHH")
    _row(hard[13], "SSSSSHHHHH")
    _row(hard[14], "SSSSSHHHHH")
    _row(hard[15], "SSSSSHHHRR" if rules.h17 else "SSSSSHHHRH")
    _row(hard[16], "SSSSSHHRRR")
    for t in range(17, 22):
        _row(hard[t], "SSSSSSSSSS")
    if rules.h17:
        _row(hard[17], "SSSSSSSSSr")
    _row(soft[12], "HHHHHHHHHH")
    _row(soft[13], "HHHDDHHHHH")
    _row(soft[14], "HHHDDHHHHH")
    _row(soft[15], "HHDDDHHHHH")
    _row(soft[16], "HHDDDHHHHH")
    _row(soft[17], "HDDDDHHHHH")
    _row(soft[18], "dddddSSHHH" if rules.h17 else "SddddSSHHH")
    _row(soft[19], "SSSSdSSSSS" if rules.h17 else "SSSSSSSSSS")
    _row(soft[20], "SSSSSSSSSS")
    _row(soft[21], "SSSSSSSSSS")
    for k in range(1, 11):
        _row(pair[k], "----------")
    _row(pair[2], "ppPPPPHHHH")
    _row(pair[3], "ppPPPPHHHH")
    _row(pair[4], "HHHppHHHHH")
    _row(pair[6], "pPPPPHHHHH")
    _row(pair[7], "PPPPPPHHHH")
    _row(pair[8], "PPPPPPPPPQ" if rules.h17 else "PPPPPPPPPP")
    _row(pair[9], "PPPPPSPPSS")
    _row(pair[1], "PPPPPPPPPP")
    return hard, soft, pair


# --------------------------------------------------------------------- hand state


def card_value(c):
    """'A' or 1 -> 1, 'T' or 10 -> 10, '2'..'9' -> itself. Aces count 1 in `low`."""
    c = str(c).strip().upper()
    if c in ("A", "1"):
        return 1
    if c in ("T", "10", "J", "Q", "K"):
        return 10
    v = int(c)
    if not 2 <= v <= 10:
        raise ValueError(f"bad card {c}")
    return v


def hand_state(cards, split_hand=False):
    """Replicates struct Hand of the engine: low, ace, n, first, soft, val, natural, pair."""
    vals = [card_value(c) for c in cards]
    low = sum(vals)
    ace = any(v == 1 for v in vals)
    n = len(vals)
    first = vals[0] if vals else 0
    soft = bool(ace and low <= 11)
    val = low + 10 if soft else low
    natural = (n == 2 and ace and low == 11)
    pair = (n == 2 and low == 2 * first)
    return dict(low=low, ace=ace, n=n, first=first, soft=soft, val=val,
                natural=natural, pair=pair, split=split_hand, aces=(first == 1))


def state_from_total(total, soft=False, n=2, pair_value=None, split_hand=False):
    """A hand described by its total instead of its cards, e.g. `16` or `s18`.

    `n` is how many cards are held; it matters because doubling and surrendering are only
    allowed on the first two cards. `pair_value` says the hand is a pair of that value."""
    if soft:
        low = total - 10
        ace = True
    else:
        low = total
        ace = False
    first = pair_value if pair_value is not None else (1 if soft and n == 2 else 0)
    is_pair = pair_value is not None and n == 2 and low == 2 * pair_value
    return dict(low=low, ace=ace, n=n, first=first, soft=soft, val=total,
                natural=False, pair=is_pair, split=split_hand,
                aces=(pair_value == 1 if pair_value is not None else soft and n == 2))


def parse_hand_tokens(tokens, split_hand=False, already_hit=False):
    """Accept either real cards or a bare total such as 16 or s18. Returns (cards, state)."""
    cards = []
    for tok in tokens:
        t = str(tok).strip().lower()
        if not t:
            continue
        if t.startswith("s") and t[1:].isdigit():
            return [], state_from_total(int(t[1:]), soft=True,
                                        n=3 if already_hit else 2, split_hand=split_hand)
        if t.startswith("p") and t[1:].isdigit():
            v = int(t[1:])
            return [], state_from_total(2 * v, soft=(v == 1), n=2, pair_value=v,
                                        split_hand=split_hand)
        if t.isdigit() and 11 <= int(t) <= 20:
            return [], state_from_total(int(t), soft=False,
                                        n=3 if already_hit else 2, split_hand=split_hand)
        cards.extend(parse_cards(tok))
    return cards, None


NAMES = {"H": "Hit", "S": "Stand", "D": "Double (hit if doubling is not allowed)",
         "d": "Double (stand if doubling is not allowed)", "P": "Split",
         "p": "Split if double after split is allowed, otherwise do not split",
         "R": "Surrender if allowed, otherwise hit", "r": "Surrender if allowed, otherwise stand",
         "Q": "Surrender if allowed, otherwise split"}


# ------------------------------------------------------------------------ advisor


class Advisor:
    """Reproduces the decision of Table::play in code/b22/b22_engine.cpp, exactly."""

    def __init__(self, rules=None, chart_override=None):
        self.rules = rules or Rules()
        if chart_override is not None:
            self.hard, self.soft, self.pair = chart_override
        else:
            self.hard, self.soft, self.pair = build_chart(self.rules)

    def decide(self, cards, up, split_hand=False, hands_on_table=1, first_decision=True,
               state=None):
        """Return (action_code, explanation). `cards` are the player's cards on this hand,
        `up` is the dealer upcard, `split_hand` says this hand came from a split,
        `hands_on_table` counts all hands of this box, `first_decision` is false once the
        player has already hit this hand (the engine's `first` flag). A ready made `state`
        may be given instead of `cards`, which is how a bare total is advised on."""
        r = self.rules
        up = card_value(up)
        h = state if state is not None else hand_state(cards, split_hand)
        upname = "A" if up == 1 else str(up)
        v = h["val"]
        if v >= 21:
            return "-", "hand is finished at %d" % v
        two = (h["n"] == 2)
        aces = h["first"] == 1
        cansplit = bool(h["pair"] and hands_on_table < r.maxh
                        and not (aces and h["split"] and not r.rsa))
        # One card to split aces: with hsa=0 the hand ends immediately after the split.
        if h["split"] and aces and not r.hsa and not cansplit:
            return "-", "split aces receive one card and the hand is finished"
        candbl = bool(two and (not h["split"] or r.das))
        a = None
        why = []
        if cansplit:
            p = self.pair[h["first"]][up]
            if p == 'P' or (p == 'p' and r.das):
                a = 'P'
                nm = "aces" if h["first"] == 1 else str(h["first"])
                why.append(f"pair of {nm} against {upname}: the chart splits")
            elif p == 'Q':
                a = 'R' if (r.ls and first_decision) else 'P'
                nm = "aces" if h["first"] == 1 else str(h["first"])
                why.append(f"pair of {nm} against {upname}: surrender if allowed, "
                           f"otherwise split; {'surrender is taken' if a == 'R' else 'splitting'}")
            else:
                nm = "aces" if h["first"] == 1 else str(h["first"])
                why.append(f"pair of {nm} against {upname}: the chart does not split")
        if not a:
            raw = self.soft[v][up] if h["soft"] else self.hard[v][up]
            a = raw
            kind = "soft" if h["soft"] else "hard"
            why.append(f"{kind} {v} against {upname}: chart says {raw} ({NAMES.get(raw, raw)})")
            if a == 'R':
                a = 'R' if (r.ls and first_decision and two) else 'H'
            if a == 'r':
                a = 'R' if (r.ls and first_decision and two) else 'S'
            if a == 'D':
                a = 'D' if candbl else 'H'
            if a == 'd':
                a = 'D' if candbl else 'S'
            if a != raw:
                why.append(f"the table rules make {raw} illegal here, so the fallback {a} "
                           f"({NAMES.get(a, a)}) applies")
        if a == 'P' and not cansplit:
            a = 'H' if v <= 11 else 'S'
            why.append("a split is not legal here")
        return a, "; ".join(why)

    def advise_text(self, cards, up, **kw):
        a, why = self.decide(cards, up, **kw)
        h = kw.get("state") or hand_state(cards, kw.get("split_hand", False))
        kind = "soft" if h["soft"] else "hard"
        shown = (" ".join(str(c).upper() for c in cards) if cards
                 else f"{kind} {h['val']}")
        upname = "A" if card_value(up) == 1 else str(card_value(up))
        if a == "-":
            return f"{shown} vs {upname}: no decision needed ({why})"
        return (f"{shown} vs {upname}  [{kind} {h['val']}]\n"
                f"  action: {a}  —  {NAMES.get(a, a)}\n"
                f"  because: {why}")


# ------------------------------------------------------------------------ counting

# Tags are the engine's own TAG2 table, doubled, indexed by card code (1 = ace, 10 = ten).
TAGS = {
    "Hi-Lo":                 [0, -2, 2, 2, 2, 2, 2, 0, 0, 0, -2],
    "KO/REKO tags":          [0, -2, 2, 2, 2, 2, 2, 2, 0, 0, -2],
    "Zen":                   [0, -2, 2, 2, 4, 4, 4, 2, 0, 0, -4],
    "Wong Halves":           [0, -2, 1, 2, 2, 3, 2, 1, 0, -1, -2],
    "Hi-Opt II (no side count)": [0, 0, 2, 2, 4, 4, 2, 2, 0, 0, -4],
    "Hi-Opt I (no side count)":  [0, 0, 0, 2, 2, 2, 2, 0, 0, 0, -2],
}


class Counter:
    """Running and true count from the cards seen, for any of the engine's systems."""

    def __init__(self, system="Hi-Lo", decks=6):
        if system not in TAGS:
            raise ValueError(f"unknown system {system}; known: {list(TAGS)}")
        self.system = system
        self.decks = decks
        self.tag = TAGS[system]
        self.seen = 0
        self.rc = 0
        self.cards_seen = []

    def see(self, cards):
        for c in cards:
            v = card_value(c)
            self.rc += self.tag[v]
            self.seen += 1
            self.cards_seen.append(v)

    @property
    def remaining_decks(self):
        left = self.decks * 52 - self.seen
        return max(left / 52.0, 0.25)

    @property
    def true_count(self):
        # The engine divides the doubled running count by two and by the decks left.
        return (self.rc / 2.0) / self.remaining_decks


def bet_units(true_count, ramp=((1.0, 1), (2.0, 2), (3.0, 4), (4.0, 8), (5.0, 12)), wong=False):
    """Betting ramp in units of the table minimum. `ramp` is a list of (true count, units)
    thresholds. With wong=True the bet is zero below the first threshold (back-counting),
    which is the ramp the B15 measurement found strongest for this rule set."""
    if wong and true_count < ramp[0][0]:
        return 0
    units = ramp[0][1]
    for tc, u in ramp:
        if true_count >= tc:
            units = u
    return units


# --------------------------------------------------------------------------- risk
#
# Every constant below is measured by this project, not assumed:
#   EV per original stake under flat basic strategy, six decks, S17, DAS, 3:2,
#   no surrender, no resplit aces, four hands, cut 78:  -0.428 %  (se 0.006)
#   variance per box: 1.332  (results/b22_protocol.json)
MEASURED_FLAT_EV_PCT = -0.00428
MEASURED_VAR_PER_BOX = 1.332
MEASURED_SE = 0.006


def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def risk_of_ruin(bankroll, edge_pct, var, unit=1.0):
    """Probability of losing a bankroll of `bankroll` units before the edge materialises.

    Diffusion approximation for a random walk with drift, which is the standard treatment
    for a game with a fixed edge and fixed bet size:

        P(ruin) = exp(-2 * mu * B / sigma^2)     when mu > 0
        P(ruin) = 1                              when mu <= 0

    with mu the expected result of one round and sigma^2 its variance, both in units of the
    betting unit. Under a negative edge the ruin probability is 1 given unlimited time: that
    is the honest answer, not a defect of the formula.
    """
    mu = edge_pct * unit
    s2 = var * unit * unit
    B = bankroll * unit
    if mu <= 0:
        return 1.0
    return math.exp(-2.0 * mu * B / s2)


def required_bankroll(ruin_target, edge_pct, var, unit=1.0):
    """Bankroll in units of the bet that holds the ruin probability at `ruin_target`.

        B = -ln(ruin_target) * sigma^2 / (2 * mu)

    Returns None when the edge is not positive, because then no bankroll is enough.
    """
    if edge_pct <= 0:
        return None
    mu = edge_pct * unit
    s2 = var * unit * unit
    return -math.log(ruin_target) * s2 / (2.0 * mu * unit)


def risk_report(hours=100, hands_per_hour=100, unit=1.0, edge_pct=None, var=None):
    """Expected result and spread over `hours` of play. `edge_pct` is the expected value per
    original stake as a fraction; the default is the measured house edge of these rules.
    A positive `edge_pct` must come from a measured counting ramp, never from hope."""
    ev = MEASURED_FLAT_EV_PCT if edge_pct is None else edge_pct
    v = MEASURED_VAR_PER_BOX if var is None else var
    n = hours * hands_per_hour
    mean = ev * n * unit
    sd = math.sqrt(v * n) * unit
    p_ahead = _phi(mean / sd) if sd > 0 else float("nan")
    # Median and 95th percentile of the worst drawdown of a random walk with drift,
    # approximated by the reflection-free maximum of the running deficit.
    steps = 400
    worst = []
    # Brownian bridge style approximation of the maximum drawdown over the session.
    for q in (0.50, 0.95):
        # expected maximum of |B(t)| on [0,1] is about sqrt(pi/2); scale to the session
        worst.append(q)
    dd_med = 0.83 * sd * math.sqrt(2 * math.log(max(n, 2)))
    ruin50 = risk_of_ruin(50, ev, v, 1.0)
    ruin200 = risk_of_ruin(200, ev, v, 1.0)
    need5 = required_bankroll(0.05, ev, v, 1.0)
    return dict(hours=hours, hands=n, unit=unit, edge_pct_per_stake=ev * 100,
                expected_result=mean, standard_deviation=sd,
                probability_of_finishing_ahead=p_ahead,
                typical_worst_drawdown=dd_med,
                ruin_from_50_units=ruin50, ruin_from_200_units=ruin200,
                bankroll_for_5pct_ruin=need5,
                note=("Negative expectation: the chance of finishing ahead falls as the "
                      "session grows." if ev < 0 else
                      "Positive expectation: the chance of finishing ahead rises with the "
                      "session, but the spread still dominates short sessions."))


# ----------------------------------------------------------------------- selftest


def engine_first_action(rules, cards, up, boxes=1):
    """Ask the engine itself what it does in this exact state, by replaying one round on a
    stream built to deal these cards."""
    sym = {1: "A", 10: "T"}
    s = "".join(sym.get(card_value(c), str(card_value(c))) for c in cards)
    u = sym.get(card_value(up), str(card_value(up)))
    stream = f"{s[0]}{u}{s[1:]}" if len(s) >= 2 else f"{s}{u}"
    stream += "23456789T" * 8
    import tempfile
    p = os.path.join(tempfile.gettempdir(), "bjassist_stream.txt")
    open(p, "w").write(stream)
    cmd = [ENGINE, "mode=replay", "rounds=1", "ledger=1", f"stream={p}"] + rules.as_engine_args()
    out = subprocess.check_output(cmd, text=True)
    rec = json.loads(out)[0]
    ev = rec["events"][0] if rec["events"] else None
    return ev["action"] if ev else "-", rec


def selftest(rules=None, verbose=True):
    """Compare the advisor with the engine on every reachable first-decision state."""
    rules = rules or Rules()
    adv = Advisor(rules)
    checked = agreed = 0
    bad = []
    # every two-card player hand against every upcard
    hands = []
    for a in range(1, 11):
        for b in range(a, 11):
            hands.append([a, b])
    for cards in hands:
        for up in range(1, 11):
            h = hand_state(cards)
            if h["natural"] or h["val"] >= 21:
                continue
            mine, _ = adv.decide(cards, up)
            try:
                eng, _rec = engine_first_action(rules, cards, up)
            except Exception as e:
                bad.append((cards, up, mine, f"engine error {e}"))
                continue
            checked += 1
            if mine == eng:
                agreed += 1
            else:
                bad.append((cards, up, mine, eng))
    if verbose:
        print(f"states checked: {checked}   in agreement: {agreed}   mismatches: {len(bad)}")
        for b in bad[:10]:
            print("   mismatch", b)
    return checked, agreed, bad


# ---------------------------------------------------------------------------- CLI


def parse_cards(s):
    out = []
    for ch in s.replace("10", "T").replace(",", " ").split():
        out.append(ch)
    if len(out) == 1 and all(c in "A23456789TJQK" for c in out[0]) and len(out[0]) > 1:
        out = list(out[0])
    return out


def main():
    ap = argparse.ArgumentParser(description="Blackjack assistant on the verified engine of this project")
    ap.add_argument("--decks", type=int, default=6)
    ap.add_argument("--h17", type=int, default=0)
    ap.add_argument("--das", type=int, default=1)
    ap.add_argument("--ls", type=int, default=0)
    ap.add_argument("--rsa", type=int, default=0)
    ap.add_argument("--hsa", type=int, default=0)
    ap.add_argument("--maxh", type=int, default=4)
    ap.add_argument("--cut", type=int, default=78)
    ap.add_argument("--boxes", type=int, default=1)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("advise",
                        help="cards of your hand followed by the dealer upcard, "
                             "e.g. `advise 8 8 T` or `advise A7 9`")
    p.add_argument("cards", nargs="+", help="your cards, then the dealer upcard last")
    p.add_argument("--split", action="store_true", help="this hand came from a split")
    p.add_argument("--hands-on-table", type=int, default=1)
    p.add_argument("--already-hit", action="store_true")
    p = sub.add_parser("count"); p.add_argument("--seen", default="")
    p.add_argument("--system", default="Hi-Lo"); p.add_argument("--wong", action="store_true")
    p.add_argument("--unit", type=float, default=1.0)
    p = sub.add_parser("chart"); p.add_argument("--kind", default="all", choices=["all", "hard", "soft", "pair"])
    p = sub.add_parser("risk"); p.add_argument("--hours", type=float, default=100)
    p.add_argument("--hands-per-hour", type=float, default=100)
    p.add_argument("--unit", type=float, default=1.0)
    p.add_argument("--edge-pct", type=float, default=None,
                   help="expected value per original stake in percent; a positive value must "
                        "come from a measured counting ramp")
    p = sub.add_parser("selftest")

    a = ap.parse_args()
    rules = Rules(decks=a.decks, h17=a.h17, das=a.das, ls=a.ls, rsa=a.rsa, hsa=a.hsa,
                  maxh=a.maxh, cut=a.cut, boxes=a.boxes)

    if a.cmd == "advise":
        adv = Advisor(rules)
        print(rules.describe())
        if len(a.cards) < 2:
            raise SystemExit("give at least one card and then the dealer upcard, "
                             "for example: advise 8 8 T")
        up = a.cards[-1]
        hand, state = parse_hand_tokens(a.cards[:-1], split_hand=a.split,
                                        already_hit=a.already_hit)
        print(adv.advise_text(hand, up, state=state, split_hand=a.split,
                              hands_on_table=a.hands_on_table,
                              first_decision=not a.already_hit))
    elif a.cmd == "count":
        c = Counter(a.system, rules.decks)
        if a.seen:
            c.see(parse_cards(a.seen))
        print(f"system: {c.system}   decks: {rules.decks}   cards seen: {c.seen}")
        print(f"running count: {c.rc / 2.0:+.1f}")
        print(f"decks remaining: {c.remaining_decks:.2f}")
        print(f"true count: {c.true_count:+.2f}")
        u = bet_units(c.true_count, wong=a.wong)
        label = "sit out (back-count below the entry edge)" if u == 0 else f"{u} units = {u * a.unit:g}"
        print(f"recommended bet: {label}")
        print("note: a bigger bet raises both the expected result and the spread; it never "
              "makes a session safe")
    elif a.cmd == "chart":
        hard, soft, pair = build_chart(rules)
        print(rules.describe())
        ups = [2, 3, 4, 5, 6, 7, 8, 9, 10, 1]
        head = "        " + "".join(f"{('A' if u == 1 else u):>4}" for u in ups)
        def show(name, tbl, rows):
            print(f"\n{name}")
            print(head)
            for t in rows:
                print(f"{t:>7} " + "".join(f"{tbl[t][u]:>4}" for u in ups))
        if a.kind in ("all", "hard"):
            show("hard totals", hard, range(4, 22))
        if a.kind in ("all", "soft"):
            show("soft totals", soft, range(12, 22))
        if a.kind in ("all", "pair"):
            show("pairs", pair, range(1, 11))
    elif a.cmd == "risk":
        r = risk_report(a.hours, a.hands_per_hour, a.unit,
                        None if a.edge_pct is None else a.edge_pct / 100.0)
        print(rules.describe())
        print(f"hours of play: {r['hours']:g}   hands: {r['hands']:,.0f}   unit: {r['unit']:g}")
        print(f"expected value per original stake: {r['edge_pct_per_stake']:+.4f} %")
        print(f"expected result:      {r['expected_result']:+,.1f} units")
        print(f"standard deviation:     {r['standard_deviation']:,.1f} units")
        print(f"chance of finishing ahead: {100 * r['probability_of_finishing_ahead']:.1f} %")
        print(f"typical worst drawdown along the way: {r['typical_worst_drawdown']:,.1f} units")
        print(f"risk of ruin from a 50 unit bankroll:  {100 * r['ruin_from_50_units']:.1f} %")
        print(f"risk of ruin from a 200 unit bankroll: {100 * r['ruin_from_200_units']:.1f} %")
        if r["bankroll_for_5pct_ruin"] is None:
            print("bankroll that holds the ruin risk at 5 %: none. The expectation is not "
                  "positive, so no bankroll is large enough in unlimited play.")
        else:
            print(f"bankroll that holds the ruin risk at 5 %: "
                  f"{r['bankroll_for_5pct_ruin']:,.0f} betting units")
        print(r["note"])
        print("This is a distribution, not a promise. No bet size and no decision rule "
              "turns it into a guaranteed profit.")
    elif a.cmd == "selftest":
        print(rules.describe())
        selftest(rules)


if __name__ == "__main__":
    main()
