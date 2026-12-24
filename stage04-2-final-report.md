# Stage 04.2 — Final Report: Mathematical Verification and Optimization

Branch `arena/287edcba-workspace-supplement` (the requested
`stage04/independent-replay`@`2f54b07` does not exist on the remote; see
audit F4). Baseline: Stage 04 commits `d2b355b`, `ca17620` on `7e2a10d`.
Per-block commits: Block 1 `ca1ee02`, Block 4 `d1873a2`, Block 5 `34d6d1a`,
Block 6 `64c8d62`, Block 7 `992fc07`, Block 3 `d2d25e1`, docs/KB interim
`7358b8e`, Block 2 and final docs in the closing commits.

## 1. Baseline verification

Dependencies restored (OpenSpiel 2.0.2, PokerKit 0.7.9 on Python 3.11);
69/69 in-repo tests pass (22 s, 589 MiB peak); external suites 31/31 and
11/11 pass locally; stage2 validator OK; SHA-256 manifest repaired
(4 CRLF entries, audit F1) and now verifies completely. Baseline accuracy,
timing and memory are recorded in `stage04-2-benchmarks.csv` and
`04_results/stage04_2_baseline.json`. freebj (66 tests) could not be rerun
(no Rust toolchain).

## 2. Leduc-3p

(Numbers from `04_results/stage04_2_leduc3p.json`, C++ solver validated
against the Python implementation to ≥7 digits at checkpoints.)

C++ solver validated against the Python implementation (checkpoints agree
to ≤1e-7; ~90× faster). Long-run table (NashConv / wall time):

| Algorithm | Iterations | NashConv | Wall |
|---|---|---|---|
| CFR | 3·10^5 | 0.107103 | 284 s |
| CFR+ | 3·10^5 | 0.0094793 | 880 s |
| DCFR(1.5,0,2) | 10^6 | 0.00502875 | 1349 s |
| DCFR(2,0,2) | 3·10^5 | 0.00697086 | 407 s |
| DCFR(1.5,0,3) | 3·10^5 | 0.00765066 | 405 s |
| LCFR | 3·10^5 | 0.0484297 | 272 s |
| MCCFR-ext | 3·10^6 | 0.859837 | 6.3 s |

Vanilla CFR stagnates (post-30k slope −0.04); CFR+/DCFR reach
~0.005–0.01. Decay fits (exponents 0.42–0.45 for CFR+/DCFR) extrapolate
to 10^14–10^15 iterations for NashConv 1e-6, i.e. the target is
unattainable by iteration count, and in a 3-player game CFR's average
profile is guaranteed only to reach a CCE, not a Nash equilibrium
(audit F8). Best-response pruning at ε≥1e-4 makes the NashConv estimate
negative (invalid measurement); regret pruning saves time only at
thresholds that destroy accuracy.

## 3. Blackjack DP

Exact two-deck DP (2D H17 DAS): no-peek EV −0.0049253127 (unchanged),
single-process time 234.5 s, peak RSS 823 MiB. Independent 13-rank
reimplementation agrees to 1.7e-16 on non-pair hands. The split-hand cache
and hard-21 shortcut are exact but immaterial (0 cache hits; <3% time):
the bottleneck is the number of distinct shoe compositions in dealer
playouts (cache capped at 1.5M entries, 55.8M misses). Suits/symmetry are
already exploited by rank aggregation (10 types).

## 4. GR-ICM

Direct sparse solve with refinement remains the reference (residuals
~1e-14). GMRES matches it; BiCGSTAB does not reach 1e-12 on the small
system. Adaptive discretization is unnecessary: at proportions 5:3:2 the
coarsest unit grid is already within 0.001 of the refined limit.
Permutation invariance exact to 7e-15; boundary conventions fixed (F5–F7).

## 5. AIVAT

Unbiased for any fixed heuristic (verified at n=2·10^5); variance ratios
1.6–4.8× depending on heuristic and on whether the opponent's strategy is
known. Cross-fitting removes most same-sample bias in a 20-replication
test (−0.031 → −0.005 mean bias) at higher variance. The exact heuristic
is not optimal under our partition mapping — an open formulation issue
(F9), reported as such rather than tuned post hoc.

## 6. Robust Kelly

CVaR cap 0.15 does not bind on the uncertainty rectangle; cap 0.02 does.
KL-DRO collapses to zero fraction for ε ≥ 0.01 with an analytic threshold
ε* ≈ E[S]²/(2Var(S)). Regime switching punishes stationary plug-in
formulas in the bad regime; the rectangle-robust fraction stays
near-flat. Block bootstrap: iid resampling underestimates drawdown risk
by two orders of magnitude under autocorrelation (0.07% vs 12.8%);
length-100 blocks still underestimate (7.3%).

## 7. ICM and Gilbert theorems

Gilbert's counterexample reproduced in exact rationals (matches his
table). Exhaustive small grids: Theorem 1/2 sign patterns hold without
exception for two-player fair bets (7,560 bets); their three-player
generalizations fail generically for participants (665–803/846) and
rarely for bystanders (14/846, satellite only). Process-level ICM
validation extended to satellite and asymmetric configurations: ICM
coverage fails systematically, exact GR covers, PL control covers at the
nominal rate. Real tournament-log validation remains unavailable.

## Errors found and fixed

F1 SHA-256 CRLF entries; F5 ICM 0/0 remainder; F6 GR zero-stack guard;
F7 spsolve single-column shape; F14 exporter edge misalignment (caught by
checkpoint cross-validation before any long run was trusted).

## Computational limits

2 CPU / 3.9 GiB, no GPU, Python-side blackjack DP is state-count-bound;
Leduc NashConv 10^-6 is not attainable by iteration count (Block 2 fit)
and not guaranteed by theory in 3-player games (F8). freebj and real
tournament data remain external.

## Pareto summary

| Method | Accuracy | Speed | Memory | Robustness | Impl. complexity |
|---|---|---|---|---|---|
| Python CFR (Stage 04) | ref | 1× | low | — | low |
| C++ CFR suite | identical (≥7 digits) | ~90× | low | — | medium |
| DP per-upcard subprocess | exact | 252 s total | 704 MiB peak | — | medium |
| DP single process | exact (same EV) | 235 s | 823 MiB | cache-capped | low |
| GR direct sparse | residual 1e-14 | 0.15 s (66 st.) | low | high | low |
| GR GMRES | residual 1e-11 | similar | low | medium | low |
| ICM exact rational | exact | <0.01 s | low | convention at 0 | low |

## Deliverables

`stage04-2-progress.md`, `stage04-2-mathematical-audit.md`,
`stage04-2-experimental-report.md`, `stage04-2-benchmarks.csv`,
`stage04-2-replication.md`, this file, root `SHA256SUMS` (stage files +
code/results), KB cards E05–E09 (+ Block 2 card), per-block commits on
`arena/287edcba-workspace-supplement`.
