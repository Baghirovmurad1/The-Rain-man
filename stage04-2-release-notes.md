# Release v1.0.0 — Stage 04 + Stage 04.2 + KB closure

Date: 2026-12-24. Base: `7e2a10d` (master). Branch:
`arena/287edcba-workspace-supplement`.

## Contents

Stage 04 baseline (`d2b355b`, `ca17620`): 69-test in-repo suite + CI;
Leduc-3p CFR comparison; exact 2-deck blackjack DP (no-peek EV
−0.004925, peek −0.003754); GR-ICM with error control; robust Kelly for
dependent outcomes; process-level ICM validation; KB cards E01–E04.

Stage 04.2 (`ca1ee02`, `d1873a2`, `34d6d1a`, `64c8d62`, `992fc07`,
`d2d25e1`, `c0376b4`):
- Block 1: OpenSpiel 2.0.2/PokerKit 0.7.9 restored (31/31, 11/11 locally);
  SHA-256 CRLF defect fixed; baseline time/memory recorded.
- Block 2: C++ Leduc-3p solver validated vs Python (≤1e-7, ~90×);
  CFR 0.107 @3·10⁵, CFR+ 0.0095 @3·10⁵, DCFR(1.5,0,2) 0.0050 @10⁶,
  DCFR(2,0,2) 0.0070 @3·10⁵, MCCFR-ext 0.86 @3·10⁶ in 6.3 s.
  NashConv 10⁻⁶ unattainable by iteration count (fits 10¹⁴–10²⁴).
- Block 3: split cache/hard-21 shortcut exact but immaterial;
  independent 13-rank check 1.7e-16; single-process EV −0.0049253127,
  234.5 s, 823 MiB.
- Block 4: GMRES reliable, BiCGSTAB not at 1e-12; coarse unit grid
  within 0.001 of the GR limit; boundary conventions fixed.
- Block 5: AIVAT unbiased for any fixed heuristic; variance ratios
  1.6–4.8×; exact heuristic not optimal in our mapping (open, audit F9).
- Block 6: KL-DRO Kelly = 0 for ε≥0.01 (threshold ε\*≈0.007);
  block bootstrap matters ~100× under autocorrelation.
- Block 7: Gilbert counterexample verified in exact rationals;
  2-player theorems hold on 7,560-bet grid; 3-player generalizations
  fail generically (665–803 of 846).

KB closure (`54d2af6`, `fbee7d3`): A33 measured (common-tree benchmark;
TexasSolver turn bug found), A34 audited at the primary source
(80× = vs prior GPU-CFR on A100), B15 closed as undisclosed-by-author
with arithmetic verified, K17 tested on independent shoes (fractional
Kelly unbeaten), B22 attributed to DAS pair decisions in WoO's NDAS
rows (fresh-seed rerun). `open_questions` and `failed_checks` empty.

Naming unification (`c6e3b02`): root README created ("The Rain Man
Project"); stage artifacts renamed to one scheme
(`stage04-2-*` docs, `stage04_2_*` code/results); all references and
SHA-256 manifests updated.

## Verification (24.12.2026, final HEAD)

- `pytest tests -q`: 69 passed (local and in a fresh clean clone).
- `stage2/validate_stage2.py`: OK (38 PS records, 82 scope cards).
- OpenSpiel `cfr_test`: exit 0 (31 tests). PokerKit `test_lookups`:
  11 tests OK.
- Root `SHA256SUMS` and supplement manifest verify completely;
  KB manifest verifies for all files changed by these stages.
- Clean-copy spot reproductions: GR/Gilbert/Kelly outputs identical to
  committed JSONs; blackjack independent check 1.7e-16; C++ CFR
  checkpoints exact. Long Leduc runs (~55 min) and full blackjack DP
  (235 s) not rerun in the clean copy (see stage04-2-replication.md).

## Known limitations

No GPU (GPU-CFR not rerun; freebj not rerun — no Rust toolchain);
CAC2 tags undisclosed by author; WoO strategy table and cut depth
unpublished; no real tournament logs for ICM validation; Leduc-3p
NashConv floor is a CCE, not Nash, in 3-player games.
