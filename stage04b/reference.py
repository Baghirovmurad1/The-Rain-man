"""Independent Stage 04B reference engine (pure Python, no third-party deps).

Implements the six arms A/H/B/C/E/D with an explicit per-box ledger and the
same settlement rules as s04b_engine.cpp, so the deterministic replay tests can
be cross-checked by two independent implementations.

Card codes: 1=ace, 2..9, 10=ten. Unit = one initial bet on one box.
Strategy codes: H S D d P p R r Q (same meaning as b22_engine.cpp).

Run as a script:  python3 reference.py   -> self-test against the C++ binary.
"""
import json
import subprocess
import sys
import os

CFG_DEFAULTS = dict(decks=6, h17=0, das=1, ls=0, rsa=0, hsa=0, maxh=4,
                    boxes=1, cut=78, timing=0, peek=1, obo=0, policy=0, bb=0,
                    settle=0, settle_override=0, splitboth=0, dealerall=0, bj=1.5)

# --- strategy tables -------------------------------------------------------
# b22 row convention: 10-char string s -> index1 = s[9], index2..10 = s[0..8].
def _mk(s):
    assert len(s) == 10, s
    arr = [0] * 11
    arr[1] = s[9]
    for i in range(9):
        arr[2 + i] = s[i]
    return arr

def american_policy(h17=0, das=1):
    hard, soft, pair = {}, {}, {}
    for t in range(4, 9):
        hard[t] = _mk("HHHHHHHHHH")
    hard[9] = _mk("HDDDDHHHHH")
    hard[10] = _mk("DDDDDDDDHH")
    hard[11] = _mk("DDDDDDDDDH" if not h17 else "DDDDDDDDDD")
    hard[12] = _mk("HHSSSHHHHH")
    hard[13] = _mk("SSSSSHHHHH")
    hard[14] = _mk("SSSSSHHHHH")
    hard[15] = _mk("SSSSSHHHRH" if not h17 else "SSSSSHHHRR")
    hard[16] = _mk("SSSSSHHRRR")
    for t in range(17, 22):
        hard[t] = _mk("SSSSSSSSSS" if not (h17 and t == 17) else "SSSSSSSSSr")
    soft[12] = _mk("HHHHHHHHHH")
    soft[13] = _mk("HHHDDHHHHH")
    soft[14] = _mk("HHHDDHHHHH")
    soft[15] = _mk("HHDDDHHHHH")
    soft[16] = _mk("HHDDDHHHHH")
    soft[17] = _mk("HDDDDHHHHH")
    soft[18] = _mk("SddddSSHHH" if not h17 else "dddddSSHHH")
    soft[19] = _mk("SSSSSSSSSS" if not h17 else "SSSSdSSSSS")
    soft[20] = _mk("SSSSSSSSSS")
    soft[21] = _mk("SSSSSSSSSS")
    for k in range(1, 11):
        pair[k] = _mk("----------")
    pair[2] = _mk("ppPPPPHHHH")
    pair[3] = _mk("ppPPPPHHHH")
    pair[4] = _mk("HHHppHHHHH")
    pair[6] = _mk("pPPPPHHHHH")
    pair[7] = _mk("PPPPPPHHHH")
    pair[8] = _mk("PPPPPPPPPP" if not h17 else "PPPPPPPPPQ")
    pair[9] = _mk("PPPPPSPPSS")
    pair[1] = _mk("PPPPPPPPPP")
    return {"hard": hard, "soft": soft, "pair": pair}

def load_policy(path):
    with open(path) as f:
        d = json.load(f)
    # d["hard"] is list of 22 strings (index 0..21), each length 11.
    hard, soft, pair = {}, {}, {}
    for t in range(22):
        hard[t] = _mk_from_full(d["hard"][t])
    for t in range(22):
        soft[t] = _mk_from_full(d["soft"][t])
    for k in range(1, 11):
        pair[k] = _mk_from_full(d["pair"][k])
    return {"hard": hard, "soft": soft, "pair": pair}

