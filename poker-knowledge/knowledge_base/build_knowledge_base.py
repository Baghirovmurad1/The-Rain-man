#!/usr/bin/env python3
"""Parse poker-knowledge/knowledge_base/knowledge.md into structured JSONL + SQLite.

The supplied export (`knowledge.md`, 95 cards + a SQLite-appendix with six tables)
is the knowledge-base corpus referenced by stage2/input/cards_scope.jsonl, which
in this checkout only carried 44 real cards (M01-M03, A01-A35, C01/C02/C05/C06,
D01/D03) plus 38 metadata-only P-placeholders. This builder is deterministic and
offline: it re-parses the markdown export and writes

  cards.jsonl        95 cards, all fields (lists as JSON arrays, evidence_base parsed)
  blocks.jsonl       29 rows (appendix table, verbatim JSON objects)
  sources.jsonl      49 rows (appendix table, verbatim)
  dependencies.jsonl 59 rows (appendix table, verbatim)
  links.jsonl        417 rows (appendix table, verbatim)
  origin.jsonl       540 rows (appendix table, verbatim)
  fragments.jsonl    1104 rows (appendix table, verbatim)
  knowledge.db       SQLite database built from the tables above
  reconciliation.json  cross-checks against stage2/input/cards_scope.jsonl

Integrity invariants asserted here (and re-checked by the validator/tests):
  * header counts match parsed counts;
  * the 44 cards present in cards_scope.jsonl match it exactly
    (claim text, topic and status);
  * card source codes <-> appendix sources table is a bijection;
  * card `depends_on` lists == appendix dependencies table (as a set);
  * card `corpus_lines` == appendix links table per card (as a set);
  * every card block exists in the blocks table and vice versa;
  * dependency graph is acyclic and references only known cards.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SRC = HERE / "knowledge.md"
CARDS_SCOPE = ROOT / "stage2" / "input" / "cards_scope.jsonl"

APPENDIX_TABLES = ["blocks", "sources", "dependencies", "links", "origin", "fragments"]
EXPECTED_COUNTS = {"blocks": 29, "sources": 49, "dependencies": 59,
                   "links": 417, "origin": 540, "fragments": 1104}
EXPECTED_CARDS = 95

FIELD_ORDER = ["Блок", "Утверждение", "Допущения", "Метрика", "Единица", "Строки корпуса",
               "Источники", "Версия", "Тип источника", "Статус", "Метод проверки",
               "Зависимости", "Ограничения", "Формула", "Доказательная база",
               "Описание источников"]


def field_map(body: str) -> dict[str, str]:
    """Slice a card body into its **Field** sections, preserving raw text."""
    matches = list(re.finditer(r"^\*\*(.+?)\*\*$", body, re.M))
    out: dict[str, str] = {}
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        out[m.group(1)] = body[start:end].strip()
    return out


def bullets(raw: str | None) -> list[str]:
    if not raw or raw == "`[]`":
        return []
    items = []
    for line in raw.splitlines():
        assert line.strip() == "" or line.startswith("- "), f"non-bullet line in list field: {line!r}"
        if line.startswith("- "):
            items.append(line[2:].strip())
    return items


def fence(raw: str | None, lang: str) -> str | None:
    if not raw:
        return None
    m = re.search(rf"```{lang}\n(.*?)```", raw, re.S)
    assert m, f"expected ```{lang} fence, got: {raw[:80]!r}"
    return m.group(1).strip()


def parse_cards(text: str) -> list[dict]:
    head = text.split("# Приложение: дополнительные таблицы SQLite")[0]
    assert re.search(r"^95 карточек\.", head, re.M), "header must state 95 cards"
    parts = re.split(r"^## ([A-Z]\d\d) — (.*)$", head, flags=re.M)
    cards = []
    for i in range(1, len(parts), 3):
        cid, title, body = parts[i], parts[i + 1].strip(), parts[i + 2]
        f = field_map(body)
        for required in FIELD_ORDER:
            if required in ("Формула", "Доказательная база"):
                continue
            assert required in f, f"{cid}: missing field {required}"
        evidence_raw = fence(f.get("Доказательная база"), "json")
        evidence = json.loads(evidence_raw) if evidence_raw is not None else None
        cards.append({
            "id": cid,
            "topic": title,
            "block": f["Блок"].strip(),
            "claim": f["Утверждение"].strip(),
            "assumptions": bullets(f["Допущения"]),
            "metric": f["Метрика"].strip(),
            "unit": f["Единица"].strip(),
            "corpus_lines": [int(x) for x in bullets(f["Строки корпуса"])],
            "source_codes": bullets(f["Источники"]),
            "version": f["Версия"].strip(),
            "source_type": f["Тип источника"].strip(),
            "status": f["Статус"].strip(),
            "verification_method": f["Метод проверки"].strip(),
            "depends_on": bullets(f["Зависимости"]),
            "limitations": bullets(f["Ограничения"]),
            "formula": fence(f.get("Формула"), "text"),
            "evidence_base": evidence,
            "source_descriptions": bullets(f["Описание источников"]),
        })
    assert len(cards) == EXPECTED_CARDS, len(cards)
    assert len({c["id"] for c in cards}) == EXPECTED_CARDS, "duplicate card ids"
    return cards


def parse_appendix(text: str, name: str) -> list[dict]:
    m = re.search(rf"^## {name} \((\d+) записей\)\s*```jsonl\n(.*?)\n```", text, re.M | re.S)
    assert m, f"appendix table {name} not found"
    declared = int(m.group(1))
    rows = [json.loads(line) for line in m.group(2).splitlines() if line.strip()]
    assert declared == len(rows) == EXPECTED_COUNTS[name], (name, declared, len(rows))
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def build_db(cards, tables: dict[str, list[dict]], db_path: Path | None = None) -> None:
    db_path = db_path if db_path is not None else HERE / "knowledge.db"
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA journal_mode=DELETE")
        con.execute("""CREATE TABLE cards (
            id TEXT PRIMARY KEY, topic TEXT, block TEXT, claim TEXT,
            assumptions_json TEXT, metric TEXT, unit TEXT, corpus_lines_json TEXT,
            source_codes_json TEXT, version TEXT, source_type TEXT, status TEXT,
            verification_method TEXT, depends_on_json TEXT, limitations_json TEXT,
            formula TEXT, evidence_base_json TEXT, source_descriptions_json TEXT)""")
        for c in cards:
            con.execute("INSERT INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                c["id"], c["topic"], c["block"], c["claim"],
                json.dumps(c["assumptions"], ensure_ascii=False), c["metric"], c["unit"],
                json.dumps(c["corpus_lines"]), json.dumps(c["source_codes"], ensure_ascii=False),
                c["version"], c["source_type"], c["status"], c["verification_method"],
                json.dumps(c["depends_on"], ensure_ascii=False),
                json.dumps(c["limitations"], ensure_ascii=False), c["formula"],
                json.dumps(c["evidence_base"], ensure_ascii=False) if c["evidence_base"] is not None else None,
                json.dumps(c["source_descriptions"], ensure_ascii=False)))
        schemas = {
            "blocks": ("block TEXT, description TEXT"),
            "sources": ("code TEXT, entry TEXT"),
            "dependencies": ("id TEXT, requires TEXT"),
            "links": ("id TEXT, line INTEGER"),
            "origin": ("line INTEGER, file TEXT, source_line INTEGER, exact INTEGER"),
            "fragments": ("block TEXT, line INTEGER, part INTEGER, body TEXT, numbers TEXT"),
        }
        for name, schema in schemas.items():
            con.execute(f"CREATE TABLE {name} ({schema})")
            rows = tables[name]
            cols = list(rows[0].keys())
            con.executemany(
                f"INSERT INTO {name} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                [[r[c] for c in cols] for r in rows])
        con.execute("CREATE INDEX idx_links_id ON links(id)")
        con.execute("CREATE INDEX idx_dependencies_id ON dependencies(id)")
        con.execute("CREATE INDEX idx_fragments_block ON fragments(block)")
        con.commit()
    finally:
        con.close()


def main() -> None:
    raw = SRC.read_bytes()
    text = raw.decode("utf-8")
    cards = parse_cards(text)
    tables = {name: parse_appendix(text, name) for name in APPENDIX_TABLES}
    by_id = {c["id"]: c for c in cards}

    # --- cross-checks -------------------------------------------------------
    # 1. appendix sources <-> card source codes (bijection of code sets)
    appendix_codes = {r["code"] for r in tables["sources"]}
    card_codes = {code for c in cards for code in c["source_codes"]}
    assert appendix_codes == card_codes, (
        sorted(appendix_codes - card_codes), sorted(card_codes - appendix_codes))

    # 2. card depends_on == appendix dependencies (edge sets)
    dep_cards = {(c["id"], d) for c in cards for d in c["depends_on"]}
    dep_app = {(r["id"], r["requires"]) for r in tables["dependencies"]}
    assert dep_cards == dep_app, sorted(dep_cards ^ dep_app)

    # 3. card corpus_lines == appendix links per card (line sets)
    link_lines: dict[str, set[int]] = collections.defaultdict(set)
    for r in tables["links"]:
        link_lines[r["id"]].add(r["line"])
    for c in cards:
        assert set(c["corpus_lines"]) == link_lines[c["id"]], c["id"]

    # 4. blocks bijection
    blocks_app = {r["block"] for r in tables["blocks"]}
    assert blocks_app == {c["block"] for c in cards}

    # 5. dependency graph: known endpoints, acyclic
    for src_id, dst in dep_app:
        assert src_id in by_id and dst in by_id
    graph: dict[str, list[str]] = collections.defaultdict(list)
    for s, d in dep_app:
        graph[s].append(d)
    state: dict[str, int] = {}
    def dfs(u: str) -> None:
        state[u] = 1
        for v in graph[u]:
            assert state.get(v) != 1, f"dependency cycle at {u} -> {v}"
            if state.get(v, 0) == 0:
                dfs(v)
        state[u] = 2
    for u in list(graph):
        if state.get(u, 0) == 0:
            dfs(u)

    # 6. reconciliation against stage2 cards_scope (historical input, untouched)
    scope = {}
    for line in CARDS_SCOPE.read_text(encoding="utf-8-sig").splitlines():
        if line.strip():
            rec = json.loads(line)
            scope[rec["id"]] = rec
    overlap = sorted(set(by_id) & set(scope))
    new_cards = sorted(set(by_id) - set(scope))
    placeholders = sorted(i for i, r in scope.items() if r["status"] == "metadata-only")
    mismatches = []
    for cid in overlap:
        sc, kb = scope[cid], by_id[cid]
        if sc["claim"] != kb["claim"] or sc["topic"] != kb["topic"] or sc["status"] != kb["status"]:
            mismatches.append(cid)
    assert not mismatches, mismatches

    # --- write outputs ------------------------------------------------------
    write_jsonl(HERE / "cards.jsonl", cards)
    for name in APPENDIX_TABLES:
        write_jsonl(HERE / f"{name}.jsonl", tables[name])
    build_db(cards, tables)

    rec = {
        "source_file": "poker-knowledge/knowledge_base/knowledge.md",
        "source_sha256": hashlib.sha256(raw).hexdigest(),
        "source_bytes": len(raw),
        "cards": len(cards),
        "appendix_rows": {name: len(rows) for name, rows in tables.items()},
        "status_counter": dict(collections.Counter(c["status"] for c in cards)),
        "source_type_counter": dict(collections.Counter(c["source_type"] for c in cards)),
        "cards_with_formula": sum(1 for c in cards if c["formula"]),
        "cards_with_evidence_base": sum(1 for c in cards if c["evidence_base"] is not None),
        "dependency_edges": len(dep_app),
        "dependency_graph_acyclic": True,
        "reconciliation_vs_stage2_cards_scope": {
            "scope_records": len(scope),
            "overlap_identical": overlap,
            "overlap_count": len(overlap),
            "new_cards_supplied_by_export": new_cards,
            "new_card_count": len(new_cards),
            "metadata_only_placeholders_in_scope": placeholders,
            "claim_topic_status_mismatches": mismatches,
            "stage2_linked_cards": 30,
            "note": ("51 cards (B01-B27, K01-K17, M04/M05, C03/C04/C07, D02/D04) were absent from "
                     "stage2/input/cards_scope.jsonl; they are candidates for a later stage2b "
                     "PS-mapping pass. No new PS->card links are asserted here."),
        },
        "checks": {
            "appendix_counts_match_declared": True,
            "sources_bijection": True,
            "dependencies_match_card_fields": True,
            "links_match_corpus_lines": True,
            "blocks_bijection": True,
            "evidence_base_json_parses": True,
        },
    }
    (HERE / "reconciliation.json").write_text(
        json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"cards={len(cards)} new_vs_scope={len(new_cards)} overlap={len(overlap)} "
          f"placeholders={len(placeholders)} edges={len(dep_app)}")


if __name__ == "__main__":
    main()
