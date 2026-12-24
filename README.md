# The Rain Man Project

Mathematical research workspace on game theory for poker and blackjack:
CFR-family solvers (own implementations plus OpenSpiel/PokerKit),
the exact two-deck blackjack dynamic program, ICM and Gambler's-ruin
equities for tournament payouts, robust Kelly staking under dependent
outcomes, and a curated knowledge base (`poker-knowledge/`, 106 cards).

## Naming convention (unified 24.12.2026)

Stage-managed artifacts follow one scheme; historical archives keep
their original layout and are mapped here rather than renamed.

| Artifact kind | Convention | Location |
|---|---|---|
| Stage reports | `stage04-2-<topic>.md`, `stage04-2-benchmarks.csv` | repository root |
| Stage code | `stage04_2_<topic>.py` | `Desktop_organized_supplement/03_code/` |
| Stage results | `stage04_2_<topic>.json` | `Desktop_organized_supplement/04_results/` |
| KB-closure artifacts | `kb_<topic>.*` | `03_code/`, `04_results/` |
| Other experiments | topic names (`leduc3p_cfr.*`, `icm_exact.py`, …) | `03_code/`, `04_results/` |
| Knowledge base | lowercase topic files + `knowledge.jsonl` | `poker-knowledge/` |
| Historical archive (unchanged) | `00_admin/`, `01_reports/`, `05_resources_markdown/`, `07_archives_and_manifests/`; `stage2/`; `uploads/` | as-is |

## Stage 04.2 — status: complete

Mathematical verification and optimization, Blocks 1–7, each fixed as a
separate commit. Deliverables at the repository root:

- [stage04-2-progress.md](stage04-2-progress.md) — per-block log
- [stage04-2-mathematical-audit.md](stage04-2-mathematical-audit.md) — findings F1–F14
- [stage04-2-experimental-report.md](stage04-2-experimental-report.md) — per-block numbers
- [stage04-2-benchmarks.csv](stage04-2-benchmarks.csv) — machine-readable metrics
- [stage04-2-replication.md](stage04-2-replication.md) — exact commands, clean-copy record
- [stage04-2-final-report.md](stage04-2-final-report.md) — synthesis vs baseline
- [stage04-2-release-notes.md](stage04-2-release-notes.md) — v1.0.0 release notes

Headline results: Leduc-3p best NashConv 0.0050 (DCFR @10⁶ iterations;
10⁻⁶ is unattainable by iteration count and not guaranteed in 3-player
games); exact 2-deck blackjack EV −0.0049253127 (234 s, 823 MiB,
independent implementation agrees to 1.7e-16); GR-ICM numerics and
boundary conventions verified; AIVAT variance ratios 1.6–4.8×; KL-DRO
Kelly collapse threshold ε\*≈0.007; Gilbert's ICM counterexample
verified in exact rationals; KB questions A33/A34/B15/K17 resolved and
the B22 check attributed (see `poker-knowledge/` cards and
`Desktop_organized_supplement/04_results/kb_resolution_2026-12-24.md`).

## Verification

```bash
pip install -r requirements-ci.txt
python -m pytest tests -q                                   # 69 passed
python stage2/validate_stage2.py                            # OK Stage 02
(cd Desktop_organized_supplement && sha256sum -c 00_admin/SHA256SUMS.txt)
sha256sum -c SHA256SUMS
```

External suites (optional, need `open_spiel`/`pokerkit`):
`python -m open_spiel.python.algorithms.cfr_test` (31 tests) and
`python -m unittest pokerkit.tests.test_lookups` (11 tests).
Full replication commands per block: [stage04-2-replication.md](stage04-2-replication.md).

## Release

v1.0.0 (draft) covers Stage 04, Stage 04.2 and the KB closure.
Notes: [stage04-2-release-notes.md](stage04-2-release-notes.md).