def _mk_from_full(s):
    # s is a string of length >=11; positions 1..10 are the upcard columns.
    arr = [0] * 11
    for u in range(1, 11):
        arr[u] = s[u]
    return arr

def apply_arm(cfg):
    a = cfg.get("arm", "")
    keep = cfg.get("settle", 0) if cfg.get("settle_override", 0) else None
    if a == "A": cfg.update(timing=0, peek=1, policy=0, settle=0)
    elif a == "H": cfg.update(timing=0, peek=0, policy=0, settle=0)
    elif a == "B": cfg.update(timing=1, peek=0, policy=0, settle=0)
    elif a == "C": cfg.update(timing=1, peek=0, policy=1, settle=0)
    elif a == "E": cfg.update(timing=1, peek=0, policy=0, settle=1)
    elif a == "D": cfg.update(timing=1, peek=0, policy=2, settle=1)
    else: raise ValueError(a)
    if keep is not None: cfg["settle"] = keep
    cfg["obo"] = 1 if cfg["settle"] == 1 else 0
    return cfg

# --- hand model ------------------------------------------------------------
class Hand:
    __slots__ = ("low", "ace", "n", "first", "split", "dbl", "sur", "ace_one")
    def __init__(self):
        self.low = 0; self.ace = 0; self.n = 0; self.first = 0
        self.split = False; self.dbl = False; self.sur = False; self.ace_one = False
    def natural(self):
        return self.n == 2 and self.ace and self.low == 11
    def add(self, k):
        self.low += k; self.ace |= (k == 1); 
        if self.n == 0: self.first = k
        self.n += 1
    def soft(self):
        return self.ace and self.low <= 11
    def val(self):
        return (self.low + 10) if self.soft() else self.low

def decide(h, up, cfg, pol, first):
    v = h.val()
    if v >= 21:
        return 'S'
    pair = h.n == 2 and h.low == 2 * h.first
    two = h.n == 2
    aces = h.first == 1
    cansplit = pair and (h.split is not None)  # placeholder, set by caller
    return None

def play_hand(hs, i, box, first, cfg, pol, cards, pos, events):
    """Recursively play hand i of box `box`. Mutates hs, events. Returns pos."""
    while True:
        h = hs[i]
        v = h.val()
        if v >= 21:
            return pos
        pair = h.n == 2 and h.low == 2 * h.first
        two = h.n == 2
        aces = h.first == 1
        cansplit = pair and len(hs) < cfg["maxh"] and not (aces and h.split and not cfg["rsa"])
        # split-ace child already holds its single card (dealt at split time);
        # with hsa=0 the hand is finished at once (mirrors b22_engine semantics)
        if h.split and aces and not cfg["hsa"] and not cansplit:
            return pos
        candbl = two and (not h.split or cfg["das"]) and not h.ace_one
        a = 0
        if cansplit:
            p = pol["pair"][h.first][cfg["up"]]
            if p == 'P' or (p == 'p' and cfg["das"]):
                a = 'P'
            elif p == 'Q':
                a = 'R' if (cfg["ls"] and first) else 'P'
        if not a:
            a = pol["soft"][v][cfg["up"]] if h.soft() else pol["hard"][v][cfg["up"]]
            if a == 'R': a = 'R' if (cfg["ls"] and first and two) else 'H'
            if a == 'r': a = 'R' if (cfg["ls"] and first and two) else 'S'
            if a == 'D': a = 'D' if candbl else 'H'
            if a == 'd': a = 'D' if candbl else 'S'
        if first:
            cfg["cat"][box] = 1 if a == 'D' else (2 if a == 'P' else 0)
            first = False
        events.append(dict(total=v, soft=h.soft(), up=cfg["up"], after_split=h.split, action=a))
        if a == 'S':
            return pos
        if a == 'R':
            h.sur = True; cfg["sur"][box] = True; return pos
        if a == 'H':
            h.add(cards[pos]); pos += 1; continue
        if a == 'D':
            h.dbl = True; cfg["doubles"] += 1; h.add(cards[pos]); pos += 1; return pos
        # split
        cfg["splits"] += 1
        k = h.first
        x = Hand(); x.add(k); x.split = True
        y = Hand(); y.add(k); y.split = True
        if cfg["splitboth"]:
            x.add(cards[pos]); pos += 1
            y.add(cards[pos]); pos += 1
            hs[i] = x; hs.append(y)
            j = len(hs) - 1
            pos = play_hand(hs, i, box, False, cfg, pol, cards, pos, events)
            pos = play_hand(hs, j, box, False, cfg, pol, cards, pos, events)
        else:
            x.add(cards[pos]); pos += 1
            hs[i] = x; hs.append(y)
            j = len(hs) - 1
            pos = play_hand(hs, i, box, False, cfg, pol, cards, pos, events)
            hs[j].add(cards[pos]); pos += 1
            pos = play_hand(hs, j, box, False, cfg, pol, cards, pos, events)
        return pos

