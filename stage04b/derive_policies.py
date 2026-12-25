"""Derive total-dependent basic-strategy tables by infinite-deck dynamic programming.

Rule set (pinned Stage 04B protocol): six decks, S17, DAS, natural 3:2, no
surrender, no insurance, no resplit aces, four-hand cap, one card to each split
ace (no resplit).  The shoe is modelled as infinite (ten-valued 4/13, ranks 1..9
1/13); this is the same modelling class the Wizard of Odds total-dependent
charts use, but the tables here are computed from the rules, not copied.

Three games are derived:
  * american : dealer hole card + peek; a peeking dealer blackjack ends the round
               before any player action and only the original stake is lost.
  * enhc     : dealer draws the second card after the player acts; if that makes
               blackjack every exposed wager is lost (double/split stakes too).
  * obo      : same timing as enhc, but on dealer blackjack only the original
               stake is lost; double and split stakes are returned.

Because the strategy table itself appears inside the continuation values of
hit and split, each game is solved by value iteration from an initial
hit/stand/double table until the tables stop changing (fixed point).

Output (same schema the engine loads: 22 strings of length 11, index = upcard,
1 = ace, 2..9, 10 = ten):
  policy_american.json, policy_enhc.json, policy_obo.json,
  policy_enhc_bb.json, policy_obo_bb.json   (bb = busted-bets settlement)
"""
import json
import sys
from collections import defaultdict

P = {c: (4.0 / 13.0 if c == 10 else 1.0 / 13.0) for c in range(1, 11)}
H17 = 0      # DEALER STANDS ON ALL 17s (S17, pinned protocol)
RSA = 0      # no resplit aces
HSA = 1      # one card to split aces, no draw, no double (corrected 2026-12-24)
MAXH = 4     # four hands total per box, including the original hand
DAS = 1
NAT = 1.5

# ---------------------------------------------------------------- dealer ----
def _state(low, ace):
    soft = ace and low <= 11
    return low, ace, soft, (low + 10 if soft else low)

def dealer_finish(low, ace, soft, total, memo):
    key = (low, ace, soft)
    if key in memo:
        return memo[key]
    if total > 21:
        memo[key] = {22: 1.0}
        return memo[key]
    if total >= 17 and not (total == 17 and soft and H17):
        memo[key] = {total: 1.0}
        return memo[key]
    out = defaultdict(float)
    for c in range(1, 11):
        nl, na, ns, nt = _state(low + c, ace | (c == 1))
        for t, pr in dealer_finish(nl, na, ns, nt, memo).items():
            out[t] += P[c] * pr
    memo[key] = out
    return out

_DD = {}
def dealer_dist(up):
    """(P(dealer blackjack | up), {final total: probability | no dealer BJ})."""
    if up in _DD:
        return _DD[up]
    memo = {}
    bj = 0.0
    res = defaultdict(float)
    for hole in range(1, 11):
        nl, na, ns, nt = _state(up + hole, (up == 1 or hole == 1))
        if nt == 21:
            bj += P[hole]
            continue
        for t, pr in dealer_finish(nl, na, ns, nt, memo).items():
            res[t] += P[hole] * pr
    _DD[up] = (bj, dict(res))
    return _DD[up]

def dealer_win_prob(up):
    bj, _ = dealer_dist(up)
    return bj

# --------------------------------------------------------------- player ----
# A policy is dict(hard={total:[11]}, soft={total:[11]}, pair={k:[11]}), codes H S D P.
def new_policy():
    blank = lambda: list("-----------")
    return {"hard": {t: blank() for t in range(22)},
            "soft": {t: blank() for t in range(22)},
            "pair": {k: blank() for k in range(11)}}

