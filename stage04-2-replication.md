# Stage 04.2 — Replication Guide

Environment used for everything below: Debian, Python 3.11.2, numpy 2.4.6,
scipy 1.17.1, pytest 9.2.0, open_spiel 2.0.2, pokerkit 0.7.9, g++ 12.2,
2 CPU, 3.9 GiB RAM, no GPU. All stochastic experiments use fixed seeds
(stated per experiment). Single-threaded BLAS recommended:
`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`.

## Block 1 — baseline

```bash
pip install -r requirements-ci.txt
pip install open_spiel==2.0.2 pokerkit==0.7.9
python -m pytest tests -q                                   # 69 passed (~23 s)
python -m open_spiel.python.algorithms.cfr_test             # 31 OK (~8 s)
python -m unittest pokerkit.tests.test_lookups              # 11 OK (~42 s)
python stage2/validate_stage2.py                            # OK Stage 02
cd Desktop_organized_supplement && sha256sum -c 00_admin/SHA256SUMS.txt
python 03_code/stage04_2_baseline.py ../04_results/stage04_2_baseline.json
```

## Block 2 — Leduc-3p (C++)

```bash
g++ -O3 -std=c++17 -o /tmp/leduc3p_cfr Desktop_organized_supplement/03_code/leduc3p_cfr.cpp
python Desktop_organized_supplement/03_code/export_leduc3p.py /tmp/leduc3p_tree
/tmp/leduc3p_cfr /tmp/leduc3p_tree cfr 100 20261224 100
# -> 100,0.9214463741,...  (matches the Python implementation)
/tmp/leduc3p_cfr /tmp/leduc3p_tree dcfr 1000000 20261224 1.5 0.0 2.0 100 1000 10000 100000 1000000
python Desktop_organized_supplement/03_code/run_stage04_2_leduc.py \
    --out Desktop_organized_supplement/04_results/stage04_2_leduc3p.json   # full plan (~1 h)
```

## Block 3 — blackjack DP

```bash
python Desktop_organized_supplement/03_code/blackjack_naive_check.py     # max diff 1.7e-16
python Desktop_organized_supplement/03_code/stage04_2_blackjack_memory.py        # EV -0.0049253127, ~235 s, 823 MiB
python Desktop_organized_supplement/03_code/run_blackjack2deck.py \
    --out Desktop_organized_supplement/04_results/blackjack2deck_dp.json # per-upcard subprocesses
```

## Block 4 — GR-ICM numerics

```bash
python Desktop_organized_supplement/03_code/gr_icm_scaling.py \
    Desktop_organized_supplement/04_results/stage04_2_gr_icm.json
```

## Block 5 — AIVAT

```bash
python Desktop_organized_supplement/03_code/aivat_experiment.py \
    --out Desktop_organized_supplement/04_results/stage04_2_aivat.json --n 50000 --reps 20
```

## Block 6 — robust Kelly extensions

```bash
python Desktop_organized_supplement/03_code/kelly_robust2.py \
    Desktop_organized_supplement/04_results/stage04_2_kelly.json
```

## Block 7 — Gilbert / ICM

```bash
python Desktop_organized_supplement/03_code/gilbert_search.py \
    Desktop_organized_supplement/04_results/stage04_2_gilbert.json
```

## Clean-copy verification

Clone the branch into a fresh directory, create a venv, install the pinned
dependencies, and run the Block 1 commands; then spot-check Blocks 2–7
commands above. Expected: identical deterministic outputs (CFR checkpoints,
ICM/GR values, DP spot EVs, Gilbert fractions).

## Verification record (24.12.2026, at commit c8a9679)

Fresh clone plus a fresh venv installed from `requirements-ci.txt`
(numpy 2.4.6, scipy 1.17.1, pytest 9.2.0):

- `pytest tests -q`: 69 passed.
- Root `SHA256SUMS` and the supplement manifest verify completely.
- `gr_icm_scaling.py`: identical to the committed JSON except `time_s`
  leaves. `gilbert_search.py` and `kelly_robust2.py`: byte-identical
  results (0 differing leaves, timing fields excluded).
- `blackjack_naive_check.py`: max |diff| 1.665e-16, as recorded.
- C++ solver rebuilt from source: CFR@100 NashConv 0.9214463741,
  DCFR(1.5,0,2)@1000 0.09259815544 — both reproduced exactly.

Not rerun in the clean copy: the long Leduc runs (~55 min total) and the
full single-process blackjack DP (235 s); their inputs (tree exporter,
solver source, fixed seeds) are preserved above.