def play_round_clean(cards, cfg, pol):
    B = cfg["boxes"]
    cfg["up"] = 0
    cfg["cat"] = [0] * B
    cfg["sur"] = [False] * B
    cfg["doubles"] = 0; cfg["splits"] = 0
    pos = 0
    hs = []
    for b in range(B):
        h = Hand(); h.add(cards[pos]); pos += 1; hs.append([h])
    up = cards[pos]; pos += 1; cfg["up"] = up
    for b in range(B):
        hs[b][0].add(cards[pos]); pos += 1
    d = Hand(); d.add(up)
    dbj = False; dbj_early = False
    if cfg["timing"] == 0:
        hole = cards[pos]; pos += 1; d.add(hole)
        if cfg["peek"]:
            dbj_early = (d.val() == 21)
    nat = [hs[b][0].natural() for b in range(B)]
    events = []
    if not dbj_early:
        for b in range(B):
            if not nat[b]:
                pos = play_hand(hs[b], 0, b, True, cfg, pol, cards, pos, events)
    if cfg["timing"] == 1:
        d.add(cards[pos]); pos += 1
    # Dealer blackjack is a property of the dealer's first two cards whether or not
    # it was revealed early; peek only decides whether the round ended before the
    # player acted (mirrors the C++ engine).
    dbj = (d.val() == 21)
    # dealer draws
    if cfg["timing"] == 1:
        live = any(not h.sur and h.val() <= 21 and not nat[b]
                   for b in range(B) for h in hs[b])
        if live or cfg["dealerall"]:
            while d.val() < 17 or (d.val() == 17 and d.soft() and cfg["h17"]):
                d.add(cards[pos]); pos += 1
    else:
        if not dbj_early:
            live = any(not h.sur and h.val() <= 21 and not nat[b]
                       for b in range(B) for h in hs[b])
            if live or cfg["dealerall"]:
                while d.val() < 17 or (d.val() == 17 and d.soft() and cfg["h17"]):
                    d.add(cards[pos]); pos += 1
    dv = d.val()
    net = [0.0] * B
    ledger = []
    for b in range(B):
        u = 0.0; returned = 0.0; loss = 0.0; hands = 0; dbls = 0
        if nat[b]:
            u = 0.0 if dbj else cfg["bj"]
            loss = -u if u < 0 else 0.0
        else:
            w = [2.0 if h.dbl else 1.0 for h in hs[b]]
            bust = [h.val() > 21 for h in hs[b]]
            hands = len(hs[b]); dbls = sum(1 for h in hs[b] if h.dbl)
            W = sum(w); Bw = 0.0; V = 0.0; L = 0; nsur = 0
            for i, h in enumerate(hs[b]):
                if h.sur: nsur += 1; continue
                if bust[i]: Bw += w[i]
                else: V += w[i]; L += 1
            if not dbj:
                for i, h in enumerate(hs[b]):
                    ww = w[i]; v = h.val()
                    if h.sur: u -= 0.5; loss += 0.5
                    elif bust[i]: u -= ww; loss += ww
                    elif dv > 21 or v > dv: u += ww
                    elif v < dv: u -= ww; loss += ww
            else:
                for i, h in enumerate(hs[b]):
                    if h.sur: pass
                    elif bust[i]: pass      # counted in Bw below
                tbl = W - nsur * 0.5
                if cfg["settle"] == 0:   tot = Bw + V                 # all exposed (ENHC)
                elif cfg["settle"] == 1: tot = 1.0                      # strict OBO: the box loses exactly one original bet
                elif cfg["settle"] == 2: tot = Bw + L                  # OBBO
                elif cfg["settle"] == 3: tot = Bw + (1.0 if L > 0 else 0.0)   # BB+1
                else: raise ValueError(cfg["settle"])
                if tot > tbl: tot = tbl
                if tot < nsur * 0.5: tot = nsur * 0.5
                u -= tot; loss += tot; returned = tbl - tot
        net[b] = u
        ledger.append(dict(initial=1, split_stakes=max(0, hands - 1),
                           double_stakes=dbls, returned=returned,
                           finalized_losses=loss, net=u, hands=hands))
    return dict(used=pos, events=events, ledger=ledger, net=net, dbj=dbj,
                dealer=d.val())

