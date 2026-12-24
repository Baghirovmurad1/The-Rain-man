# Stage 04.2 — Progress Log

Branch: `arena/287edcba-workspace-supplement` (session branch; the requested
`stage04/independent-replay` at base `2f54b07` does not exist on the remote —
verified by `git fetch` 2026-12-24; remote branches are `master` (b452896,
reorganization merge, not merged here to preserve Stage 04 continuity) and this
branch). Work proceeds on the actual state of this branch (Stage 04 commits
`d2b355b`, `ca17620`, PR #2 open).

Environment: Debian, Python 3.11.2, numpy 2.4.6, scipy 1.17.1, pytest 9.2.0,
g++ 12.2, 2 CPU, 3.9 GiB RAM, no GPU.

## Block 1 — Baseline verification: DONE

- Dependencies restored incl. OpenSpiel: `open_spiel==2.0.2` (cp311 wheel),
  `pokerkit==0.7.9`.
- External suites rerun locally: OpenSpiel `cfr_test` — **31/31 OK** (8.0 s);
  PokerKit `test_lookups` — **11/11 OK** (41.8 s). freebj (66) not rerun: no Rust
  toolchain in sandbox.
- In-repo suite: **69/69 passed** (22.2 s, peak RSS of test process tree
  589 MiB). See `04_results/stage04_2_baseline.json`.
- Validators: `stage2/validate_stage2.py` OK (38 PS records, 82 scope cards).
- **SHA-256 finding F1:** 4 CSV entries in `00_admin/SHA256SUMS.txt` failed.
  Root cause: recorded hashes were computed on CRLF content; files in git are
  LF. Manifest entries updated to LF hashes; `.gitattributes` pins `eol=lf`
  for `*.csv/*.jsonl/*.txt`. Manifest now verifies 72/72.
- Deterministic replays match records byte-value: CFR@100 NashConv 0.921446
  (recorded 0.9214), exact ICM max delta vs recorded block 3.6e-15.
- Baseline 0.040521 named in the task was **not found** anywhere in this
  repository or on `origin/master` (searched); treated as an external target
  value, see Block 2.
- `poker-knowledge/state.json` numeric controls (P1,P2,B1,B2,K1,K2) carry only
  `passed` flags; the referenced `code/find.py|validate.py|run_all.py` are
  absent from this branch, so those controls are not independently
  recomputable here (finding F2, carried to the audit).

Baseline timings/RSS are in `stage04-2-benchmarks.csv` (rows prefixed
`baseline_`).

## Block 2 — Leduc-3p optimization: DONE (C++ long runs; best NashConv 0.0050 @1M DCFR; 1e-6 unattainable, see experimental report)
## Block 3 — Blackjack DP: DONE (commit d2d25e1; see stage04-2-experimental-report.md)
## Block 4 — GR-ICM numerics: DONE
## Block 5 — AIVAT: DONE (variance ratios 1.6–4.8x; formulation mismatch open, audit F9)
## Block 6 — Robust Kelly extensions: DONE (CVaR non-binding at cap .15; KL-DRO threshold eps*~0.007; bootstrap blocks matter)
## Block 7 — ICM / Gilbert theorems: DONE (exact verification; 2p grid 0 violations; 3p generalizations fail generically)

KB cards E05–E09 added; Block 2 card follows the long runs.
