# Stage 04.2 — Experimental Report

Environment: Python 3.11.2, numpy 2.4.6, scipy 1.17.1, g++ 12.2, 2 CPU,
3.9 GiB RAM, no GPU. Fixed seeds throughout (stated per experiment).
Numbers below are in `stage04-2-benchmarks.csv`.

## Block 1 — Baseline (DONE)

- `open_spiel==2.0.2` and `pokerkit==0.7.9` installed (cp311 wheels).
- OpenSpiel `cfr_test`: 31/31 OK (8.0 s). PokerKit `test_lookups`: 11/11 OK
  (41.8 s). In-repo suite: 69/69 (22.2 s, peak RSS 589 MiB).
- `validate_stage2.py`: OK. SHA-256 manifest: 4 CRLF/LF mismatches found and
  fixed (audit F1); now verifies fully.
- Deterministic replays: exact ICM vs recorded block max delta 3.6e-15;
  Leduc CFR@100 NashConv 0.921446 (recorded 0.9214).
- freebj suite (66 tests) not rerun — no Rust toolchain available.

## Block 2 — Leduc-3p (DONE)

A C++ port of the Python CFR suite (`leduc3p_cfr.cpp`, tree exported by
`export_leduc3p.py`) reproduces the Python checkpoints to ≥7 digits
(CFR@100 0.9214463741; CFR+@100 0.4173445527; DCFR@100 0.2177092226) at
~90× speed. Long runs (up to 10^6 full-tree iterations, 3·10^6 MCCFR) are in
`04_results/stage04_2_leduc3p.json` (runner: `run_stage04_2_leduc.py`).

Final long-run results (NashConv; wall time is for the C++ binary):

| Algorithm | Iterations | NashConv | Wall | Fitted exponent | Est. iters to 1e-6 |
|---|---|---|---|---|---|
| CFR | 3·10^5 | 0.107103 | 284 s | 0.26 (slope −0.04 after 30k) | ~10^24 |
| CFR+ | 3·10^5 | 0.0094793 | 880 s | 0.45 | ~2·10^14 |
| DCFR(1.5,0,2) | 10^6 | 0.00502875 | 1349 s | 0.42 | ~7·10^14 |
| DCFR(2,0,2) | 3·10^5 | 0.00697086 | 407 s | 0.44 | ~1·10^14 |
| DCFR(1.5,0,3) | 3·10^5 | 0.00765066 | 405 s | 0.42 | ~4·10^14 |
| LCFR | 3·10^5 | 0.0484297 | 272 s | 0.35 (NC rises after 30k) | ~5·10^17 |
| MCCFR-ext | 3·10^6 | 0.859837 | 6.3 s | 0.27 | ~10^27 |

- Vanilla CFR plateaus: NashConv 0.1655 @10^3 → **0.1071 @3·10^5**
  (fitted global exponent 0.26, but the post-30k log-log slope is −0.04).
  The average profile converges only to a CCE in 3-player games (audit
  F8); the 10^-6 target is unattainable by iteration count for every
  algorithm tested (fits give 10^14–10^27 iterations).
- CFR+/DCFR reach ~0.005–0.01, below the external 0.040521 reference:
  DCFR(2,0,2) is best per iteration (0.00697 @3·10^5, 407 s). DCFR(1.5,0,2)
  reaches the lowest absolute value by running to 10^6 iterations.
- Best-response reach pruning is unsafe at ε ≥ 10^-4 (NashConv estimate
  goes negative: −0.0043 at 10^-4, −0.223 at 10^-3) because pruned subtrees
  are valued at the leaf payoff; ε=10^-6 is accurate but saves ~3% time.
- Full-traversal regret pruning (surrogate zero-increment) at threshold 10
  cuts time ~2× but degrades NashConv 0.166 → 0.433 @10^3; threshold 100 is
  nearly free of effect and saves nothing. Not recommended.

(Final table values are taken from `stage04_2_leduc3p.json`; see
stage04-2-final-report.md §2.)

## Block 3 — Blackjack DP (DONE)

- Optimizations: split-hand EV cache and hard-21 shortcut added to
  `blackjack2deck_dp.py`. Effect is negligible where it matters: A-upcard
  contribution identical (−0.029302), 49.2 s vs 50.4 s baseline (within
  cross-load noise); split cache records **0 hits** in a full game — split
  contexts are unique because the shoe composition differs each time.
- Independent implementation (`blackjack_naive_check.py`, 13 ranks, tuple
  compositions, separate recursion) agrees with the optimized DP on 10
  non-pair initial hands to **1.7e-16**.
- Single-process full game: EV −0.0049253127 in 234.5 s, peak RSS **823 MiB**
  (Stage 04 needed per-upcard subprocesses only because of an unbounded
  `total_cards` cache, now removed). The dealer-play cache saturates its
  1.5M-entry cap (55.8M misses with evictions) — the binding resource is
  distinct shoe compositions in dealer playouts, not Python overhead.
- EVs unchanged by all optimizations (spot values identical to Stage 04).

## Block 4 — GR-ICM numerics (DONE)

