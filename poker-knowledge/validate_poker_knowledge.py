#!/usr/bin/env python3
"""Validate poker-knowledge/ artifacts (Stages 01-03). Offline, stdlib only."""
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STATUSES = {"FORMALLY_VERIFIED", "NUMERICALLY_VERIFIED", "EMPIRICALLY_VERIFIED", "REPRODUCED",
            "SOURCE_SUPPORTED", "AUTHOR_ESTIMATE", "HYPOTHESIS", "CONFLICT", "REFUTED", "PENDING"}


def load_jsonl(p):
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


def canon_sha(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def main():
    sources = load_jsonl(HERE / "sources_registry.jsonl")
    decomposed = load_jsonl(HERE / "claims_decomposed.jsonl")
    deps = json.loads((HERE / "dependency_map.json").read_text(encoding="utf-8"))
    baseline = json.loads((HERE / "baseline_metrics.json").read_text(encoding="utf-8"))
    claims = load_jsonl(ROOT / "stage2/input/poker_claims_supplement.jsonl")
    cards = load_jsonl(ROOT / "stage2/input/cards_scope.jsonl")
    manifest = json.loads((ROOT / "uploads/01_start_resource_manifest.json").read_text(encoding="utf-8"))
    abstracts = json.loads((ROOT / "Desktop_organized_supplement/07_archives_and_manifests/arxiv_abstracts_supplement.json").read_text(encoding="utf-8"))
    m_by_idx = {e["index"]: e for e in manifest}
    card_ids = {c["id"] for c in cards}

    # --- sources ---
    ids = [s["id"] for s in sources]
    assert len(ids) == len(set(ids)), "duplicate source ids"
    for s in sources:
        assert s["priority"] in ("P0", "P1", "PS-source"), s["id"]
        for field in ("title", "authors", "url", "reliability", "fulltext_status", "license"):
            assert field in s, (s["id"], field)
        assert canon_sha({k: v for k, v in s.items() if k != "record_sha256"}) == s["record_sha256"], s["id"]
        # no fabricated file hashes: absent files must stay null; present PDFs must hash-match
        if s.get("local_file") is None:
            assert s.get("local_file_sha256") is None, s["id"]
        elif str(s["local_file"].get("path", "")).endswith(".pdf"):
            fp = ROOT / s["local_file"]["path"]
            assert fp.exists(), s["id"]
            assert hashlib.sha256(fp.read_bytes()).hexdigest() == s["local_file_sha256"], s["id"]
            assert fp.stat().st_size == s["local_file"]["bytes"], s["id"]
            if s.get("manifest_reference"):
                assert fp.stat().st_size == s["manifest_reference"]["bytes"], s["id"]
        mr = s.get("manifest_reference")
        if mr:
            m = m_by_idx[mr["index"]]
            assert m["url"] == mr["url"] and m.get("bytes") == mr["bytes"] and m.get("markdown") == mr["markdown"], s["id"]
        if s["id"].startswith("SRC-ARXIV-"):
            aid = s["id"][len("SRC-ARXIV-"):]
            assert aid in abstracts, aid
            assert s["title"] == abstracts[aid]["title"], aid
            assert s["authors"] == (abstracts[aid].get("authors") or []), aid
            loc = ROOT / s["local_file"]["path"]
            assert loc.exists() and hashlib.sha256(loc.read_bytes()).hexdigest() == s["local_file_sha256"], aid
    p0 = [s for s in sources if s["priority"] == "P0"]
    assert len(p0) >= 12, len(p0)
    requested = {r["requested_name"] for s in sources for r in s.get("requested_local_files", [])}
    for name in ("29_2506.pdf", "28_GR-ICM-11b.pdf", "23_19-Science-Superhuman_Supp.pdf",
                 "25_11481-13-15009-1-2-20201228.pdf", "34_hune.html",
                 "14_expert-heads-up-no-limit-holdem-volume-1.html"):
        assert name in requested, name

    # --- decomposed claims ---
    assert {d["ps_id"] for d in decomposed} == {c["id"] for c in claims}
    dec_ids = [d["decomposition_id"] for d in decomposed]
    assert len(dec_ids) == len(set(dec_ids))
    for d in decomposed:
        assert d["verification_status"] in STATUSES, d
        assert d["statement"].strip(), d["decomposition_id"]
        assert set(d["linked_cards"]) <= card_ids, d["decomposition_id"]
        assert d["source"]["url"] is not None or d["ps_id"] == "PS38", d["decomposition_id"]
    statuses = Counter(d["verification_status"] for d in decomposed)
    # anti-inflation guard: this project has neither proof-checked theorems nor tournament data
    assert statuses.get("FORMALLY_VERIFIED", 0) == 0
    assert statuses.get("EMPIRICALLY_VERIFIED", 0) == 0
    by_ps_status = {}
    for d in decomposed:
        by_ps_status.setdefault(d["ps_id"], set()).add(d["verification_status"])
    assert by_ps_status["PS16"] == {"REPRODUCED"}
    assert by_ps_status["PS19"] == {"NUMERICALLY_VERIFIED"}
    assert by_ps_status["PS21"] == {"NUMERICALLY_VERIFIED"}
    assert by_ps_status["PS34"] == {"AUTHOR_ESTIMATE"}
    # code/result artifacts referenced by decomposition must exist (path part before :: or #)
    for d in decomposed:
        for a in d["code_artifacts"]:
            assert (ROOT / a.split("::")[0]).exists(), (d["decomposition_id"], a)
        if d["result_artifact"]:
            p = d["result_artifact"].split("#")[0]
            assert (ROOT / p).exists(), (d["decomposition_id"], p)
            frag = d["result_artifact"].split("#", 1)[1] if "#" in d["result_artifact"] else ""
            if frag.startswith("/") and p.endswith(".json"):
                obj = json.loads((ROOT / p).read_text(encoding="utf-8"))
                for key in frag.strip("/").split("/"):
                    assert key in obj, (d["decomposition_id"], frag)

    # --- dependency map ---
    node_ids = {n["id"] for n in deps["nodes"]}
    assert {c["id"] for c in claims} <= node_ids
    for e in deps["edges"]:
        assert e["source"] in node_ids and e["target"] in node_ids, e
        assert e["type"] in ("claim->card", "claim->source", "claim->code", "claim->result_artifact"), e
    csv_edges = list(csv.DictReader(open(HERE / "dependency_map.csv", encoding="utf-8")))
    assert len(csv_edges) == len(deps["edges"])

    # --- baseline consistency ---
    assert baseline["claims"]["by_verification_status"] == dict(statuses) or \
        Counter(baseline["claims"]["by_verification_status"]) == statuses, "baseline status recount mismatch"
    assert baseline["desktop_sha256_manifest"]["failed"] == 0
    assert baseline["ps_index_line_sha256"]["matches"] == baseline["ps_index_line_sha256"]["records"] == 38
    assert len(baseline["inventory"]["pdf_files"]) >= 4
    assert baseline["sources"]["fulltext_in_checkout"] >= 4
    assert baseline["inventory"]["sqlite_files"] == ["poker-knowledge/knowledge_base/knowledge.db"], baseline["inventory"]["sqlite_files"]

    # --- knowledge_base (supplied knowledge.md export: 95 cards + SQLite appendix) ---
    import sqlite3
    kb = HERE / "knowledge_base"
    kb_cards = load_jsonl(kb / "cards.jsonl")
    kb_tables = {name: load_jsonl(kb / f"{name}.jsonl")
                 for name in ("blocks", "sources", "dependencies", "links", "origin", "fragments")}
    rec = json.loads((kb / "reconciliation.json").read_text(encoding="utf-8"))
    kb_md = (kb / "knowledge.md").read_bytes()
    assert hashlib.sha256(kb_md).hexdigest() == rec["source_sha256"] and len(kb_md) == rec["source_bytes"]
    assert len(kb_cards) == 95 and len({c["id"] for c in kb_cards}) == 95
    assert {n: len(r) for n, r in kb_tables.items()} == rec["appendix_rows"] == {
        "blocks": 29, "sources": 49, "dependencies": 59, "links": 417, "origin": 540, "fragments": 1104}
    scope_by_id = {c["id"]: c for c in cards}
    kb_by_id = {c["id"]: c for c in kb_cards}
    overlap_rec = rec["reconciliation_vs_stage2_cards_scope"]
    assert sorted(set(kb_by_id) & set(scope_by_id)) == overlap_rec["overlap_identical"]
    assert len(overlap_rec["overlap_identical"]) == 44 and len(overlap_rec["new_cards_supplied_by_export"]) == 51
    for cid in overlap_rec["overlap_identical"]:
        assert scope_by_id[cid]["claim"] == kb_by_id[cid]["claim"]
        assert scope_by_id[cid]["topic"] == kb_by_id[cid]["topic"]
        assert scope_by_id[cid]["status"] == kb_by_id[cid]["status"]
    assert {r["code"] for r in kb_tables["sources"]} == {code for c in kb_cards for code in c["source_codes"]}
    assert {(r["id"], r["requires"]) for r in kb_tables["dependencies"]} == {
        (c["id"], d) for c in kb_cards for d in c["depends_on"]}
    link_lines = {}
    for r in kb_tables["links"]:
        link_lines.setdefault(r["id"], set()).add(r["line"])
    for c in kb_cards:
        assert set(c["corpus_lines"]) == link_lines[c["id"]], c["id"]
    # The SQLite file is generated, not tracked. Validate a temporary rebuild in
    # a clean checkout, and also check an existing local database if present.
    import tempfile
    from knowledge_base.build_knowledge_base import build_db

    def check_db(db_path):
        con = sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            for name, rows in kb_tables.items():
                assert con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] == len(rows), name
            assert con.execute("SELECT COUNT(*) FROM cards").fetchone()[0] == 95
            assert con.execute("SELECT COUNT(*) FROM dependencies d JOIN cards c ON c.id = d.id "
                               "JOIN cards p ON p.id = d.requires").fetchone()[0] == 59
        finally:
            con.close()

    with tempfile.TemporaryDirectory(prefix="knowledge-check-") as directory:
        generated = Path(directory) / "knowledge.db"
        build_db(kb_cards, kb_tables, generated)
        check_db(generated)
    if (kb / "knowledge.db").is_file():
        check_db(kb / "knowledge.db")

    print(f"OK poker-knowledge: sources={len(sources)} (P0={len(p0)}), decomposed={len(decomposed)}, "
          f"edges={len(deps['edges'])}, statuses={dict(statuses)}, knowledge_base_cards=95")
    return 0


if __name__ == "__main__":
    sys.exit(main())