class Game:
    """Settlement game used inside the DP.
    mode: 'american' | 'all' (ENHC all exposed) | 'obo' (strict OBO)
          | 'all_bb' | 'obo_bb'  (busted hands keep their loss first)
    """
    def __init__(self, mode):
        self.mode = mode
        # *_bb: busted hands lose their whole wager (including a doubled stake)
        # even when the dealer later makes blackjack; live hands settle as before.
        self.peek = mode == "american"
        self.settle = "obo" if mode.startswith("obo") else "all"
        self.bb = mode.endswith("_bb")
        self.pol = new_policy()
        for t in range(4, 22):
            for u in range(1, 11):
                self.pol["hard"][t][u] = "S" if t >= 17 else "H"
        for t in range(12, 22):
            for u in range(1, 11):
                self.pol["soft"][t][u] = "H"
        for k in range(1, 11):
            for u in range(1, 11):
                self.pol["pair"][k][u] = "H" if k != 10 else "S"
        self._cache = {}

    # Dealer-blackjack settlement of ONE live hand with wager w, when the box
    # holds no busted hand.  Under strict OBO the box loses exactly one original
    # stake in total (WoO, Australian Blackjack, "OBO"), so a single live hand
    # contributes its own wager w but the box-level total is capped at 1 for the
    # whole box; the cap is applied in stand_live/dbj via dbj_box_loss().
    def dbj_loss(self, w, o):
        """Loss of ONE live hand with wager w (original component o) when the dealer
        makes blackjack and the box holds no busted hand.  Strict OBO caps the box
        loss at one original stake, so a doubled live hand still loses exactly 1."""
        if self.settle == "obo":
            return 1.0
        return w

    def dbj_box_loss(self, busted_wagers, live_wagers, live_hands):
        """Box-level loss on a dealer blackjack, given the wagers already lost to
        busted hands and the live wagers still on the table.  Mirrors the engine."""
        if self.settle == "all":
            return busted_wagers + live_wagers
        if self.settle == "obo":
            return max(busted_wagers, 1.0)
        if self.settle == "obbo":
            return busted_wagers + live_hands
        if self.settle == "bb1":
            return busted_wagers + (1.0 if live_hands > 0 else 0.0)
        raise ValueError(self.settle)

    def stand_live(self, V, up, w, o):
        """Unconditional EV of standing a live hand of total V with wager w and
        original component o, per unit of stake on that hand.

        Dealer blackjack is part of the round in every game:
          * peek game: the blackjack is found before any action, the round ends and
            the original stake is lost, so the branch contributes bj * (-o).
          * no-peek games: the same branch contributes bj * (-dbj_loss(w, o))."""
        bj, res = dealer_dist(up)
        ev = 0.0
        if self.peek:
            ev += bj * (-o)
        else:
            ev += bj * (-self.dbj_loss(w, o))
        for t, pr in res.items():
            if t > 21 or t < V:
                ev += pr * w
            elif t > V:
                ev += pr * (-w)
        return ev

    def bust_ev(self, w, o, up):
        """EV of a busted hand with wager w.  A busted hand keeps its loss under
        every arm and every settlement mode, so this is simply -w."""
        return -w

    def stand_any(self, V, soft, up, w, o):
        if V > 21:
            return self.bust_ev(w, o, up)
        if V == 21:
            # a non-natural 21 (split or multi-card) pushes vs dealer BJ under
            # nothing except the natural case, which is handled outside the DP
            return self.stand_live(21, up, w, o)
        return self.stand_live(V, up, w, o)

    def act_value(self, V, soft, up, allow_double, code):
        """Value of taking a *table-prescribed* action from a non-pair state."""
        c = code
        if c == "D":
            if allow_double:
                return self.double_ev(V, soft, up)
            c = "H"
        if c == "S":
            return self.stand_any(V, soft, up, 1.0, 1.0)
        if c == "H":
            return self.hit_ev(V, soft, up, allow_double)
        raise ValueError(c)

    def follow(self, V, soft, up, allow_double):
        """Value of a non-pair hand that must now act under the current table."""
        if V > 21:
            return self.bust_ev(1.0, 1.0, up)
        if V == 21:
            return self.stand_live(21, up, 1.0, 1.0)
        code = self.pol["soft"][V][up] if soft else self.pol["hard"][V][up]
        return self.act_value(V, soft, up, allow_double, code)

    def hit_ev(self, V, soft, up, allow_double_after):
        low = V - (10 if soft else 0)
        ev = 0.0
        for c in range(1, 11):
            nl, na, ns, nt = _state(low + c, soft | (c == 1))
            if nt > 21:
                ev += P[c] * self.bust_ev(1.0, 1.0, up)
            elif nt == 21:
                ev += P[c] * self.stand_live(21, up, 1.0, 1.0)
            else:
                # after a hit the hand is no longer two cards: no double, no split
                ev += P[c] * self.follow(nt, ns, up, False)
        return ev

    def double_ev(self, V, soft, up):
        low = V - (10 if soft else 0)
        ev = 0.0
        for c in range(1, 11):
            nl, na, ns, nt = _state(low + c, soft | (c == 1))
            if nt > 21:
                ev += P[c] * self.bust_ev(2.0, 1.0, up)
            else:
                ev += P[c] * self.stand_live(nt, up, 2.0, 1.0)
        return ev

    # ---- four-hand split tree -------------------------------------------
    def pair_total(self, k):
        return 2 * k if k != 1 else 12

    def pair_soft(self, k):
        return k == 1

    def child_value(self, k, up, hands_left):
        """EV per unit staked on one split child that holds a k and has not yet
        received its second card.  `hands_left` is the number of hands this
        child's own subtree may occupy (>= 1).  The child may resplit into two
        children when hands_left >= 2 (four-hand cap), doubling after the split
        is allowed unless it is a split-ace hand (one card only, no double)."""
        ace_child = (k == 1 and HSA == 0)
        allow_double = bool(DAS) and not ace_child
        ev = 0.0
        for c in range(1, 11):
            if c == k and not (k == 1 and RSA == 0) and hands_left >= 2:
                # resplit: this child becomes two grandchildren, each with its own
                # unit of stake, and the subtree now has hands_left-1 more hands
                ev += P[c] * 2.0 * self.child_value(k, up, hands_left - 1)
                continue
            nl, na, ns, nt = _state(k + c, (k == 1 or c == 1))
            if nt > 21:
                ev += P[c] * self.bust_ev(1.0, 1.0, up)
            elif ace_child:
                # one card only; a two-card 21 on split aces is not a natural
                ev += P[c] * self.stand_live(nt, up, 1.0, 1.0)
            elif nt == 21:
                ev += P[c] * self.stand_live(21, up, 1.0, 1.0)
            else:
                ev += P[c] * self.follow(nt, ns, up, allow_double)
        return ev

    def split_ev_box(self, k, up):
        """EV per unit of original stake of the first split of a box holding a
        pair of k.  Two children are created; the box cap is MAXH hands, so each
        child's subtree may occupy at most MAXH-1 hands (itself plus resplits)."""
        return self.child_value(k, up, MAXH - 1)

    def nonsplit_options(self, k, up, allow_double):
        V = self.pair_total(k)
        soft = self.pair_soft(k)
        return {"S": self.stand_any(V, soft, up, 1.0, 1.0),
                "H": self._hit_pair(V, soft, up),
                "D": self.double_ev(V, soft, up) if allow_double else -99.0}

    def _hit_pair(self, V, soft, up):
        # first action hit from a two-card pair: afterwards double/split are off
        low = V - (10 if soft else 0)
        ev = 0.0
        for c in range(1, 11):
            nl, na, ns, nt = _state(low + c, soft | (c == 1))
            if nt > 21:
                ev += P[c] * self.bust_ev(1.0, 1.0, up)
            elif nt == 21:
                ev += P[c] * self.stand_live(21, up, 1.0, 1.0)
            else:
                ev += P[c] * self.follow(nt, ns, up, False)
        return ev

    def nonpair_options(self, V, soft, up, allow_double):
        opts = {"S": self.stand_any(V, soft, up, 1.0, 1.0),
                "H": self._hit_pair(V, soft, up) if V < 21 else self.stand_live(21, up, 1.0, 1.0)}
        if allow_double:
            opts["D"] = self.double_ev(V, soft, up)
        return opts

    def iterate(self, max_iter=30):
        for it in range(max_iter):
            new = new_policy()
            for t in range(4, 22):
                for u in range(1, 11):
                    o = self.nonpair_options(t, False, u, True)
                    new["hard"][t][u] = max(o, key=lambda a: (o[a], a == "S", a == "H"))
            for t in range(12, 22):
                for u in range(1, 11):
                    o = self.nonpair_options(t, True, u, True)
                    new["soft"][t][u] = max(o, key=lambda a: (o[a], a == "S", a == "H"))
            for k in range(1, 11):
                for u in range(1, 11):
                    o = self.nonsplit_options(k, u, True)
                    o["P"] = self.split_ev_box(k, u)
                    new["pair"][k][u] = max(o, key=lambda a: (o[a], a == "S", a == "H"))
            same = new == self.pol
            self.pol = new
            if same:
                return it + 1
        return max_iter

    def schema(self):
        return {"hard": ["".join(self.pol["hard"][t]) for t in range(22)],
                "soft": ["".join(self.pol["soft"][t]) for t in range(22)],
                "pair": ["".join(self.pol["pair"][k]) for k in range(11)]}

