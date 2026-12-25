# Stage 04.2 — Mathematical Audit

Scope: claims inherited from Stage 04 (branch commits `7e2a10d`…`ca17620`)
and from the pre-existing corpus, re-examined in Blocks 1–7. Each finding is
labelled: **confirmed** (independently recomputed), **corrected** (was wrong
or imprecise; fixed), **open** (cannot be settled with available resources).

## F1. SHA-256 manifest line endings — corrected

`Desktop_organized_supplement/00_admin/SHA256SUMS.txt` contained four CSV
entries whose hashes did not match the files. Diagnosis: the recorded hashes
were computed on CRLF content; the repository stores LF. Content was
identical modulo line endings (verified by hashing the CRLF-converted bytes).
Fix: entries updated to LF hashes; `.gitattributes` pins `eol=lf`. Manifest
now verifies 72/72 (74 entries after Stage 04.2 additions).

## F2. Knowledge-base numeric controls are not recomputable from this branch — open

`poker-knowledge/state.json` stores six controls (P1, P2, B1, B2, K1, K2) with
`passed: true`, and `README.md` references `code/find.py`, `code/validate.py`,
`code/run_all.py`. None of these exist on this branch. The controls therefore
function as recorded assertions, not as runnable checks. The 69-test suite
(`tests/`) re-derives the reachable quantities (ICM block, solver benchmark
shape, RCK value, counting comparison) from stored artifacts and code.

## F3. "69 tests" provenance — corrected

No artifact named or counting 69 tests existed before Stage 04. The external
suites referenced in COMPLETION_REPORT total 108 (OpenSpiel 31 + PokerKit 11
+ freebj 66). Stage 04 built a 69-test in-repo suite; Block 1 reran it plus
the two available external suites (31/31, 11/11) locally. freebj (66) remains
unrerun: no Rust toolchain in the sandbox.

## F4. Branch/base specified for Stage 04.2 does not exist — recorded

Requested branch `stage04/independent-replay` at base `2f54b07` is absent from
the remote (verified by fetch). `origin/master` (b452896) is a reorganization
merge from a parallel session; merging it here would rename the Stage 04
layout mid-flight. Work continued on the session branch carrying Stage 04.
The baseline NashConv 0.040521 in the task statement appears nowhere in this
repository or on `origin/master`; it is treated as an external reference
value. Block 2 results are compared against it as such.

## F5. ICM zero-stack boundary — corrected (convention made explicit)

The rational ICM recursion divides by the remaining stack total. When all
remaining players hold zero (possible after a bet busts a player and the
sole chip holder takes a place), the recursion is 0/0. `icm_exact.py` now
uses the symmetric limit: zero-stack players split the remaining place
payouts equally. This convention affects only bets that bust a player.

## F6. GR process undefined at zero stacks — corrected (guard)

The chip-transfer transition requires every stack ≥ 1 unit. `gr_icm` (and the
exact-fraction solver) now raise `ValueError` on zero/negative stacks instead
of wandering into negative-stack states.

## F7. Single-player GR shape bug — corrected

`scipy.sparse.linalg.spsolve` returns a 1-D array for a single RHS column,
which broke `gr_icm([5], …)`. Results are reshaped to the RHS shape.

## F8. Leduc-3p CFR: no Nash convergence guarantee in 3-player games — confirmed, quantified in Block 2

CFR's guarantee is regret → 0, hence convergence of the average profile to
the set of coarse correlated equilibria (CCE) in general multiplayer games.
NashConv (distance to Nash best responses) need not vanish. Empirically in
Block 2, vanilla CFR's NashConv decays extremely slowly between 10^3 and
3·10^5 iterations (0.1655 → 0.1071, fitted exponent ≈ 0.08), i.e. the
average profile approaches a CCE-like limit far from any Nash equilibrium,
or converges to Nash at a rate that makes 10^-6 unattainable. The Stage 04
statement "DCFR best" remains true at matched iteration counts ≤ 10^3, but
must not be read as convergence to equilibrium.

## F9. AIVAT mapping on Leduc-3p — open (formulation mismatch)

The implemented estimator (imaginary-observation base over action
signatures + infoset/chance corrections in the sense of Burch et al. 2018)
is unbiased for any fixed heuristic (verified at n=2·10^5: bias
+0.0019 ± 0.0078) and reduces variance 2–5×, but the exact-value heuristic
does not outperform a scaled heuristic (sd 3.52 vs 2.36 at scale ½), contrary
to the near-zero-variance behaviour reported for the paper's partition
definitions. The discrepancy is attributable to the partition/base mapping
(infoset partitions vs the paper's observation partitions); resolving it
requires implementing the paper's partition construction literally. This is
recorded as an open formulation issue, not as a refutation of AIVAT.

## F10. Blackjack DP peek convention — confirmed and quantified

Stage 04's exact EV (−0.004925, no-peek) vs WoO (−0.00398): the peek variant
(−0.003754) isolates the convention effect. Remaining +0.00023 is attributable
to split-hand composition independence, an explicit modelling assumption of
the DP, not an arithmetic error (independent 13-rank reimplementation agrees
to 1.7e-16 on non-pair hands, Block 3).

## F11. Harville (1973) vs ICM attribution — confirmed (pre-existing)

Harville's article concerns horse-racing place probabilities; ICM is the
same Plackett–Luce-style recursion applied to chip stacks. Kept from
`05_resources_markdown/harville_icm_status.md`; no change.

## F12. Gilbert theorems — confirmed exactly; generalizations fail generically

Block 7: Gilbert's satellite counterexample reproduced in exact rational
arithmetic (matches his 4-decimal table). Grid search over 7,560 two-player
fair bets (small stacks, six payout structures) found zero violations of
Theorems 1–2 where their hypotheses hold; degenerate structures (all places
paid equally, winner-take-all) give exactly zero deltas, as linearity
requires. For three-player fair bets the generalised Theorem 1 fails in
665–803 of 846 small configurations per payout structure (some participant
gains), while generalised Theorem 2 (bystander loses) is rare: 14/846,
satellite structure only. Gilbert's "counterexamples are unusual" remark
applies to the bystander statement, not to participant gains.

## F13. KL-DRO Kelly collapse threshold — new boundary result

For the two-bet block with empirical distribution from p̂=0.55, the KL-DRO
fraction is 0 for ε ≥ 0.01 but positive (0.058, 0.035) for ε = 0.001, 0.003.
Analytically, the threshold is where the KL ball first contains a
negative-mean distribution: ε* ≈ E[S]²/(2·Var(S)) ≈ 0.007. Same mechanism
as the hypergeometric DRO collapse to 0 found in Stage 04.

## F14. Exporter alignment bug (Stage 04.2 tooling) — corrected

The first version of `export_leduc3p.py` misaligned the action column
(board chance nodes have empty action lists in the Python tree). Detected by
checkpoint mismatch vs Python (CFR@100: 3.23 vs 0.921446) and fixed by
emitting exactly one action/probability per edge. After the fix the C++
solver reproduces all Python checkpoints to ≥7 digits.
