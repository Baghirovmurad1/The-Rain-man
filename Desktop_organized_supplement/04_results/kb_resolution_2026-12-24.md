# KB open items resolved (24.12.2026)

Closure of A33, A34, B15, K17 and the failed B22 check. KB cards updated in
`poker-knowledge/knowledge.jsonl`; `state.json` now has
`open_questions=[]`, `failed_checks=[]`. Remainders that evidence cannot
close are stated per item.

## A33 → воспроизведено экспериментом

Common-tree solver benchmark (Kuhn/Leduc/river/turn), one evaluator, one
machine: `solver_comparison.md`, `solver_benchmark.csv/json`,
`03_code/run_solver_benchmark.py` (2026-12-23). Own DCFR fastest on Leduc
to exploitability 0.002 (0.155 s), own CFR+ fastest on turn (0.113 s),
OpenSpiel C++ CFR+ fastest on Kuhn. Found and patched a TexasSolver
normalization bug on turn (divides by 46 instead of 44; reports 0.0254%
of pot, true 0.365%). Python/C++ parity on Leduc-3p from Stage 04.2
(`stage04_2_leduc3p.json`, ≤1e-7, ~90×). Remainder: no full-NLHE comparison.

## A34 → сверено с первоисточником

arXiv:2609.11923 (Li & Huang, 10 Sep 2026) abstract: 29.8–80.4× vs the
fastest prior GPU CFR **on the same A100** across eight games; 14–258× vs
CPU LiteEFG on the four largest games only; compiled representation alone
2.2–51.1× on 8 CPU threads; tree construction and CUDA-graph capture
"pay for themselves within the first solve". Repo `lbn187/GPU-CFR`
(inspected 24.12.2026): `benchmarks/lifecycle_bench` separates
build/warm-up/capture/reset; main protocol (Table 10) uses 20 independent
processes for graph/eager/compiled-CPU. Independent rerun not performed:
no NVIDIA GPU in this environment and the code is built for CPython 3.9
ABI. The card's "80×" is therefore a GPU-vs-GPU figure, not vs CPU.

## B15 → сверено с первоисточником

CAC2 tags are not public: the author page states "the tags employed in
the CAC2 system are not publicly accessible"
(https://www.qfit.com/CAC2BlackjackStrategy.htm, checked 24.12.2026).
Author's graph (6D S17 DOA DAS SPA1 SPL3 NS, 4.5/6): spread 1–12 CAC2
23.76 vs Hi-Lo 21.19 (+12.1%) and Halves 23.60 (+0.7%); spread 1–16:
27.84 vs 25.04 (+11.2%) and 27.68 (+0.6%). The forum claim of 9–12% vs
Hi-Lo is arithmetically consistent with the author's table; vs the best
disclosed system the margin is <1% with no published CI. Open systems
reproduced independently on shared shoes (`card_counting_comparison.md`:
Halves > Hi-Lo in all 20 rule/spread combinations). Remainder: CAC2
cannot be independently verified without the tags.

## K17 → воспроизведено экспериментом

`03_code/kb_k17_conformal.py` → `04_results/kb_k17_conformal.json`.
Calibration 20,000 shoes (engine seed 9101), independent test 20,000
shoes (seed 9102); 6D S17 DAS, cut 78, basic strategy, stakes as wealth
fractions. Test mean log growth per shoe: zero 0; plug-in
+0.0003±0.0003 (in-sample +0.00091, ~3× optimism); half plug-in
+0.0004±0.0001 (best); quarter +0.0002±0.0001; rectangle-robust
+0.0001±0.0001 with P(lossy shoe) 0.212 vs plug-in 0.369; shoe-level
conformal lower bound collapses the stake to zero (shift 0.223/round ≫
edge ≈0.02) despite valid coverage 0.897 vs target 0.90; width-based
conformal (h90=1.983) +0.0003±0.0001 ≈ fractional Kelly. No method beats
fractional plug-in on independent shoes.

## B22 → воспроизведено экспериментом (check attributed)

WoO row 6D S17 NDAS = EV −0.00573, Var 1.295, Cov 0.478. Published NDAS
pair strategy gives Var 1.2874/Cov 0.4736 (−36/−14 SE at 400k shoes);
DAS pair decisions under NDAS rules give Var 1.2956/Cov 0.4779, matching
to 0.001 in all five NDAS rows (`b22_protocol.json`, 4M shoes). Fresh
confirmatory rerun (`kb_b22_rerun.py`, seed 777, 400k shoes):
published pairs Var 1.2876±0.0002, DAS pairs Var 1.2955±0.0002
(+2.5 SE from 1.295), Cov 0.4779±0.0003. Cause: WoO's NDAS rows were
computed with the DAS pair table. Remainders: WoO has not confirmed;
cut depth unpublished (EV off by ~2.6 SE in two rows); the 2D H17 DAS
row remains unexplained (best-by-moments variant misses EV by ~5 SE).