MODES = [("american", "policy_american"), ("all", "policy_enhc"), ("obo", "policy_obo"),
         ("all_bb", "policy_enhc_bb"), ("obo_bb", "policy_obo_bb")]

if __name__ == "__main__":
    dump_evs = "--evs" in sys.argv
    for mode, name in MODES:
        g = Game(mode)
        n = g.iterate()
        with open(name + ".json", "w") as f:
            json.dump(g.schema(), f, indent=1)
        print(f"== {name} (mode={mode}, fixed point after {n} sweeps) ==")
        for k in range(1, 11):
            print(f"  pair {k:2d} vs 2..10,A: " + " ".join(g.pol['pair'][k][u] for u in range(2, 11)) + " " + g.pol['pair'][k][1])
        if dump_evs:
            # key double-vs-hit and split-vs-hit margins, in EV per unit stake
            print("  key margins (best alternative - chosen), EV per unit:")
            for (V, soft, up, pair) in [(11, False, 10, None), (10, False, 10, None), (9, False, 2, 9), (9, False, 10, 9),
                                        (16, False, 10, 8), (16, False, 1, 8), (12, True, 1, 1), (12, True, 10, 1),
                                        (12, False, 1, 6), (18, True, 3, None), (13, True, 5, None)]:
                if pair:
                    o = g.nonsplit_options(pair, up, True); o["P"] = g.split_ev_box(pair, up)
                else:
                    o = g.nonpair_options(V, soft, up, True)
                print("   ", (f"pair{pair}" if pair else f"{'soft' if soft else 'hard'}{V}"), "vs", "A" if up == 1 else up,
                      {a: round(e, 5) for a, e in o.items()})
        print()
