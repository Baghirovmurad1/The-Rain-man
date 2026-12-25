#!/usr/bin/env python3
"""3-player Kuhn/Leduc: saved strategies + verify-from-file (Stage 04 tranche 3).

Repeats the PS06/PS07 task from stage1_missing.md ("Этап 4: повторить под
OpenSpiel, сохранить стратегии и лучшие ответы каждого игрока"):

  generate: solve with OpenSpiel (CFR+ for Kuhn-3p; external-sampling MCCFR
            for Leduc-3p, whose full CFR+ iteration costs ~4.4 s), save the
            average behavioural strategy for every information state plus
            NashConv, expected returns and (Kuhn-3p) per-player best-response
            gains and actions.
  verify:   rebuild a TabularPolicy purely from the saved JSON (no solver
            state), recompute expected returns / NashConv / per-player
            gains and compare with the saved numbers.

Measured context (2026-12-24, this environment): Leduc-3p has 25,800
information states; CFR+ costs ~4.4 s/iteration and external-sampling
MCCFR reaches NashConv ~0.52 after 300k iterations, so the <=1e-6
convergence criterion of the reconstruction (p.2.4) is NOT met for
Leduc-3p at this budget - that is recorded in the output JSON
(status="converged"/"budget_limited") instead of being masked.  Kuhn-3p
converges far below 1e-5 NashConv within seconds-to-minutes.

Usage:
  python multiplayer_saved.py generate OUT.json --game kuhn_poker --players 3 --iterations 50000
  python multiplayer_saved.py verify OUT.json
"""
import argparse
import json
import sys
import time

import pyspiel


def collect_infosets(game):
    """Map info-state string -> (player, legal actions), via full traversal."""
    infos = {}

    def rec(st):
        if st.is_terminal():
            return
        if st.is_chance_node():
            for a, _ in st.chance_outcomes():
                rec(st.child(a))
            return
        p = st.current_player()
        k = st.information_state_string(p)
        if k not in infos:
            infos[k] = (p, list(st.legal_actions()))
        for a in st.legal_actions():
            rec(st.child(a))

    rec(game.new_initial_state())
    return infos


def strategy_dict(policy, infos):
    """Behavioural strategy per information state: {info: [[action, prob], ...]}."""
    # action_probabilities needs a representative *state*; get_state_policy
    # accepts the info-state string for tabular/CFR policies in this binding.
    out = {}
    for k, (p, actions) in infos.items():
        try:
            d = dict(policy.get_state_policy(k))
        except Exception:
            d = None
        if d is None:
            raise RuntimeError(f"policy has no get_state_policy for {k}")
        out[k] = [[int(a), float(d.get(a, 0.0))] for a in actions]
    return out


def strategy_dict_via_states(game, policy, infos):
    """Fallback extraction through representative states (MCCFR policies)."""
    reps = {}

    def rec(st):
        if st.is_terminal():
            return
        if st.is_chance_node():
            for a, _ in st.chance_outcomes():
                rec(st.child(a))
            return
        p = st.current_player()
        k = st.information_state_string(p)
        reps.setdefault(k, st)
        for a in st.legal_actions():
            rec(st.child(a))

    rec(game.new_initial_state())
    out = {}
    for k, (p, actions) in infos.items():
        probs = policy.action_probabilities(reps[k])
        out[k] = [[int(a), float(probs[a])] for a in actions]
    return out


def tabular_from_saved(saved):
    mapping = {k: [(int(a), float(pr)) for a, pr in v] for k, v in saved["strategy"].items()}
    return pyspiel.TabularPolicy(mapping)


def per_player_gains(game, policy, players, want_actions=False):
    from open_spiel.python.algorithms.exploitability import best_response
    gains, actions = {}, {}
    for p in range(players):
        r = best_response(game, policy, p)
        gains[str(p)] = float(r["best_response_value"] - r["on_policy_value"])
        if want_actions:
            actions[str(p)] = {k: int(v) for k, v in r["best_response_action"].items()
                                if k.split("p")[0].isdigit() or True}
    return gains, actions