def events_dummy(cfg):
    return []

# --- driver ----------------------------------------------------------------
def parse_stream(stream):
    cards = []
    for ch in stream:
        if ch == 'T': cards.append(10)
        elif ch == 'A': cards.append(1)
        elif ch in "123456789": cards.append(int(ch))
    return cards

def run_stream(stream, cfg, pol):
    return play_round_clean(parse_stream(stream) + [2,3,4,5,6,7,8,9,10] * 8, cfg, pol)

def run_rounds(stream, cfg, pol, rounds, cut=0):
    """Play `rounds` rounds from a fixed card stream (replay mode semantics of
    the C++ engine: position walks the stream; after it is exhausted the engine
    repeats with an increasing stride, which we avoid by requiring enough cards)."""
    cards = parse_stream(stream)
    pos = 0
    outs = []
    for _ in range(rounds):
        rest = cards[pos:]
        if len(rest) < 20:
            raise ValueError("stream exhausted in reference runner")
        out = play_round_clean(rest, cfg, pol)
        pos += out["used"]
        outs.append(out)
        if len(cards) - pos <= cut and cut:
            break
    return outs, pos

def cpp_replay(exe, stream, cfg, rounds, here, polfile=""):
    tmp = os.path.join(here, "_tmp_shoe.txt")
    with open(tmp, "w") as f:
        f.write(stream + "23456789T" * 8)
    flags = (f"mode=replay boxes={cfg['boxes']} decks={cfg['decks']} h17={cfg['h17']} das={cfg['das']} ls={cfg['ls']} rsa={cfg['rsa']} hsa={cfg['hsa']} maxh={cfg['maxh']} rounds={rounds} "
             f"timing={cfg['timing']} peek={cfg['peek']} settle={cfg['settle']} policy={cfg['policy']} split={'both' if cfg['splitboth'] else 'seq'} dealerall={cfg['dealerall']} stream={tmp}")
    if polfile and cfg["policy"] in (1, 2):
        flags += f" polfile={polfile}"
    return json.loads(subprocess.check_output([exe] + flags.split()))

def cmp_round(cpp, py):
    """Compare one round's C++ replay log with the Python reference. Returns list of mismatches."""
    bad = []
    if [round(x, 6) for x in cpp["net"]] != [round(x, 6) for x in py["net"]]:
        bad.append(("net", cpp["net"], py["net"]))
    if bool(cpp["dealer_bj"]) != bool(py["dbj"]):
        bad.append(("dealer_bj", cpp["dealer_bj"], py["dbj"]))
    ce = [(e["total"], bool(e["soft"]), e["up"], bool(e["after_split"]), e["action"]) for e in cpp["events"]]
    pe = [(e["total"], bool(e["soft"]), e["up"], bool(e["after_split"]), e["action"]) for e in py["events"]]
    if ce != pe:
        bad.append(("events", ce, pe))
    cl = [{k: round(float(v), 6) for k, v in d.items()} for d in cpp["ledger"]]
    pl = [{k: round(float(v), 6) for k, v in d.items()} for d in py["ledger"]]
    if cl != pl:
        bad.append(("ledger", cl, pl))
    return bad

