#!/usr/bin/env python3
"""Validate crosswalk outputs without network access."""
from __future__ import annotations
import csv, json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
INPUT=ROOT/'data'/'crosswalk'
OUT=ROOT/'data'/'crosswalk'

def main():
    scope={r['id'] for r in csv.DictReader((INPUT/'scope_v2.csv').open(encoding='utf-8-sig',newline='')) if r['role'] in {'основная','связанная'}}
    ps=[json.loads(x) for x in (ROOT/'data'/'claims.jsonl').read_text(encoding='utf8').splitlines() if x.strip()]
    rows=[json.loads(x) for x in (OUT/'ps_claim_mapping.jsonl').read_text(encoding='utf8').splitlines() if x.strip()]
    assert len(scope)==82, len(scope)
    assert [x['id'] for x in ps]==[f'PS{i:02}' for i in range(1,39)]
    assert [x['ps_id'] for x in rows]==[f'PS{i:02}' for i in range(1,39)]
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