- Direct sparse solve + one refinement step: max residual ~1e-14.
- GMRES (tol 1e-12): converges, residual ~1.2e-11, agrees with direct to
  ~2e-11. BiCGSTAB fails to reach 1e-12 on (5,3,2) (residual 3.6e-7) —
  direct/GMRES preferred.
- Permutation invariance holds to ~7e-15. Boundary: single player → first
  prize in both models; payouts shorter than the field → zeros beyond;
  zero stacks: ICM symmetric-limit convention (audit F5), GR rejects (F6).
- Unit scaling for proportions 5:3:2, payouts 70/30/0: GR values at
  N=1,2,5,10,20 are already within 0.001 of the limit
  (45.9017, 32.2750, 21.8233). Adaptive discretization/coarsening is
  therefore unnecessary for accuracy here; the coarse unit solve is exact
  enough. Richardson fit hits the exponent grid boundary (p→3), i.e.
  convergence is faster than the model family resolves.

## Block 5 — AIVAT (DONE)

Implementation: imaginary-observation base over action signatures +
infoset player corrections + chance corrections (Burch et al. 2018),
player 0 payoff, uniform σ, Leduc-3p tree. n=50,000 trajectories.

| Heuristic u | sd (raw 5.1506) | bias ± se | variance ratio |
|---|---|---|---|
| exact V | 3.5188 | +0.0061 ± 0.0157 | 2.1× |
| V + U(−0.5,0.5) | 3.5715 | +0.0074 ± 0.0160 | 2.1× |
| V + U(−2,2) | 3.9700 | +0.0111 ± 0.0178 | 1.7× |
| 0 (base only) | 3.1347 | +0.0104 ± 0.0140 | 2.7× |
| 0.5·V | 2.3567 | +0.0082 ± 0.0105 | 4.8× |

- Unbiasedness for any fixed u confirmed at n=2·10^5 (bias +0.0019 ± 0.0078).
- Unknown opponent (player 2 excluded from Pa): ratios 1.6–3.7×.
- Cross-fitting (20 reps, n=2000): same-sample fit mean bias −0.031
  (sd 0.097) vs cross-fit −0.005 (sd 0.144). Cross-fitting removes most of
  the mean bias at a variance cost; evidence is modest at this size.
- The exact heuristic is *not* optimal in this partition mapping (audit F9):
  the paper's near-zero-variance regime was not reproduced. Computational
  cost per trajectory after precomputation is negligible; precomputation
  (correction tables over 4,203 infosets) dominates setup.

## Block 6 — Robust Kelly, dependent outcomes (DONE)

- CVaR-constrained (rectangle p∈[0.508,0.57], ρ≤0.5): cap 0.15 does not
  bind (f=0.0113 ≈ robust-rectangle f=0.0115, worst CVaR95 0.0228);
  cap 0.02 binds mildly (f=0.0088).
- KL-DRO: f = 0.058 (ε=0.001), 0.035 (ε=0.003), **0 for ε ≥ 0.01**. The
  collapse threshold ε* ≈ E[S]²/(2 Var(S)) ≈ 0.007 is where the KL ball
  first contains a negative-mean law (audit F13).
- Regime switching (p_t ∈ {0.49, 0.55} Markov): plug-in grows −0.0034/bet
  overall (−0.0070 in the bad regime); robust rectangle stays ≥ −0.0003 in
  both regimes. KL-DRO(0.003) still loses −0.0013/bet in the bad regime —
  its ambiguity set is centred on a stationary empirical law.
- Block bootstrap on an autocorrelated (ρ=0.6) series, P(min W < 0.5) for
  the robust fraction: iid bootstrap 0.07%, blocks of 5/20/100:
  4.1% / 6.0% / 7.3%, truth (direct Markov sim) 12.8%. Block length
  matters by two orders of magnitude; even length-100 blocks underestimate.

## Block 7 — ICM and Gilbert theorems (DONE)

- Gilbert's satellite counterexample verified in exact fractions:
  initial (0.995175, 0.525595, 0.525595, 0.953634) → after
  (0.991377, 0.531560, 0.531560, 0.945503); Δ = (−0.003798, +0.005965,
  +0.005965, −0.008131). Matches his 4-decimal table.
- Two-player fair bets, exhaustive small grid (stacks sum ≤ 12, six payout
  structures, 1,260 bets each): **zero violations** of Theorems 1–2.
  Degenerate structures (equal payouts, winner-take-all) give Δ=0 exactly.
- Three-player fair bets (4 players, stacks sum ≤ 14, 846 bets per
  structure): some participant gains in 803/846 (satellite), 665/846
  (70/30), 791/846 (50/30/20) — the generalised Theorem 1 fails
  generically. Bystander losses: 14/846, satellite only.
- Extra ICM validation (100k GR-process tournaments): satellite (4,3,2,1)
 @[1,1,1,0] and asymmetric (8,1,1)@[70,30,0]: ICM fails coverage for all
  players, exact GR covers all, PL control covers all. One config showed a
  ~2σ coverage fluke at n=10^5, resolved at n=4·10^5 (z < 0.7).
- No real tournament logs are available in the sandbox; empirical
  validation remains process-level (Kim 2025 data not accessible here).