def run_fixture(exe, fx, here):
    """fx: dict(label, arm, stream, expect_net, boxes, rounds, polfile, bb, ...)"""
    cfg = dict(CFG_DEFAULTS)
    if fx.get("arm"):
        cfg["arm"] = fx["arm"]; apply_arm(cfg)
    for k, v in fx.items():
        if k in CFG_DEFAULTS:
            cfg[k] = v
    pol = american_policy(h17=cfg["h17"], das=cfg["das"])
    if cfg["policy"] in (1, 2):
        pol = load_policy(fx["polfile"])
    rounds = fx.get("rounds", 1)
    py = [run_stream(fx["stream"], dict(cfg), pol)] if rounds == 1 and not fx.get("exact_stream") else run_rounds(fx["stream"], dict(cfg), pol, rounds, fx.get("cut", 0))[0]
    cpp = cpp_replay(exe, fx["stream"], dict(cfg), rounds, here, fx.get("polfile", ""))
    bad = []
    if len(cpp) != len(py):
        bad.append(("n_rounds", len(cpp), len(py)))
    for i, (c, p) in enumerate(zip(cpp, py)):
        for m in cmp_round(c, p):
            bad.append((i,) + m)
    if "expect_net" in fx:
        got = py[0]["net"]
        if [round(float(x), 6) for x in got] != [round(float(x), 6) for x in fx["expect_net"]]:
            bad.append(("expect_net", got, fx["expect_net"]))
    if "expect_returned" in fx:
        got = py[0]["ledger"][0]["returned"]
        if round(float(got), 6) != round(float(fx["expect_returned"]), 6):
            bad.append(("expect_returned", got, fx["expect_returned"]))
    if "expect_losses" in fx:
        got = py[0]["ledger"][0]["finalized_losses"]
        if round(float(got), 6) != round(float(fx["expect_losses"]), 6):
            bad.append(("expect_losses", got, fx["expect_losses"]))
    if "expect_dbj" in fx:
        if bool(py[0]["dbj"]) != bool(fx["expect_dbj"]):
            bad.append(("expect_dbj", py[0]["dbj"], fx["expect_dbj"]))
    return bad, py, cpp

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    exe = os.path.join(here, "s04b_engine")
    if not os.path.exists(exe):
        subprocess.run(["g++", "-O3", "-march=native", "-std=c++17", "-pthread",
                        os.path.join(here, "s04b_engine.cpp"), "-o", exe], check=True)
    fixtures_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "tests", "ledger_fixtures.json")
    if os.path.exists(fixtures_path):
        fixtures = json.load(open(fixtures_path))
        ok = True
        results = []
        for fx in fixtures:
            bad, py, cpp = run_fixture(exe, fx, here)
            if bad:
                ok = False
                print(f"FAIL {fx['label']}: {bad}")
            else:
                print(f"OK   {fx['label']}: net={py[0]['net']} ledger={py[0]['ledger']} dbj={py[0]['dbj']}")
            results.append(dict(label=fx["label"], ok=not bad, mismatches=[repr(b) for b in bad],
                                python=[dict(net=p["net"], ledger=p["ledger"], dbj=p["dbj"], events=[(e["total"], e["action"]) for e in p["events"]]) for p in py]))
        print("ALL OK" if ok else "SOME FAILED")
        sys.exit(0 if ok else 1)
    pol = american_policy(h17=0, das=1)
    cases = [
        ("peek",        dict(arm="A"), "5T6A",       [-1.0]),
        ("double",      dict(arm="B"), "5T65A",      [-2.0]),
        ("split",       dict(arm="B"), "8T8TTA",     [-2.0]),
        ("natural_tie", dict(arm="B"), "ATTA",        [0.0]),
        ("split_bust",  dict(arm="B"), "8T85TTA",    [-2.0]),
        ("obo_double",  dict(arm="E"), "5T65A",      [-1.0]),
    ]
    ok = True
    for label, base, stream, expect in cases:
        cfg = dict(CFG_DEFAULTS); cfg.update(base); apply_arm(cfg)
        out = run_stream(stream, cfg, pol)
        cpp = cpp_replay(exe, stream, dict(cfg), 1, here)
        bad = cmp_round(cpp[0], out) if len(cpp) == 1 else [("n_rounds", len(cpp), 1)]
        if [round(x) for x in out["net"]] != [round(x) for x in expect] or bad:
            print(f"FAIL {label}: got {out['net']} expect {expect} bad={bad}"); ok = False
        else:
            print(f"OK   {label}: net={out['net']} ledger={out['ledger']}")
    print("ALL OK" if ok else "SOME FAILED")
    sys.exit(0 if ok else 1)