def evaluate(game, policy, players, want_gains):
    vals = pyspiel.expected_returns(game.new_initial_state(), policy, -1, True)
    nc = float(pyspiel.nash_conv(game, policy))
    out = dict(expected_returns=[float(v) for v in vals], nash_conv=nc)
    if want_gains:
        gains, actions = per_player_gains(game, policy, players, want_actions=True)
        out["per_player_best_response_gain"] = gains
        out["best_response_actions"] = actions
    return out


def generate(out_path, game_name, players, iterations, solver):
    t0 = time.time()
    game = pyspiel.load_game(game_name, {"players": players})
    if solver == "cfrplus":
        s = pyspiel.CFRPlusSolver(game)
        for _ in range(iterations):
            s.evaluate_and_update_policy()
    elif solver == "mccfr_ext":
        s = pyspiel.ExternalSamplingMCCFRSolver(game)
        for _ in range(iterations):
            s.run_iteration()
    else:
        raise ValueError(solver)
    solve_seconds = time.time() - t0
    policy = s.average_policy()
    infos = collect_infosets(game)
    try:
        strat = strategy_dict(policy, infos)
    except Exception:
        strat = strategy_dict_via_states(game, policy, infos)
    tabular = pyspiel.TabularPolicy({k: [(a, pr) for a, pr in v] for k, v in strat.items()})
    want_gains = game_name == "kuhn_poker"  # python BR traversal is too slow for Leduc-3p here
    ev = evaluate(game, tabular, players, want_gains)
    saved = dict(
        game=game_name, players=players, solver=solver, iterations=iterations,
        solve_seconds=round(solve_seconds, 3),
        num_information_states=len(infos),
        status="converged" if ev["nash_conv"] <= 1e-6 else "budget_limited",
        strategy=strat,
        **ev,
    )
    if not want_gains:
        saved["per_player_best_response_gain"] = None
        saved["notes"] = ("per-player python best-response traversal not run for Leduc-3p "
                          "in this tranche (25800 infosets); total NashConv from C++ pyspiel.nash_conv")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(saved, f, ensure_ascii=False, indent=1)
    print(f"{game_name} players={players} solver={solver} iter={iterations} "
          f"infosets={len(infos)} nash_conv={ev['nash_conv']:.6g} status={saved['status']} "
          f"solve={solve_seconds:.1f}s -> {out_path}")
    return saved


def verify(path):
    saved = json.loads(open(path, encoding="utf-8").read())
    game = pyspiel.load_game(saved["game"], {"players": saved["players"]})
    tabular = tabular_from_saved(saved)
    want_gains = saved.get("per_player_best_response_gain") is not None
    ev = evaluate(game, tabular, saved["players"], want_gains)
    diffs = dict(
        nash_conv_abs_diff=abs(ev["nash_conv"] - saved["nash_conv"]),
        max_expected_return_abs_diff=max(abs(a - b) for a, b in
                                         zip(ev["expected_returns"], saved["expected_returns"])))
    if want_gains:
        diffs["max_gain_abs_diff"] = max(
            abs(ev["per_player_best_response_gain"][str(p)] - saved["per_player_best_response_gain"][str(p)])
            for p in range(saved["players"]))
        assert diffs["max_gain_abs_diff"] < 1e-9, diffs
    assert diffs["nash_conv_abs_diff"] < 1e-9 and diffs["max_expected_return_abs_diff"] < 1e-9, diffs
    print(f"verify OK {path}: {diffs}")
    return diffs


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("generate")
    g.add_argument("out")
    g.add_argument("--game", default="kuhn_poker")
    g.add_argument("--players", type=int, default=3)
    g.add_argument("--iterations", type=int, default=50_000)
    g.add_argument("--solver", choices=["cfrplus", "mccfr_ext"], default="cfrplus")
    v = sub.add_parser("verify")
    v.add_argument("path")
    a = ap.parse_args()
    if a.cmd == "generate":
        generate(a.out, a.game, a.players, a.iterations, a.solver)
    else:
        verify(a.path)


if __name__ == "__main__":
    main()
