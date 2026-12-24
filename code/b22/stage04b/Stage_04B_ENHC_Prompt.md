# Stage 04B | Isolate blackjack rule effects

Use https://github.com/Baghirovmurad1/The-Rain-man at commit c9ba1a07c91cb6551c2f18a449c390ac56fc93b0 as the replication baseline. Compare the current default branch separately if it differs. Read code/b22/b22_engine.cpp, code/b22/b22_reproduction.py, code/experiments/blackjack_matrix.py and docs/reports/blackjack_rules.md. Use the included settlement tests if available. Work on a scratch copy. Keep the source repository unchanged. Write the report in Russian and code in English.

Answer one question. How much of the six-deck blackjack EV difference comes from the timing of the dealer card, access to peek information, settlement of additional wagers, and policy adaptation? The earlier A/B/C/D plan changes both the policy and settlement in the comparison of C and D. Add controls so the separate effects are identifiable for an explicitly stated sequence of changes.

Start with S17, DAS, natural payout 3:2, no surrender, no insurance, no resplitting aces, a four-hand cap and 78 cut cards. Verify every setting against the pinned protocol. Use one box for the first experiment and replicate the baseline with two boxes separately. Declare whether a split hand that busted before dealer blackjack keeps its loss. Cite a primary rule source for each named settlement. Model strict original-bet-only and any busted-bets variant separately. Keep an explicit per-box ledger of the initial stake, additional split stakes, doubles, returned stakes and finalized losses.

| Arm | Card timing and peek | Settlement on dealer blackjack | Player policy |
|---|---|---|---|
| A | Hole card, peek | Resolve before player actions | Reference American policy |
| H | Hole card, no peek | All exposed wagers | Same observable action map as A |
| B | Second card after player actions | All exposed wagers | Same observable action map as A |
| C | Same as B | All exposed wagers | Independently derived ENHC policy |
| E | Same as B | Strict original bet only | Same observable action map as A |
| D | Same as B | Strict original bet only | Independently derived OBO policy |

Report H versus A for peek, B versus H for timing, E versus B for settlement under one policy, C versus B and D versus E for adaptation, and C versus A for the full matched-policy difference. Report D versus C as a joint comparison. Use the same policy class and legal-action fallbacks. Add crossed policy evaluations if interactions matter. Treat each contrast as conditional on the controls shown.

Build exact small-shoe tests before large simulations. Include a dealer ace and ten, a negative peek, natural versus split 21, double, re-split, one busted split hand and a two-box settlement. Verify observable-state sufficiency. Test the prediction that changing only card placement can leave single-round marginal EV unchanged under appropriate exchangeability and information assumptions. Derive those conditions and test cut-card effects separately.

Predefine the minimum effect, precision target, multiplicity treatment, stopping rule and pilot. Use fresh independent batches of shuffled shoes, paired across arms. Reuse the same materialized deck per shoe even when actions consume different numbers of cards. Align comparisons at the shoe boundary. Log the first divergent decision or settlement. Estimate returns per original stake by pooling totals over the observed rounds in each arm. Resample whole paired batches and recompute the ratio in each arm. Show results in percentage points, including intervals and the number of shoes and rounds.

Return a reproducible package with rule and policy manifests, the ledger fixtures, independent reference code, a minimal patch against the pinned snapshot, tests, commands, seeds, paired aggregate CSV and a Russian decision table. Mark unexecuted experiments explicitly and show the smallest missing dependency. Keep historical values distinct from new simulations. A change to published EV claims requires a matched-policy comparison with validated rules and uncertainty. Begin with the deterministic replay tests.
