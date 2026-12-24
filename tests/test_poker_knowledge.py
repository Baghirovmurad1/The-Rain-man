"""poker-knowledge Stages 01-03: validator passes; statuses are not inflated;
Gilbert ICM property check matches the published ICM implementation."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
PK = ROOT / "poker-knowledge"


def _load_icm_check():
    spec = importlib.util.spec_from_file_location("icm_property_check", PK / "icm_property_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_poker_knowledge_validator():
    r = subprocess.run([sys.executable, str(PK / "validate_poker_knowledge.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "OK poker-knowledge" in r.stdout


def test_registry_covers_p0_and_requested_files_without_fabricated_hashes():
    sources = [json.loads(x) for x in (PK / "sources_registry.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    p0 = {s["id"] for s in sources if s["priority"] == "P0"}
    for sid in ("SRC-P0-LIBRATUS", "SRC-P0-PLURIBUS", "SRC-P0-DEEPSTACK", "SRC-P0-AIVAT",
                "SRC-P0-GILBERT-ICM", "SRC-P0-DIACONIS-ETHIER", "SRC-P0-KIM-2025"):
        assert sid in p0
    # four PDFs are now in checkout with real hashes; every other curated source stays null (no fabrication)
    import hashlib
    with_pdf = {s["id"] for s in sources if (s.get("local_file") or {}).get("path", "").endswith(".pdf")}
    assert with_pdf == {"SRC-P0-PLURIBUS-SUPP", "SRC-P0-AIVAT", "SRC-P0-DIACONIS-ETHIER", "SRC-P0-KIM-2025"}
    for s in sources:
        if s["id"] in with_pdf:
            fp = ROOT / s["local_file"]["path"]
            assert hashlib.sha256(fp.read_bytes()).hexdigest() == s["local_file_sha256"]
        elif s["id"].startswith(("SRC-P0-", "SRC-P1-")):
            assert s["local_file_sha256"] is None, s["id"]


def test_decomposition_statuses_not_inflated():
    dec = [json.loads(x) for x in (PK / "claims_decomposed.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    by_ps = {}
    for d in dec:
        by_ps.setdefault(d["ps_id"], set()).add(d["verification_status"])
    assert by_ps["PS16"] == {"REPRODUCED"}
    assert by_ps["PS19"] == {"NUMERICALLY_VERIFIED"}
    assert by_ps["PS21"] == {"NUMERICALLY_VERIFIED"}
    assert by_ps["PS34"] == {"AUTHOR_ESTIMATE"}
    all_statuses = {d["verification_status"] for d in dec}
    assert "FORMALLY_VERIFIED" not in all_statuses
    assert "EMPIRICALLY_VERIFIED" not in all_statuses


def test_icm_property_check_small_run_and_matches_repo_icm():
    mod = _load_icm_check()
    # agreement with the repo ICM implementation on the PS19 instance
    repo_icm = None
    src = (ROOT / "Desktop_organized_supplement/03_code/poker_supplement_experiments.py").read_text(encoding="utf-8")
    import ast, itertools
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "icm")
    ns = {"itertools": itertools, "np": np}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(src), "exec"), ns)
    repo_icm = ns["icm"]
    assert np.allclose(mod.icm([50, 30, 20], [70, 30]), repo_icm([50, 30, 20], [70, 30]), atol=1e-12)

    res = mod.run(trials=60, seed=20261223)
    assert res["two_player"]["violations_T1"] == 0
    assert res["two_player"]["violations_T2"] == 0
    assert res["two_player"]["checked"] == 60
    assert res["multi_player"]["checked"] == 60


def test_gambler_ruin_exact_vs_icm():
    spec = importlib.util.spec_from_file_location("gambler_ruin_icm_check", PK / "gambler_ruin_icm_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    res = mod.run()
    # win-all theorem (paper eq. 2.3 generalised) is asserted inside run(); check decay table
    last = res["decay_1_1_nm2"][-1]
    assert last["N"] == 30
    assert last["ratio_icm_over_gr"] > 6.0
    # GR*N^3 bounded (const/N^3) while ICM*N^3 grows ~2N
    assert 8.0 < last["gr_times_N3"] < 10.0
    assert last["icm_times_N3"] > 50.0
    assert res["checks"]["max_icm_abs_diff_over_cases"] > 0.01
