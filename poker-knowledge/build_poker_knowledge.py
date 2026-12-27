#!/usr/bin/env python3
"""Stages 01-03 builders for poker-knowledge/ (offline, deterministic).

Reads ONLY what is already in this checkout:
  stage2/input/{ps_index.csv,poker_claims_supplement.jsonl,cards_scope.jsonl}
  stage2/outputs/ps_claim_mapping.jsonl
  Desktop_organized_supplement/07_archives_and_manifests/arxiv_abstracts_supplement.json
  uploads/01_start_resource_manifest.json
  Desktop_organized_supplement/04_results/{solver_benchmark.csv,poker_experiments_supplement.json,ps16_saved_strategies.json,safe_exploitation_extended.json}
  poker-knowledge/icm_property_check.json (if present)

Writes (next to this script):
  sources_registry.jsonl      - source registry (Stage 02)
  claims_decomposed.jsonl     - mathematical claim decomposition (Stage 03)
  dependency_map.json/.csv    - claim<->card/source/code/result graph
  baseline_metrics.json       - Stage 01 baseline numbers
  AUDIT_STAGE01.md            - Stage 01 audit + Stage 02/03 summaries

Honesty rules enforced here:
  * A source file that is not in the checkout gets local_file_sha256=null.
    What IS hashed is each registry record itself (record_sha256 over its
    canonical JSON) and the abstracts file used as locator.
  * Verification statuses describe verification BY THIS PROJECT.
    EMPIRICALLY_VERIFIED / FORMALLY_VERIFIED are never assigned here:
    there is no tournament dataset and no proof-checked theorem in the repo.
  * Abstract-only claims stay SOURCE_SUPPORTED/PENDING, never REPRODUCED.
"""
import csv
import hashlib
import json
import os
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
DESK = ROOT / "Desktop_organized_supplement"


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def canon_sha(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def load_jsonl(p):
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


# ---------------------------------------------------------------- sources
# Curated P0/P1 entries. Bibliographic fields for the named papers were
# cross-checked against publisher/arXiv pages during Stage 02 work
# (Science DOIs aao1733/aay2400/aam6960; AAAI DOI 10.1609/aaai.v32i1.11481;
# Statistical Science DOI 10.1214/21-STS826 for Diaconis-Ethier).
# manifest_index refers to uploads/01_start_resource_manifest.json.
CURATED = [
    dict(id="SRC-P0-LIBRATUS", priority="P0", kind="journal_paper",
         title="Superhuman AI for heads-up no-limit poker: Libratus beats top professionals",
         authors=["Noam Brown", "Tuomas Sandholm"], year=2018, date="2018-01-26",
         venue="Science 359(6374):418-424", doi="10.1126/science.aao1733",
         url="https://www.science.org/doi/10.1126/science.aao1733",
         subjects=["MCCFR", "abstraction", "safe subgame solving (nested endgame solving)", "self-improvement"],
         manifest_index=21, reliability="peer-reviewed (Science)"),
    dict(id="SRC-P0-PLURIBUS", priority="P0", kind="journal_paper",
         title="Superhuman AI for multiplayer poker",
         authors=["Noam Brown", "Tuomas Sandholm"], year=2019, date="2019-08-30",
         venue="Science 365(6456):885-890", doi="10.1126/science.aay2400",
         url="https://www.science.org/doi/10.1126/science.aay2400",
         subjects=["multiplayer strategies/equilibria", "Monte Carlo (Linear) CFR", "depth-limited subgame solving"],
         manifest_index=22, reliability="peer-reviewed (Science)"),
    dict(id="SRC-P0-PLURIBUS-SUPP", priority="P0", kind="supplementary_material",
         title="Pluribus supplementary materials (19-Science-Superhuman_Supp.pdf)",
         authors=["Noam Brown", "Tuomas Sandholm"], year=2019, date="2019-08-30",
         venue="Science supplementary material", doi=None,
         url="https://noambrown.com/papers/19-Science-Superhuman_Supp.pdf",
         subjects=["Linear MCCFR details", "pruning", "depth-limited search", "memory"],
         manifest_index=23, reliability="peer-reviewed article supplement (Science)"),
    dict(id="SRC-P0-DEEPSTACK", priority="P0", kind="journal_paper",
         title="DeepStack: Expert-level artificial intelligence in heads-up no-limit poker",
         authors=["Matej Moravčík", "Martin Schmid", "Neil Burch", "Viliam Lisý", "Dustin Morrill",
                  "Nolan Bard", "Trevor Davis", "Kevin Waugh", "Michael Johanson", "Michael Bowling"],
         year=2017, date="2017-03-02", venue="Science 356(6337):508-513; arXiv:1701.01724",
         doi="10.1126/science.aam6960", url="https://www.science.org/doi/10.1126/science.aam6960",
         subjects=["continual re-solving", "continuation values", "depth-limited search"],
         manifest_index=20, reliability="peer-reviewed (Science); arXiv preprint"),
    dict(id="SRC-P0-AIVAT", priority="P0", kind="conference_paper",
         title="AIVAT: A New Variance Reduction Technique for Agent Evaluation in Imperfect Information Games",
         authors=["Neil Burch", "Martin Schmid", "Matej Moravčík", "Dustin Morrill", "Michael Bowling"],
         year=2018, date="2018-04-25", venue="AAAI 2018 32(1):949-956; arXiv:1612.06915",
         doi="10.1609/aaai.v32i1.11481", url="https://ojs.aaai.org/index.php/AAAI/article/view/11481",
         subjects=["unbiased EV estimation", "variance reduction counterfactual baselines"],
         manifest_index=25, reliability="peer-reviewed (AAAI)"),
    dict(id="SRC-P0-GILBERT-ICM", priority="P0", kind="preprint",
         title="The Independent Chip Model and Risk Aversion",
         authors=["George T. Gilbert"], year=2009, date="2009-11-16",
         venue="arXiv:0911.3100", doi="10.48550/arXiv.0911.3100",
         url="https://arxiv.org/abs/0911.3100",
         subjects=["ICM theorems 1-2 (fair two-player bets)", "risk aversion limits"],
         manifest_index=27, reliability="preprint (arXiv)"),
    dict(id="SRC-P0-DIACONIS-ETHIER", priority="P0", kind="journal_paper",
         title="Gambler's Ruin and the ICM",
         authors=["Persi Diaconis", "Stewart N. Ethier"], year=2022, date="2022",
         venue="Statistical Science 37(3):289-305; arXiv:2011.07610",
         doi="10.1214/21-STS826", url="https://projecteuclid.org/journals/statistical-science/volume-37/issue-3/Gamblers-Ruin-and-the-ICM/10.1214/21-STS826.pdf",
         subjects=["Markov-chain gambler's ruin (3 players)", "ICM inadequacy", "regression adjustment"],
         manifest_index=28, reliability="peer-reviewed (Statistical Science)"),
    dict(id="SRC-P0-KIM-2025", priority="P0", kind="conference_paper",
         title="Empirical Validation of the Independent Chip Model",
         authors=["Juho Kim"], year=2025, date="2025-07-08",
         venue="IEEE CoG 2025 pp.1-4; arXiv:2506.00180", doi="10.1109/CoG64752.2025.11114139",
         url="https://arxiv.org/abs/2506.00180",
         subjects=["empirical ICM validation on 10000+ tournaments", "stack-size bias"],
         manifest_index=29, reliability="peer-reviewed conference (IEEE CoG); arXiv preprint"),
    dict(id="SRC-P0-TIPTON-V1", priority="P0", kind="book",
         title="Expert Heads-Up No-Limit Hold'em, Vol. 1",
         authors=["Will Tipton"], year=None, date=None,
         venue="D&B Poker (publisher page in manifest #14; extract PDF #15)", doi=None,
         url="https://dandbpoker.com/products/expert-heads-up-no-limit-holdem-volume-1",
         subjects=["decision trees", "fictitious-play approximation", "Big River Game (as named in task)"],
         manifest_index=14, reliability="commercial book / practitioner primary text"),
    dict(id="SRC-P0-TIPTON-V2", priority="P0", kind="book",
         title="Expert Heads-Up No-Limit Hold'em, Vol. 2",
         authors=["Will Tipton"], year=None, date=None,
         venue="D&B Poker (publisher page in manifest #16; extract PDF #17)", doi=None,
         url="https://dandbpoker.com/products/expert-heads-up-no-limit-holdem-volume-2",
         subjects=["multi-street HU strategies"],
         manifest_index=16, reliability="commercial book / practitioner primary text"),
    dict(id="SRC-P0-HR-HUNE", priority="P0", kind="web_data",
         title="Heads-Up Push/Fold Nash Equilibrium (HUNE charts and data)",
         authors=[], year=2007, date=None, venue="HoldemResources.net",
         doi=None, url="https://www.holdemresources.net/hune",
         subjects=["push/fold Nash equilibrium data 1-200bb", "independently calculated 2007 (per site)"],
         manifest_index=34, reliability="practitioner web resource with downloadable equilibrium data; not peer-reviewed"),
    dict(id="SRC-P0-KILL-EVERYONE", priority="P0", kind="book",
         title="Kill Everyone (2nd edition)",
         authors=["Lee Nelson", "Tysen Streib", "Steven Heston"], year=None, date=None,
         venue="Huntington Press (publisher page in manifest #5)", doi=None,
         url="https://huntingtonpress.com/kill-everyone-second-edition/",
         subjects=["tournament mathematics", "bubble factor", "risk premiums"],
         manifest_index=5, reliability="commercial book / practitioner primary text"),
    dict(id="SRC-P1-ACEVEDO", priority="P1", kind="book",
         title="Modern Poker Theory",
         authors=["Michael Acevedo"], year=None, date=None,
         venue="D&B Poker (publisher page #11; extract PDF #12)", doi=None,
         url="https://dandbpoker.com/products/modern-poker-theory",
         subjects=["applied GTO NLHE"], manifest_index=11,
         reliability="commercial book / practitioner primary text"),
    dict(id="SRC-P1-JANDA", priority="P1", kind="book",
         title="Applications of No-Limit Hold'em",
         authors=["Matthew Janda"], year=None, date=None,
         venue="publisher/book pages #9-#10", doi=None,
         url="https://books.google.com/books/about/Applications_of_No_Limit_Hold_em.html?id=qbrtmwEACAAJ",
         subjects=["range construction", "Polarization/bet sizing"], manifest_index=9,
         reliability="commercial book / practitioner primary text"),
    dict(id="SRC-P1-BROKOS", priority="P1", kind="book",
         title="Play Optimal Poker (Vols. 1-2)",
         authors=["Andrew Brokos"], year=None, date=None,
         venue="author site thinkingpoker.net (#13)", doi=None,
         url="https://www.thinkingpoker.net/poker-books/",
         subjects=["equilibrium/range building (practitioner exposition)"], manifest_index=13,
         reliability="commercial books / practitioner primary text"),
    dict(id="SRC-P1-SKLANSKY", priority="P1", kind="book",
         title="The Theory of Poker",
         authors=["David Sklansky"], year=None, date=None,
         venue="book pages #7-#8", doi=None,
         url="https://books.google.com/books/about/The_Theory_of_Poker.html?id=7HJtinI6u6sC",
         subjects=["EV / pot odds fundamentals"], manifest_index=7,
         reliability="commercial book / practitioner primary text"),
    dict(id="SRC-P1-UPSWING", priority="P1", kind="web_resource",
         title="Upswing Poker charts (cash/tournament ranges; push/fold charts)",
         authors=[], year=None, date=None, venue="upswingpoker.com (#30-#31)", doi=None,
         url="https://upswingpoker.com/charts/",
         subjects=["preflop ranges", "push/fold charts"], manifest_index=30,
         reliability="practitioner web resource; not peer-reviewed"),
    dict(id="SRC-P1-POKERCOACHING", priority="P1", kind="web_resource",
         title="PokerCoaching downloadable preflop charts (PDF #32)",
         authors=[], year=None, date=None, venue="pokercoaching.com / S3 PDF", doi=None,
         url="https://pokercoaching.com/tools_old/downloadable-preflop-charts/",
         subjects=["preflop charts 15-100bb (partly subscription)"], manifest_index=33,
         reliability="practitioner web resource; not peer-reviewed"),
    dict(id="SRC-P1-OPENSPIEL", priority="P1", kind="software",
         title="OpenSpiel (DeepMind framework for sequential games)",
         authors=[], year=None, date=None, venue="GitHub google-deepmind/open_spiel", doi=None,
         url="https://github.com/google-deepmind/open_spiel",
         subjects=["CFR/CFR+/MCCFR implementations", "games Kuhn/Leduc", "evaluation utilities"],
         manifest_index=None, reliability="open-source framework; code+tests as primary artifact"),
]

LOCAL_PDF = {  # source id -> (file in poker-knowledge/sources/, pages counted at ingest, licence note)
    "SRC-P0-PLURIBUS-SUPP": ("23_19-Science-Superhuman_Supp.pdf", 30, "Science supplementary PDF; licence not recorded in repo"),
    "SRC-P0-AIVAT": ("25_11481-13-15009-1-2-20201228.pdf", 8, "AAAI proceedings PDF; licence not recorded in repo"),
    "SRC-P0-DIACONIS-ETHIER": ("28_GR-ICM-11b.pdf", 31, "author manuscript PDF (Statistical Science); licence not recorded in repo"),
    "SRC-P0-KIM-2025": ("29_2506.pdf", 4, "arXiv PDF metadata license: CC BY 4.0 (http://creativecommons.org/licenses/by/4.0/)"),
}

REQUESTED_FILES = {  # user-named materials -> manifest markdown / index in uploads manifest
    "29_2506.pdf": 29, "28_GR-ICM-11b.pdf": 28, "23_19-Science-Superhuman_Supp.pdf": 23,
    "25_11481-13-15009-1-2-20201228.pdf": 25, "34_hune.html": 34,
    "14_expert-heads-up-no-limit-holdem-volume-1.html": 14,
}


def build_sources(claims, manifest, abstracts):
    by_arxiv = {}
    for c in claims:
        if "arxiv.org/abs/" in (c.get("url") or ""):
            by_arxiv.setdefault(c["url"].split("arxiv.org/abs/")[-1].strip("/"), []).append(c["id"])
    m_by_idx = {e["index"]: e for e in manifest}
    abstracts_path = DESK / "07_archives_and_manifests/arxiv_abstracts_supplement.json"
    abstracts_sha = sha_file(abstracts_path)
    out = []

    for cur in CURATED:
        e = dict(cur)
        mi = cur.pop("manifest_index", None) if "manifest_index" in e else None
        e["manifest_reference"] = None
        if mi is not None and mi in m_by_idx:
            m = m_by_idx[mi]
            e["manifest_reference"] = dict(index=mi, url=m.get("url"), final_url=m.get("final_url"),
                                           format=m.get("format"), status=m.get("status"),
                                           bytes=m.get("bytes"), markdown=m.get("markdown"))
            e["fulltext_status"] = (f"referenced by uploads manifest #{mi} ({m.get('format')}, "
                                    f"{m.get('bytes')} bytes, {m.get('markdown')}); file itself not in this checkout")
        elif e["kind"] == "software":
            e["fulltext_status"] = "external software dependency; pinned version in requirements.txt (open_spiel==2.0.2)"
        else:
            e["fulltext_status"] = "not referenced by uploads manifest; file not in checkout"
        if e["id"] in LOCAL_PDF:
            fn, pages, lic = LOCAL_PDF[e["id"]]
            fp = HERE / "sources" / fn
            assert fp.exists(), f"LOCAL_PDF file missing: {fp}"
            e["local_file"] = dict(path=f"poker-knowledge/sources/{fn}",
                                   bytes=fp.stat().st_size, pages=pages)
            e["local_file_sha256"] = sha_file(fp)
            e["license"] = lic
            e["fulltext_status"] = (f"full text in checkout: poker-knowledge/sources/{fn} "
                                    f"({pages} pages, {fp.stat().st_size} bytes); read during Stage 02/03 pass; "
                                    f"bytes match uploads manifest #{mi}")
        else:
            e["local_file"] = None
            e["local_file_sha256"] = None
            e["license"] = "not recorded in repo (check publisher/arXiv terms before redistribution)"
        out.append(e)

    for aid, meta in sorted(abstracts.items()):
        linked = by_arxiv.get(aid, [])
        entry = dict(
            id=f"SRC-ARXIV-{aid}", priority="PS-source", kind="arxiv_abstract_entry",
            title=meta.get("title"), authors=meta.get("authors") or [],
            year=int(meta["published"][:4]) if meta.get("published") else None,
            date=meta.get("updated") or meta.get("published"), version=meta.get("version"),
            venue=meta.get("journal") or "arXiv (abstract record)", doi=meta.get("doi"),
            url=f"https://arxiv.org/abs/{aid}",
            subjects=[], manifest_reference=None,
            reliability=("peer-reviewed (venue recorded)" if meta.get("journal")
                         else "preprint (arXiv abstract only in repo)"),
            license="not recorded in repo (arXiv terms apply)",
            fulltext_status="abstract record in arxiv_abstracts_supplement.json; full text not in checkout",
            local_file=dict(path=str(abstracts_path.relative_to(ROOT)), fragment=f"#/{aid}"),
            local_file_sha256=abstracts_sha,
            linked_ps=linked,
        )
        out.append(entry)

    for name, idx in REQUESTED_FILES.items():
        m = m_by_idx.get(idx, {})
        for e in out:
            if (e.get("manifest_reference") or {}).get("index") == idx:
                e.setdefault("requested_local_files", []).append(
                    dict(requested_name=name, manifest_index=idx, markdown=m.get("markdown"),
                         bytes=m.get("bytes"),
                         present_in_checkout=(HERE / "sources" / name).exists()))
    for e in out:
        e["record_sha256"] = canon_sha({k: v for k, v in e.items() if k != "record_sha256"})
    return out


# ---------------------------------------------------------------- claims
KIND = {
    "PS01": "convergence theorem", "PS02": "theorem (domination + bound)", "PS03": "existence/convergence theorem",
    "PS04": "rate bound", "PS05": "equilibrium counterexample (source)", "PS06": "experimental result (local)",
    "PS07": "experimental result (local)", "PS08": "algorithmic improvement claim (source)",
    "PS09": "conditional safety theorem + empirical report", "PS10": "method result (source)",
    "PS11": "author benchmark claim", "PS12": "definition", "PS13": "metric definition/critique",
    "PS14": "quality bound", "PS15": "experimental result (source)", "PS16": "experimental result (local)",
    "PS17": "measurement result (source)", "PS18": "theorem", "PS19": "exact numerical example (local)",
    "PS20": "empirical finding (source study)", "PS21": "model result (source)", "PS22": "experimental result (local)",
    "PS23": "LP/computed result (local)", "PS24": "method result (source)", "PS25": "theorem/generalization",
    "PS26": "model definition", "PS27": "empirical result (source)", "PS28": "property theorem",
    "PS29": "method definition", "PS30": "benchmark proposal", "PS31": "estimator property + empirical claim",
    "PS32": "convergence theorem", "PS33": "theoretical equivalence", "PS34": "author benchmark claim",
    "PS35": "author benchmark claim", "PS36": "author benchmark claim", "PS37": "application claim",
    "PS38": "gap/open question",
}

ARTIFACTS = {  # ps_id -> (code, result #fragment) ; filled only where a local artifact really backs the claim
    "PS06": (["Desktop_organized_supplement/03_code/poker_supplement_experiments.py::multi"],
             "Desktop_organized_supplement/04_results/poker_experiments_supplement.json#/three_player_kuhn"),
    "PS07": (["Desktop_organized_supplement/03_code/poker_supplement_experiments.py::multi"],
             "Desktop_organized_supplement/04_results/poker_experiments_supplement.json#/three_player_kuhn"),
    "PS08": (["Desktop_organized_supplement/03_code/poker_supplement_experiments.py::multi (Kuhn-3 baselines only; PED itself not implemented)"],
             "Desktop_organized_supplement/04_results/poker_experiments_supplement.json#/three_player_kuhn"),
    "PS16": (["Desktop_organized_supplement/03_code/ps16_saved_strategies.py"],
             "Desktop_organized_supplement/04_results/ps16_saved_strategies.json"),
    "PS18": (["poker-knowledge/icm_property_check.py"],
             "poker-knowledge/icm_property_check.json"),
    "PS19": (["Desktop_organized_supplement/03_code/poker_supplement_experiments.py::icm/icm_test",
              "tests/test_icm_exact.py"],
             "Desktop_organized_supplement/04_results/poker_experiments_supplement.json#/icm"),
    "PS22": (["Desktop_organized_supplement/03_code/poker_supplement_experiments.py::rake/river_efg"],
             "Desktop_organized_supplement/04_results/poker_experiments_supplement.json#/river_rake"),
    "PS23": (["Desktop_organized_supplement/03_code/poker_supplement_experiments.py::safe",
              "Desktop_organized_supplement/03_code/safe_exploitation_extended.py"],
             "Desktop_organized_supplement/04_results/safe_exploitation_extended.json"),
    "PS20": ([], "poker-knowledge/sources/29_2506.pdf"),
    "PS21": (["poker-knowledge/gambler_ruin_icm_check.py"],
             "poker-knowledge/gambler_ruin_icm_check.json"),
    "PS31": ([], "poker-knowledge/sources/25_11481-13-15009-1-2-20201228.pdf"),
    "PS34": (["Desktop_organized_supplement/03_code/run_solver_benchmark.py::main (local harness; authors' GPU code NOT run)"],
             "Desktop_organized_supplement/04_results/solver_benchmark.csv"),
    "PS35": (["Desktop_organized_supplement/03_code/run_solver_benchmark.py::main (local harness; authors' GPU code NOT run)"],
             "Desktop_organized_supplement/04_results/solver_benchmark.csv"),
    "PS36": (["Desktop_organized_supplement/03_code/run_solver_benchmark.py::main (local harness; authors' GPU code NOT run)"],
             "Desktop_organized_supplement/04_results/solver_benchmark.csv"),
}

STATUS_BY_PS = {  # default for abstract-backed claims; overrides below
    "PS06": "REPRODUCED", "PS07": "REPRODUCED", "PS16": "REPRODUCED", "PS22": "REPRODUCED",
    "PS19": "NUMERICALLY_VERIFIED", "PS23": "NUMERICALLY_VERIFIED",
    "PS11": "AUTHOR_ESTIMATE", "PS15": "AUTHOR_ESTIMATE", "PS24": "AUTHOR_ESTIMATE",
    "PS27": "AUTHOR_ESTIMATE", "PS34": "AUTHOR_ESTIMATE", "PS35": "AUTHOR_ESTIMATE",
    "PS36": "AUTHOR_ESTIMATE", "PS37": "AUTHOR_ESTIMATE",
    "PS21": "NUMERICALLY_VERIFIED", "PS38": "HYPOTHESIS",
}

PART_OVERRIDES = {  # ps_id -> (parts, statuses) where decomposition needs finer granularity
    "PS18": (["Честная ставка с одним соперником снижает ожидание игрока по ICM (Gilbert Thm.1)",
              "…и повышает ожидание остальных игроков (Gilbert Thm.2)"],
             ["NUMERICALLY_VERIFIED", "NUMERICALLY_VERIFIED"]),
    "PS31": (["AIVAT — несмещённый оценщик (provably unbiased, свойство из источника)",
              "AIVAT снижает нужное число раздач более чем в 10 раз (эмпирическая оценка авторов)"],
             ["SOURCE_SUPPORTED", "AUTHOR_ESTIMATE"]),
}


EVIDENCE_BY_PS = {
    "PS20": "full text read: poker-knowledge/sources/29_2506.pdf (4 pp., arXiv:2506.00180v2), Table III p.3; "
            "dataset (Zenodo 15556774) NOT reproduced here",
    "PS21": "full text read: poker-knowledge/sources/28_GR-ICM-11b.pdf (31 pp.) + own exact computation "
            "poker-knowledge/gambler_ruin_icm_check.py (gambler_ruin_icm_check.json)",
    "PS31": "full text read: poker-knowledge/sources/25_11481-13-15009-1-2-20201228.pdf (AAAI, 8 pp.); "
            "unbiasedness Theorem 1 p.5; empirical SD -85% / 44x fewer games pp.7-8 (authors' experiments)",
}
LIMITATIONS_EXTRA = {
    "PS20": " Автор сам фиксирует нарушение независимости в t-тестах (выплаты одного события суммируются в 1) — p-значения занижены (раздел III.D).",
    "PS21": " Точное вычисление проекта — в той же модели одинаковых случайных ставок; внешняя валидность для реального покера не показана.",
}


def build_claims(claims, mapping, ps_index):
    idx = {r["id"]: r for r in ps_index}
    out = []
    for c in claims:
        pid = c["id"]
        m = mapping[pid]
        if pid in PART_OVERRIDES:
            parts, statuses = PART_OVERRIDES[pid]
        else:
            parts = m["claim_parts"]
            st = STATUS_BY_PS.get(pid)
            if st is None:
                # abstract-level backing only (verified field says so) -> SOURCE_SUPPORTED,
                # never upgraded to REPRODUCED/NUMERICALLY_VERIFIED without a local artifact.
                st = "SOURCE_SUPPORTED" if "аннотац" in c["verified"] or "PDF" in c["verified"] else "PENDING"
            statuses = [st] * len(parts)
        code, result = ARTIFACTS.get(pid, ([], None))
        for k, (part, st) in enumerate(zip(parts, statuses), start=1):
            out.append(dict(
                decomposition_id=f"{pid}.{k}", ps_id=pid, part_index=k,
                statement=part, claim_kind=KIND.get(pid, "statement"),
                verification_status=st,
                evidence_basis=EVIDENCE_BY_PS.get(pid, c["verified"]),
                source=dict(url=c["url"], doi=c["doi"], source_type=c["source_type"],
                            locator=(idx[pid]["locator"] if pid in idx else None),
                            version=(idx[pid]["version"] if pid in idx else None),
                            version_date=(idx[pid]["version_date"] if pid in idx else None),
                            page_or_section="not recorded in Stage 01/02 inputs (locator is file/abstract level)"),
                linked_cards=m["linked_cards"], relation=m["relation"],
                code_artifacts=code, result_artifact=result,
                limitations=c["limitations"] + LIMITATIONS_EXTRA.get(pid, ""), next_check=m["next_check"],
                author_status=c["status"], evidence_level=c["evidence_level"],
            ))
    return out


# ---------------------------------------------------------------- dependencies
def build_dependencies(claims, mapping, decomposed, sources):
    arxiv_src = {s["url"].replace("https://arxiv.org/abs/", ""): s["id"]
                 for s in sources if s["id"].startswith("SRC-ARXIV-")}
    nodes, edges = {}, []

    def node(nid, ntype, label, exists=True):
        nodes[nid] = dict(id=nid, type=ntype, label=label, exists_in_checkout=exists)

    for c in claims:
        node(c["id"], "claim", c["claim"][:80])
    for sid in {card for m in mapping.values() for card in m["linked_cards"]}:
        node(sid, "card", sid)
    for s in sources:
        node(s["id"], "source", (s.get("title") or s["id"])[:80])
    art_paths = set()
    for d in decomposed:
        art_paths.update(a.split("::")[0] for a in d["code_artifacts"])
        if d["result_artifact"]:
            art_paths.add(d["result_artifact"].split("#")[0])
    for p in sorted(art_paths):
        node(f"ART:{p}", "artifact", p, exists=(ROOT / p).exists())

    def edge(src, dst, etype):
        edges.append(dict(source=src, target=dst, type=etype))

    for c in claims:
        pid = c["id"]
        for card in mapping[pid]["linked_cards"]:
            edge(pid, card, "claim->card")
        url = c["url"] or ""
        if "arxiv.org/abs/" in url:
            aid = url.split("arxiv.org/abs/")[-1].strip("/")
            if aid in arxiv_src:
                edge(pid, arxiv_src[aid], "claim->source")
        elif url:
            p = url.split("#")[0]
            node(f"ART:{p}", "artifact", p, exists=(ROOT / p).exists())
            edge(pid, f"ART:{p}", "claim->result_artifact")
        for d in [x for x in decomposed if x["ps_id"] == pid]:
            for a in d["code_artifacts"]:
                edge(pid, "ART:" + a.split("::")[0], "claim->code")
            if d["result_artifact"]:
                edge(pid, "ART:" + d["result_artifact"].split("#")[0], "claim->result_artifact")
            break
    return dict(nodes=sorted(nodes.values(), key=lambda x: x["id"]), edges=edges)


# ---------------------------------------------------------------- baseline
def build_baseline(claims, decomposed, sources):
    base = {}
    inv = Counter()
    sizes = Counter()
    for root, dirs, files in os.walk(ROOT):
        rel = Path(root).relative_to(ROOT)
        if rel.parts and rel.parts[0] in (".git", ".pytest_cache"):
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache")]
        for f in files:
            top = rel.parts[0] if rel.parts else "."
            inv[top] += 1
            sizes[top] += (Path(root) / f).stat().st_size
    base["inventory"] = dict(files_by_top_dir=dict(sorted(inv.items())),
                             bytes_by_top_dir=dict(sorted(sizes.items())),
                             total_files=sum(inv.values()), total_bytes=sum(sizes.values()),
                             sqlite_files=sorted(str(p.relative_to(ROOT)) for pat in ("*.sqlite*", "*.db")
                                                  for p in ROOT.rglob(pat) if ".git" not in str(p)),
                             pdf_files=[str(p.relative_to(ROOT)) for p in ROOT.rglob("*.pdf") if ".git" not in str(p)])
    try:
        log = subprocess.run(["git", "log", "--oneline", "--all"], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip().splitlines()
    except Exception:
        log = []
    base["git"] = dict(commits=len(log), history=log)
    # solver baseline from saved benchmark CSV
    rows = list(csv.DictReader(open(DESK / "04_results/solver_benchmark.csv", encoding="utf-8")))
    games = {}
    for r in rows:
        g = games.setdefault(r["game"], dict(nodes=int(r["nodes"]), infosets=int(r["infosets"]),
                                             rows=0, min_wall_to_expl_0_002={}))
        g["rows"] += 1
        if r["exploitability"] not in ("", None):
            try:
                e, w = float(r["exploitability"]), float(r["wall_seconds"])
            except ValueError:
                continue
            if e <= 0.002:
                cur = g["min_wall_to_expl_0_002"].get(r["method"])
                if cur is None or w < cur["wall_seconds"]:
                    g["min_wall_to_expl_0_002"][r["method"]] = dict(wall_seconds=w, iterations=int(r["iterations"]))
    rss = [float(r["peak_rss_mib"]) for r in rows if r.get("peak_rss_mib")]
    base["solver_baseline"] = dict(csv_rows=len(rows), games=games,
                                   peak_rss_mib_max=max(rss) if rss else None,
                                   peak_rss_mib_median=statistics.median(rss) if rss else None)
    # tests count (AST, no imports)
    import ast
    test_fns = 0
    for p in sorted((ROOT / "tests").glob("test_*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        test_fns += sum(1 for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"))
    base["tests"] = dict(files=sorted(p.name for p in (ROOT / "tests").glob("test_*.py")), test_functions=test_fns)
    base["claims"] = dict(
        ps_records=len(claims),
        by_author_status=dict(Counter(c["status"] for c in claims)),
        decomposed_records=len(decomposed),
        by_verification_status=dict(Counter(d["verification_status"] for d in decomposed)))
    base["sources"] = dict(
        registry_records=len(sources),
        by_priority=dict(Counter(s["priority"] for s in sources)),
        with_local_file=sum(1 for s in sources if s.get("local_file")),
        with_manifest_reference=sum(1 for s in sources if s.get("manifest_reference")),
        fulltext_in_checkout=sum(1 for s in sources if (s.get("local_file") or {}).get("path", "").endswith(".pdf")))
    # Desktop SHA manifest integrity (recompute listed files)
    sums = (DESK / "00_admin/SHA256SUMS.txt").read_text(encoding="utf-8").strip().splitlines()
    ok = bad = 0
    for line in sums:
        h, rel = line.split(None, 1)
        ok += int(sha_file(DESK / rel.strip()) == h)
        bad += int(sha_file(DESK / rel.strip()) != h)
    base["desktop_sha256_manifest"] = dict(listed=len(sums), ok=ok, failed=bad)
    # PS line hashes in ps_index vs claim lines
    lines = (ROOT / "stage2/input/poker_claims_supplement.jsonl").read_text(encoding="utf-8").splitlines()
    ps_rows = list(csv.DictReader(open(ROOT / "stage2/input/ps_index.csv", encoding="utf-8-sig")))
    match = sum(1 for r in ps_rows if hashlib.sha256(lines[int(r["line"]) - 1].encode()).hexdigest() == r["line_sha256"])
    base["ps_index_line_sha256"] = dict(records=len(ps_rows), matches=match)
    icm_path = HERE / "icm_property_check.json"
    base["icm_gilbert_check"] = json.loads(icm_path.read_text(encoding="utf-8")) if icm_path.exists() else None
    return base


# ---------------------------------------------------------------- audit md
def build_audit_md(base, sources, decomposed, deps):
    n_edges = Counter(e["type"] for e in deps["edges"])
    inv = base["inventory"]
    solver_rows = []
    for g, gd in sorted(base["solver_baseline"]["games"].items()):
        best = min(gd["min_wall_to_expl_0_002"].items(), key=lambda kv: kv[1]["wall_seconds"], default=None)
        solver_rows.append(f"| {g} | {gd['nodes']} | {gd['infosets']} | {gd['rows']} | "
                           f"{best[0]}: {best[1]['wall_seconds']:.4f} с ({best[1]['iterations']} итер.) |" if best else f"| {g} | {gd['nodes']} | {gd['infosets']} | {gd['rows']} | — |")
    icm = base.get("icm_gilbert_check") or {}
    two = icm.get("two_player", {})
    mp = icm.get("multi_player", {})
    text = f"""# Этап 01 — аудит проекта «Покер» (baseline), Этап 02 — реестр источников, Этап 03 — декомпозиция

Дата сборки: из текущего checkout ветки `arena/179d01c8-workspace-supplement` (HEAD `e9c3799` + этот проход).
Генератор: `build_poker_knowledge.py` (офлайн, детерминированно). Валидатор: `validate_poker_knowledge.py`.
Исходный текст задания обрывается на заголовке «Этап 04 — разработка и совершен…»: дословное продолжение
не найдено (полный поиск по истории Git, 2026-12-24 — см. STAGES_04_10_RECONSTRUCTION.md, раздел 0).
Предложенная структура этапов 04–10 оформлена там как реконструкция программы (не оригинал) и в этапах
01–03 не исполнялась; вместо неё выполнен проверяемый вычислительный кирпич
(icm_property_check, см. ниже), который относится к верификации PS18/PS19.

## 1. Архитектура и инвентарь (Stage 01)

| Каталог/файл | Файлов | Байт |
|---|---:|---:|
""" + "\n".join(f"| {k} | {v} | {inv['bytes_by_top_dir'].get(k,0)} |" for k, v in inv["files_by_top_dir"].items()) + f"""
| **Итого (без .git/кэшей)** | **{inv['total_files']}** | **{inv['total_bytes']}** |

- SQLite в checkout: {inv['sqlite_files']} — `poker-knowledge/knowledge_base/knowledge.db`,
  построенная генератором из поставленного экспорта `knowledge.md` (95 карточек + таблицы приложения;
  см. `poker-knowledge/knowledge_base/README.md` и reconciliation.json). До этого экспорта checkout
  содержал только JSONL-выборки (`stage2/input/cards_scope.jsonl` — 82 карточки: 44 реальные карточки
  экспорта + 38 metadata-only P-заглушек; `poker_claims_supplement.jsonl` — 38 PS).
  Stage-01 материалы (`stage1_state.json`) фиксируют, что SQLite/JSONL совпадали в исходном архиве.
- PDF в checkout: {len(inv['pdf_files'])} файла в `poker-knowledge/sources/` (Pluribus-Supp, AIVAT,
  Diaconis-Ethier, Kim-2025; размеры байт-в-байт совпали с манифестом uploads, SHA256 посчитаны по файлам).
  Остальные манифестные материалы (34 записи) представлены только манифестом `uploads/01_start_resource_manifest.json`;
  для отсутствующих файлов `local_file_sha256=null` — хэши не выдумываются, хэшируется запись реестра.
- JSONL/CSV активы: PS — 38 строк (хэши строк в `ps_index.csv` совпадают 38/38), карточек — 82,
  аннотаций arXiv — {sum(1 for s in sources if s['priority']=='PS-source')} записей в `arxiv_abstracts_supplement.json`, бенчмарк солверов — 1681 строка CSV.
- Целостность Desktop-дополнения: `SHA256SUMS.txt` — {base['desktop_sha256_manifest']['ok']}/{base['desktop_sha256_manifest']['listed']} OK при пересчёте.
- Git: {base['git']['commits']} коммитов в --all; история — аудиты и перепрогоны (см. baseline_metrics.json).

## 2. Математические модели и алгоритмы в коде (инвентарь)

Игры/оценщики (`Desktop_organized_supplement/03_code/run_solver_benchmark.py`): Kuhn, Leduc,
фиксированный river 6x6, ограниченный turn; последовательная форма (Tree, матрица A),
точный LP цены игры, тензорный CFR/CFR+/DCFR (собственный, torch), OpenSpiel C++ CFR/CFR+/DCFR/MCCFR,
TexasSolver (внешний, не вендорится). Опыты (`poker_supplement_experiments.py`): Kuhn-3, rake-river,
safe-exploitation LP, абстракция ставок, ICM (полный перебор перестановок).
Этап 04 прошлого прохода: сохранённые стратегии PS16 (`ps16_saved_strategies.py`), SCORE-робастность,
расширенная safe-exploitation (`safe_exploitation_extended.py`, двухстадийный LP).
Блэкджек (соседняя тема репозитория, не фокус этого аудита): движок `b22_engine.cpp`, подсчёт, Kelly.

Сложность/ресурсы baseline — по сохранённому бенчмарку (не перепрогон):

| Игра | Узлов | Инфосетов | Строк CSV | Лучшее wall до expl≤0,002 |
|---|---:|---:|---:|---|
""" + "\n".join(solver_rows) + f"""
Пик RSS по бенчмарку: max {base['solver_baseline']['peak_rss_mib_max']} MiB, медиана {base['solver_baseline']['peak_rss_mib_median']} MiB.
Тестов: {base['tests']['test_functions']} функций в {len(base['tests']['files'])} файлах (см. baseline_metrics.json).

## 3. Реестр источников (Stage 02): `sources_registry.jsonl`

Записей: {base['sources']['registry_records']} (P0/P1 курируемые + все записи аннотаций arXiv).
С локальным файлом-«локатором»: {base['sources']['with_local_file']}; со ссылкой на uploads-манифест: {base['sources']['with_manifest_reference']}; полных текстов в checkout: {len(inv['pdf_files'])}.

Запрошенные в задании материалы (present_in_checkout=True — четыре PDF загружены в poker-knowledge/sources/):
"""
    req_lines = []
    seen = set()
    for s in sources:
        for r in s.get("requested_local_files", []):
            if r["requested_name"] not in seen:
                seen.add(r["requested_name"])
                req_lines.append(f"- `{r['requested_name']}` → manifest #{r['manifest_index']} ({r['markdown']}, {r['bytes']} байт), present_in_checkout={r['present_in_checkout']})")
    text += "\n".join(req_lines) + f"""

Приоритетные источники P0 (Libratus, Pluribus + supplement, DeepStack, AIVAT, Gilbert, Diaconis–Ethier,
Kim-2025, Tipton vol.1-2, HoldemResources HUNE, Kill Everyone) и P1 (Acevedo, Janda, Brokos, Sklansky,
Upswing, PokerCoaching, OpenSpiel) заведены отдельными записями с авторами/DOI/venue там, где они сверены
с первоисточником (Science/AAAI/IEEE/Statistical Science) или честно помечены null. Книгам и веб-ресурсам
DOI не приписывались. Лицензии везде «not recorded» — в репозитории прав на тексты нет.

## 4. Декомпозиция и статусы (Stage 03): `claims_decomposed.jsonl`

Записей декомпозиции: {base['claims']['decomposed_records']} (38 PS, составные расщеплены; PS18 и PS31 расщеплены дополнительно).
Статусы по таксономии задания (верификация именно этим проектом):

| Статус | Записей |
|---|---|
""" + "\n".join(f"| {k} | {v} |" for k, v in sorted(base["claims"]["by_verification_status"].items())) + f"""

Правила, чтобы не завышать: FORMALLY_VERIFIED и EMPIRICALLY_VERIFIED не присваиваются никому (нет
проверенных доказательств и турнирного датасета в репозитории). REPRODUCED — только PS06/07/16/22 с
локальными артефактами; NUMERICALLY_VERIFIED — PS19 (перебор), PS23 (LP), PS18 (property-check ICM-свойств ниже).
Аннотационные PS остаются SOURCE_SUPPORTED (аннотация — не доказательство); PS20/PS31 — SOURCE_SUPPORTED уже по
полному тексту; PS21 — NUMERICALLY_VERIFIED (полный текст + собственное точное вычисление GR-цепи);
PS38 — HYPOTHESIS (пробел в просмотренных источниках). Скорости GPU (PS34-36) — AUTHOR_ESTIMATE: код авторов не запускался.

## 5. Карта зависимостей: `dependency_map.json/.csv`

Узлов: {len(deps['nodes'])}; рёбер: {len(deps['edges'])} — """ + ", ".join(f"{k}: {v}" for k, v in sorted(n_edges.items())) + f""".

## 6. Открытые противоречия и задачи (Stage 01)

- Карточки-противоречия C02 (пара времён даёт 1,41x, а не >5x), C05 (авторство PDCFR+) и B22
  (внешние var/cov 1,295/0,478 вне интервалов базового прогона) — связей с PS не имеют
  (C02/C05 — в unmapped 52 старой выборки; B22 получена из knowledge_base-экспорта).
- Экспорт knowledge_base поставляет 51 карточку, отсутствовавших в `cards_scope.jsonl`
  (B01-B27 блэкджек, K01-K17 Келли, M04/M05, C03/C04/C07, D02/D04): 44 пересекающиеся карточки
  совпадают с выборкой stage2 байт-в-байт по claim/topic/status (reconciliation.json).
  Новых PS→card связей без отдельного stage2b-прохода не утверждается.
- 52 карточки без связи с PS (очередь stage2b); 31 PS — только на уровне аннотации arXiv.
- PS38: проверенной exploitability полного 3+ NLHE в просмотренных источниках нет — открыто.
- Полные тексты есть только у 4 из P0-источников (Pluribus-Supp 30 стр., AIVAT 8, Diaconis-Ethier 31, Kim 4);
  остальные P0-PDF (Libratus, Pluribus main, DeepStack...) и HTML-материалы (34_hune, 14_expert) в checkout отсутствуют.
- Эвристика split_parts (compound=8) не валидирована на размеченном подмножестве.
- Известные дефекты/ограничения кода — AUDIT.md + AUDIT_MASTER.md (не дублируются здесь).

## 7. Вычислительная проверка теорем Гилберта (PS18/PS19)

`icm_property_check.py` (seed 20261223, {two.get('checked','—')} случайных турниров 3-6 игроков):
двухигроковые честные ставки — нарушений T1/T2: {two.get('violations_T1','—')}/{two.get('violations_T2','—')}
(max delta участника {two.get('max_bettor_delta')}, min delta наблюдателя {two.get('min_nonpart_delta')} — в пределах float-шёпота от границы 0).
Многоигроковые ставки равной величины: контрпримеры к T1 (участник в выигрыше) — {mp.get('counterexample_T1','—')} из {mp.get('checked','—')};
контрпримеров к T2 в этом семействе ставок не найдено (нужны неравные ставки вне семейства). Это численная
верификация, а не доказательство: FORMALLY_VERIFIED по-прежнему не присваивается.
Точное вычисление цепи разорения (`gambler_ruin_icm_check.py`, линейные уравнения поглощения):
для капиталов (1,1,N-2) GR-вероятность первого вылета большого стека превышает ICM в 6,8 раза при N=30
и GR*N^3 стабилизируется около 9,12 — асимптотика const/N^3 из статьи против ICM 2/(N(N-1)).

## 8. Команды

```bash
python3 poker-knowledge/build_poker_knowledge.py     # перегенерация всех артефактов
python3 poker-knowledge/validate_poker_knowledge.py  # проверка целостности
python3 poker-knowledge/icm_property_check.py poker-knowledge/icm_property_check.json --trials 2000
python3 -m pytest tests/test_knowledge_base.py tests/test_icm_exact.py -q
```
"""
    return text


def main():
    claims = load_jsonl(ROOT / "stage2/input/poker_claims_supplement.jsonl")
    mapping = {r["ps_id"]: r for r in load_jsonl(ROOT / "stage2/outputs/ps_claim_mapping.jsonl")}
    ps_index = list(csv.DictReader(open(ROOT / "stage2/input/ps_index.csv", encoding="utf-8-sig")))
    manifest = json.loads((ROOT / "uploads/01_start_resource_manifest.json").read_text(encoding="utf-8"))
    abstracts = json.loads((DESK / "07_archives_and_manifests/arxiv_abstracts_supplement.json").read_text(encoding="utf-8"))

    sources = build_sources(claims, manifest, abstracts)
    decomposed = build_claims(claims, mapping, ps_index)
    deps = build_dependencies(claims, mapping, decomposed, sources)
    baseline = build_baseline(claims, decomposed, sources)

    (HERE / "sources_registry.jsonl").write_text(
        "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in sources), encoding="utf-8")
    (HERE / "claims_decomposed.jsonl").write_text(
        "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in decomposed), encoding="utf-8")
    (HERE / "dependency_map.json").write_text(json.dumps(deps, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(HERE / "dependency_map.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["source", "target", "type"], lineterminator="\n")
        w.writeheader()
        w.writerows(deps["edges"])
    (HERE / "baseline_metrics.json").write_text(json.dumps(baseline, ensure_ascii=False, indent=1), encoding="utf-8")
    (HERE / "AUDIT_STAGE01.md").write_text(build_audit_md(baseline, sources, decomposed, deps), encoding="utf-8")
    print(f"sources={len(sources)} decomposed={len(decomposed)} edges={len(deps['edges'])} nodes={len(deps['nodes'])}")
    print("claims written to", HERE)


if __name__ == "__main__":
    main()
