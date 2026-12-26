#!/usr/bin/env python3
"""Publish the reviewed inputs and results. Only this command writes the manifest."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path("stage05/data/reproducibility_check.json")
# Explicit inventories prevent a missing input from disappearing on regeneration.
SOURCES = (
    "exp05_1_2_base.py", "exp05_3_equity.py", "exp05_4_ccs_mccfr.py",
    "exp05_5_sparse_factorization.py", "exp05_8_rmt_covariance.py",
    "generate_checksums.py", "protocol.json", "qmc.py", "sos_dp.cpp",
    "verify_baseline.py", "verify_reproducibility.py",
)
RESULTS = (
    "baseline_reproduction.json", "exp05_1_2_qmc_base.json", "exp05_3_equity_rqmc.json",
    "exp05_4_ccs_mccfr.json", "exp05_5_sparse_factorization.json",
    "exp05_8_rmt_covariance.json", "exp05_9_sos_dp.json",
)
RELATED = (
    "assistant/bjassist.py", "assistant/test_assistant.py",
    "Desktop_organized_supplement/03_code/aivat_experiment.py",
    "Desktop_organized_supplement/03_code/leduc3p_cfr.py",
    "code/b22/b22_engine.cpp", "code/b22/stage04b/settlement_tests.json",
    "code/b22/stage04b/pinned/code/b22/b22_engine.cpp", "code/b22/stage04b/origin.json",
    "code/crosswalk/validate_crosswalk.py", "data/claims.jsonl", "data/crosswalk/ps_index.csv",
    "data/crosswalk/ps_claim_mapping.jsonl", "results/poker_experiments_supplement.json",
    "stage04b/data/analysis_fix.json", "stage04b/data/paired_fix_b1_batches.csv",
    "stage04b/data/paired_fix_b2_batches.csv", "stage04b/data/engine_manifest.json",
    "stage04b/data/rule_manifest.json", "stage04b/data/ledger_fixture_manifest.json",
    "stage04b/data/policy_manifest.json", "stage04b/policy_enhc_derived.json",
    "stage04b/policy_obo_derived.json", "stage04b/protocol.json",
    "stage04b/reference.py", "stage04b/s04b_engine.cpp", "stage04b/tests/ledger_fixtures.json",
    "stage04b/run_tests.py", "stage04b/run_patch_tests.py",
    "stage04b/replication/reproduce.py", "stage04b/replication/verify_stage04.py",
    "stage04b/replication/crosscheck.py", "tests/test_aivat_exact.py",
    "tests/test_stage05_validation.py", "requirements-ci.txt", "stage05/constraints-ci.txt",
)
GROUPS = {
    "source_files_sha256": ("stage05", SOURCES),
    "result_files": ("stage05/data", RESULTS),
    "related_files_sha256": ("", RELATED),
}


def fingerprint(path, group):
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if group == "result_files":
        return {"sha256": digest, "bytes": path.stat().st_size}
    return digest


def main():
    snapshot = {"version": 2}
    for group, (prefix, names) in GROUPS.items():
        snapshot[group] = {name: fingerprint(ROOT / prefix / name, group) for name in sorted(names)}
    (ROOT / MANIFEST).write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {MANIFEST}")


if __name__ == "__main__":
    main()
