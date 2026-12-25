#!/usr/bin/env python3
"""Validate crosswalk outputs without network access."""
from __future__ import annotations
import csv, hashlib, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
INPUT=ROOT/'data'/'crosswalk'
OUT=ROOT/'data'/'crosswalk'

RESULT_PATH = "results/poker_experiments_supplement.json"
SECTIONS = {"PS06": "three_player_kuhn", "PS07": "three_player_kuhn",
            "PS16": "action_abstraction", "PS19": "icm",
            "PS22": "river_rake", "PS23": "safe_exploitation"}


def validate_index(ps, rows):
    raw = (ROOT / "data/claims.jsonl").read_bytes().splitlines()
    results = json.loads((ROOT / RESULT_PATH).read_text(encoding="utf8"))
    with (INPUT / "ps_index.csv").open(encoding="utf-8-sig", newline="") as f:
        index = list(csv.DictReader(f))
    for line, (claim, row, item, source) in enumerate(zip(ps, rows, index, raw, strict=True), 1):
        pid = claim["id"]
        assert (item["id"], int(item["line"])) == (pid, line), pid
        assert row["claim"] == claim["claim"], pid
        assert hashlib.sha256(source).hexdigest() == item["line_sha256"], (pid, "line_sha256")
        if pid in SECTIONS:
            key = SECTIONS[pid]
            locator = RESULT_PATH + "#/" + key
            assert claim["url"] == item["source"] == RESULT_PATH, (pid, RESULT_PATH)
            assert claim["json_pointer"] == "/" + key, (pid, locator)
            assert row["result_locator"] == item["locator"] == locator, (pid, locator)
            assert results.get(key), (pid, locator)
    print(f"OK: {len(index)} line hashes, {len(SECTIONS)} result locators")


def main():
    scope={r['id'] for r in csv.DictReader((INPUT/'scope_v2.csv').open(encoding='utf-8-sig',newline='')) if r['role'] in {'основная','связанная'}}
    ps=[json.loads(x) for x in (ROOT/'data'/'claims.jsonl').read_text(encoding='utf8').splitlines() if x.strip()]
    rows=[json.loads(x) for x in (OUT/'ps_claim_mapping.jsonl').read_text(encoding='utf8').splitlines() if x.strip()]
    assert len(scope)==82, len(scope)
    assert [x['id'] for x in ps]==[f'PS{i:02}' for i in range(1,39)]
    assert [x['ps_id'] for x in rows]==[f'PS{i:02}' for i in range(1,39)]
    validate_index(ps, rows)
    for row in rows:
        assert row['linked_cards'] and set(row['linked_cards']) <= scope, row['ps_id']
        assert row['claim_parts'] and row['relation'] and row['next_check']
    summary=json.loads((OUT/'crosswalk_summary.json').read_text(encoding='utf8'))
    assert summary['ps_records']==38
    assert summary['scope_cards']==82
    assert summary['mapped_card_count']==len({c for r in rows for c in r['linked_cards']})
    assert set(summary['unmapped_scope_cards']) <= scope
    print(f"OK crosswalk: {len(rows)} PS records, {len(scope)} scope cards, {summary['mapped_card_count']} linked cards")
    print(f"Compound claims: {summary['compound_claims']}; uncovered cards: {len(summary['unmapped_scope_cards'])}")

if __name__=='__main__':
    main()