if __name__ == "__main__":
    main()


# --- independent Monte Carlo ------------------------------------------------
def _shuffled_shoe(decks, rnd):
    c = []
    for _ in range(decks):
        for _s in range(4):
            for k in range(1, 10):
                c.append(k)
            c.extend([10, 10, 10, 10])
    rnd.shuffle(c)
    return c


def mc_run(arm, boxes=1, shoes=20000, cut=78, seed=12345, decks=6, polpath=""):
    """Independent Monte Carlo over whole shoes.

    Pure Python, own RNG (random.Random), own shuffle, own round logic.  Returns the
    pooled return per original stake in percentage points, plus ledger aggregates.
    """
    import random
    cfg = dict(CFG_DEFAULTS); cfg["boxes"] = boxes; cfg["cut"] = cut; cfg["decks"] = decks
    if arm:
        cfg["arm"] = arm; apply_arm(cfg)
    pol = load_policy(polpath) if polpath else american_policy(cfg["h17"], cfg["das"])
    rnd = random.Random(seed)
    tot_net = 0.0; tot_stakes = 0.0; rounds = 0; nshoe = 0; tot_sq = 0.0
    led_split = 0.0; led_dbl = 0.0; led_ret = 0.0; led_loss = 0.0; dbj_rounds = 0
    for _ in range(shoes):
        cards = _shuffled_shoe(decks, rnd); pos = 0; nshoe += 1
        while len(cards) - pos > cut:
            r = play_round_clean(cards[pos:], cfg, pol)
            pos += r["used"]; rounds += 1
            for b in range(cfg["boxes"]):
                tot_net += r["net"][b]; tot_stakes += 1; tot_sq += r["net"][b] ** 2
                L = r["ledger"][b]
                led_split += L["split_stakes"]; led_dbl += L["double_stakes"]
                led_ret += L["returned"]; led_loss += L["finalized_losses"]
                if r["dbj"]: dbj_rounds += 1
    return dict(arm=arm, boxes=boxes, shoes=nshoe, rounds=rounds, original_stakes=tot_stakes,
                tot_net=tot_net, ev_per_stake_pct=100.0 * tot_net / tot_stakes,
                led_split=led_split, led_dbl=led_dbl, led_returned=led_ret,
                led_loss=led_loss, dbj_box_rounds=dbj_rounds, seed=seed,
                var_per_stake=(tot_sq / tot_stakes - (tot_net / tot_stakes) ** 2) if tot_stakes else 0.0,
                se_ev_stake_pct=(100.0 * ((tot_sq / tot_stakes - (tot_net / tot_stakes) ** 2) / tot_stakes) ** 0.5) if tot_stakes else 0.0,
                engine="reference.py (pure Python, independent)")
