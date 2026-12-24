# Third-party material and external tools

This repository's own code and results are under the MIT License (see
`LICENSE`). The items below are **not** covered by MIT.

| Component | Status in this repo | License / notes |
|---|---|---|
| TexasSolver console branch (`02c8021`) + patch `Desktop_organized_supplement/04_results/texassolver_console_46_to_44.patch` | **Not vendored.** Only the patch file is stored here; the base tree must be obtained upstream and the patch applied to it. The patch is a derivative work of TexasSolver. | AGPL-3.0 (see upstream TexasSolver). Treat the patch and any binary built with it as AGPL-covered. |
| freebj (Rust blackjack engine, commit `91e9294`) | **Not vendored.** Used externally by `b22_scripts/trace.sh` (`$FREEBJ`) for card-by-card comparison with `b22_engine`. | See upstream freebj repository. |
| OpenSpiel (`open_spiel==2.0.2`), PokerKit, CVXPY, PyTorch, dm-tree, absl-py, ml-collections, psutil | Python dependencies only (`requirements.txt` / `pyproject.toml`), not vendored. | Respective upstream licenses (OpenSpiel: Apache-2.0). |
| Wizard of Odds basic-strategy tables / rule-variation numbers | Used as published reference values and strategy charts (GIF tables) encoded in `b22_engine.cpp`; numbers are cited as `wizardofodds.com/...` in reports. | Factual/reference data from the website; not redistributed as a copy of the site. |
| arXiv abstracts (`Desktop_organized_supplement/07_archives_and_manifests/arxiv_abstracts_supplement.json`) | Stored metadata/abstract excerpts used for claim evidence levels. | Abstracts belong to the respective papers; see `stage2/` claim statuses for what was actually read (mostly abstracts only). |
| `stage2/input/*` | Archived Stage-01/02 inputs (PS index, scope cards), kept byte-identical including CRLF/BOM. | Project inputs; historical snapshots. |
| `poker-knowledge/sources/*.pdf` | Four primary-source PDFs supplied by the project owner (Pluribus supplement, AIVAT/AAAI, Diaconis–Ethier, Kim 2025), stored for claim verification; see `poker-knowledge/sources/README.md` for provenance and per-file license notes. | **Not MIT.** Publisher/author manuscripts (Kim arXiv PDF: CC BY 4.0 per its metadata). Check redistribution rights before publishing beyond this repository's research use. |

If you redistribute a built TexasSolver binary from this patch, you must comply
with AGPL-3.0 for that binary. Everything else in this repository remains MIT.
