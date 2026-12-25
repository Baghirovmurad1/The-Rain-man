#!/usr/bin/env python3
"""Build the PS-claim to knowledge-card crosswalk."""
from __future__ import annotations
import csv, hashlib, json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INPUT = ROOT / "data" / "crosswalk"
OUT = ROOT / "data" / "crosswalk"

# Curated semantic crosswalk. The mapping is deliberately conservative: it links
# a PS record to existing cards that support its method, metric, or limitation.
MAP = {
    "PS01": ["A24", "A35", "M03"], "PS02": ["A11", "A35"],
    "PS03": ["A11", "A35"], "PS04": ["A04", "A05", "A10"],
    "PS05": ["A06", "A08", "A35"], "PS06": ["A06", "A07", "A08"],
    "PS07": ["A06", "A08"], "PS08": ["A06", "A07"],
    "PS09": ["A14", "A15", "A35"], "PS10": ["A14", "A15", "A11"],
    "PS11": ["A14", "A21", "A35"], "PS12": ["A14", "A21", "A11"],
    "PS13": ["A11", "A14", "M03"], "PS14": ["A16", "A18", "M01"],
    "PS15": ["A16", "C01", "A18"], "PS16": ["A28", "A29", "C01"],
    "PS17": ["A16", "A33", "A34"], "PS18": ["A25", "A24"],
    "PS19": ["A25"], "PS20": ["A25", "A35"],
    "PS21": ["A25", "A35"], "PS22": ["A29", "M03"],
    "PS23": ["A15", "A26", "M03"], "PS24": ["A15", "A26"],
    "PS25": ["A15", "A26", "A11"], "PS26": ["A15", "A26"],
    "PS27": ["A24", "A35"], "PS28": ["A35", "A33"],
    "PS29": ["A35"], "PS30": ["A35"],
    "PS31": ["A30", "A32", "M03"], "PS32": ["A19", "A20", "A21", "A11"],
    "PS33": ["A02", "A04", "A05", "A10"],
    "PS34": ["A17", "A34", "A33", "C02"],
    "PS35": ["A17", "A34", "C02"], "PS36": ["A17", "A34"],
    "PS37": ["A17", "A34"], "PS38": ["A33", "A34", "A35"],
}
RELATION = {
    "PS01": "method-and-scope", "PS02": "method-and-scope", "PS03": "method-and-scope",
    "PS04": "method-and-rate", "PS05": "shared-game", "PS06": "shared-experiment",
    "PS07": "shared-experiment", "PS08": "shared-game", "PS09": "method-and-scope",
    "PS10": "method-and-scope", "PS11": "method-and-scope", "PS12": "method-and-scope",
    "PS13": "metric-and-scope", "PS14": "abstraction", "PS15": "abstraction",
    "PS16": "shared-experiment", "PS17": "abstraction-risk", "PS18": "shared-metric",
    "PS19": "shared-experiment", "PS20": "shared-metric", "PS21": "shared-model",
    "PS22": "shared-experiment", "PS23": "shared-experiment", "PS24": "method-and-scope",
    "PS25": "method-and-scope", "PS26": "method-and-scope", "PS27": "shared-game",
    "PS28": "evaluation", "PS29": "evaluation", "PS30": "benchmark",
    "PS31": "evaluation", "PS32": "method-and-scope", "PS33": "method-and-scope",
    "PS34": "benchmark", "PS35": "benchmark", "PS36": "benchmark",
    "PS37": "benchmark", "PS38": "gap-and-scope",
}

def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines() if line.strip()]

def split_parts(claim):
    # Keep meaning intact; split only at explicit comparison/conjunction boundaries.
    pieces = [p.strip(" .") for p in re.split(r";|(?<=\))\s+и\s+|\s+для\s+двух\s+игроков\s+", claim) if p.strip()]
    return pieces or [claim]

def main():
    ps = load_jsonl(ROOT / "data" / "claims.jsonl")
    cards = {r["id"]: r for r in load_jsonl(INPUT / "cards_scope.jsonl")}
    scope = {r["id"] for r in csv.DictReader((INPUT / "scope_v2.csv").open(encoding="utf-8-sig", newline="")) if r["role"] in {"основная", "связанная"}}
    rows=[]
    for item in ps:
        pid=item["id"]
        linked=MAP[pid]
        assert set(linked) <= scope, (pid, set(linked)-scope)
        parts=split_parts(item["claim"])
        rows.append({
            "ps_id": pid,
            "claim": item["claim"],
            **({"result_locator": item["url"] + "#" + item["json_pointer"]}
               if "json_pointer" in item else {}),
            "topic": item["topic"],
            "evidence_level": item["evidence_level"],
            "status": item["status"],
            "linked_cards": linked,
            "relation": RELATION[pid],
            "claim_parts": parts,
            "compound": len(parts)>1,
            "shared_observation": (
                "Оценка метода должна быть отделена от класса игры, метрики и ограничения источника."
                if item["status"] == "извлечено из обзора" else
                "Численный результат следует воспроизводить на тех же правилах, версии и профиле стратегии."
            ),
            "next_check": item["limitations"],
        })
    assert [r["ps_id"] for r in rows] == [f"PS{i:02}" for i in range(1,39)]
    OUT.mkdir(exist_ok=True)
    (OUT / "ps_claim_mapping.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rows), encoding="utf8")
    summary={
        "ps_records": len(rows),
        "scope_cards": len(scope),
        "mapped_cards": sorted({c for r in rows for c in r["linked_cards"]}),
        "mapped_card_count": len({c for r in rows for c in r["linked_cards"]}),
        "unmapped_scope_cards": sorted(scope - {c for r in rows for c in r["linked_cards"]}),
        "compound_claims": sum(r["compound"] for r in rows),
        "relations": {k: sum(r["relation"]==k for r in rows) for k in sorted({r["relation"] for r in rows})},
        "method": "curated semantic crosswalk; no claim was upgraded beyond its original evidence status",
    }
    (OUT / "crosswalk_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2)+"\n", encoding="utf8")
    md=["# Соответствие утверждений PS01–PS38 и карточек базы", "", f"Обработано записей PS: **{len(rows)}**. В рабочей выборке: **{len(scope)} карточки**.", "", "## Правило сопоставления", "", "Связь означает тематическую или методологическую опору, а не автоматическое доказательство тезиса. Статус исходного свидетельства сохранён; утверждения, извлечённые только из аннотации, не повышены до проверенных результатов.", "", "## Сводка", "", f"- Уникально связано карточек: **{summary['mapped_card_count']}**.", f"- Составных PS-утверждений: **{summary['compound_claims']}**.", f"- Карточек выборки пока не затронуто: **{len(summary['unmapped_scope_cards'])}**.", "- Полная детализация: `data/crosswalk/ps_claim_mapping.jsonl`.", "", "## Непокрытые карточки", "", "Список непокрытых карточек сохраняется в `data/crosswalk/crosswalk_summary.json`; это очередь для последующей проверки, а не удаление из базы.", "", "## Следующий шаг", "", "Для каждого составного утверждения нужно проверить отдельные части по первоисточнику или локальному эксперименту. Сначала рекомендуется пройти PS16, PS19, PS21, PS22 и PS23: у них есть локальные расчёты или сохранённые результаты, поэтому предметная проверка даст максимальную отдачу.", ""]
    (ROOT / "docs/reports/claim_crosswalk.md").write_text("\n".join(md), encoding="utf8")

if __name__ == "__main__":
    main()
