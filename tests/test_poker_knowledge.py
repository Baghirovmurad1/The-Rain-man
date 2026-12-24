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


def test_knowledge_base_export_reconciles_with_stage2_scope():
    kb = PK / "knowledge_base"
    cards_kb = [json.loads(x) for x in (kb / "cards.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(cards_kb) == 95 and len({c["id"] for c in cards_kb}) == 95
    kb_by_id = {c["id"]: c for c in cards_kb}
    scope = {json.loads(l)["id"]: json.loads(l)
             for l in (ROOT / "stage2/input/cards_scope.jsonl").read_text(encoding="utf-8-sig").splitlines() if l.strip()}
    overlap = sorted(set(kb_by_id) & set(scope))
    assert overlap == [f"A{i:02d}" for i in range(1, 36)] + ["C01", "C02", "C05", "C06", "D01", "D03", "M01", "M02", "M03"]
    for cid in overlap:  # historical stage2 input and the export agree byte-for-byte on these fields
        assert scope[cid]["claim"] == kb_by_id[cid]["claim"], cid
        assert scope[cid]["topic"] == kb_by_id[cid]["topic"], cid
        assert scope[cid]["status"] == kb_by_id[cid]["status"], cid
    new_cards = sorted(set(kb_by_id) - set(scope))
    assert len(new_cards) == 51
    assert {"B01", "B22", "B27", "K01", "K17", "M04", "M05", "C03", "C04", "C07", "D02", "D04"} <= set(new_cards)
    rec = json.loads((kb / "reconciliation.json").read_text(encoding="utf-8"))
    assert rec["reconciliation_vs_stage2_cards_scope"]["new_cards_supplied_by_export"] == new_cards
    assert rec["reconciliation_vs_stage2_cards_scope"]["claim_topic_status_mismatches"] == []
    # contradiction/open-question cards carried by the export (author statuses, not Stage-03 statuses)
    assert sorted(c["id"] for c in cards_kb if c["status"] == "противоречие") == ["B22", "C02", "C05"]
    assert sorted(c["id"] for c in cards_kb if c["status"] == "открытый вопрос") == ["A33", "A34", "B15", "K17"]


def test_knowledge_base_sqlite_and_appendix_integrity():
    import sqlite3
    kb = PK / "knowledge_base"
    tables = {n: [json.loads(x) for x in (kb / f"{n}.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
              for n in ("blocks", "sources", "dependencies", "links", "origin", "fragments")}
    assert {n: len(r) for n, r in tables.items()} == {
        "blocks": 29, "sources": 49, "dependencies": 59, "links": 417, "origin": 540, "fragments": 1104}
    cards_kb = [json.loads(x) for x in (kb / "cards.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    assert {r["code"] for r in tables["sources"]} == {code for c in cards_kb for code in c["source_codes"]}
    assert {(r["id"], r["requires"]) for r in tables["dependencies"]} == {
        (c["id"], d) for c in cards_kb for d in c["depends_on"]}
    con = sqlite3.connect(f"file:{kb / 'knowledge.db'}?mode=ro", uri=True)
    try:
        assert con.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 95
        for name, rows in tables.items():
            assert con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] == len(rows), name
        # every dependency joins to real cards on both ends
        assert con.execute("SELECT COUNT(*) FROM dependencies d JOIN cards c ON c.id=d.id "
                           "JOIN cards p ON p.id=d.requires").fetchone()[0] == 59
        assert con.execute("SELECT status FROM cards WHERE id='B22'").fetchone()[0] == "противоречие"
    finally:
        con.close()


def test_stages_04_10_reconstruction_is_labelled_and_complete():
    doc = PK / "STAGES_04_10_RECONSTRUCTION.md"
    text = doc.read_text(encoding="utf-8")
    # reconstruction, NOT a recovered original: the disclaimer must stay explicit
    assert "предложенная реконструкция" in text
    assert "не восстановленный оригинал" in text
    assert "Дословное продолжение исходного задания" in text
    # git-history search provenance is recorded
    for needle in ("git rev-list --all", "git fsck", "MK_POKER_AI_PLAN.md", "POKER_UNIFIED.md"):
        assert needle in text, needle
    # every proposed stage 04-10 carries the full required structure
    for n in range(4, 11):
        assert f"Этап 0{n} —" in text or f"Этап {n} —" in text, n
    for section in ("Задачи", "Критерии приёмки", "Выходные артефакты", "Условие завершения"):
        assert section in text, section
    for direction in ("алгоритмического ядра", "Независимая экспериментальная верификация",
                      "CPU/GPU", "Сравнительное тестирование", "единую базу знаний",
                      "Регрессионное тестирование", "Финальный научно-технический аудит"):
        assert direction in text, direction
