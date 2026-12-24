#!/usr/bin/env python3
"""Ссылки, дубликаты, SHA-256:  python finalize_supplement.py ПУТЬ/uploads [--offline]   (из папки 03_code; без --offline нужен curl)
AUDIT P2: --offline пропускает HTTP-проверки URL и только перегенерирует манифест дубликатов и SHA256SUMS — целостность можно пересобрать без сети."""
import hashlib, json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--offline"):
    print(__doc__); raise SystemExit(2)
OFFLINE = len(sys.argv) == 3
U = os.path.abspath(sys.argv[1]); R = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); D = time.strftime("%Y-%m-%d")
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
def http(u):
    s = subprocess.run(["curl", "-sL", "-m", "30", "-o", "/dev/null", "-A", "Mozilla/5.0 (X11; Linux x86_64)", "-w", "%{http_code} %{url_effective}", u], capture_output=True, text=True).stdout.split(" ", 1); return int(s[0] or 0), s[-1]
ALT = {"tandfonline": "библиотека, МБА, покупка у издателя; открытой копии нет (Unpaywall)", "dandbpoker": "PDF-фрагменты книг на cdn.shopify.com (№12, 15, 17) открываются; страница товара доступна в браузере", "informs": "библиотека; для 10.1287/deca.2017.0359 открыт препринт arXiv 1701.02814", "iop": "препринт arXiv 2201.03387", "worldscientific": "библиотека; это перепечатка статьи Harville", "blackjacktheforum": "страница QFIT с теми же правилами", "ieee": "препринт arXiv 1710.01787", "pm-research": "препринт arXiv 1603.06183"}
def alt(u, e): return next((v for k, v in ALT.items() if k in u + e), None)
def why(c): return {None: "пропущено (--offline): HTTP не проверялся", 403: "сервер отклонил автоматический запрос", 202: "страница проверки браузера", 302: "перенаправление на страницу входа", 429: "лимит запросов", 0: "нет ответа за 30 с"}.get(c)
old = json.load(open(f"{U}/01_start_resource_manifest.json")); files = []
for d, _, fs in os.walk(R):
    if "__pycache__" in d: continue
    files += [os.path.join(d, f) for f in fs]
txt = {f: open(f, encoding="utf-8", errors="replace").read() for f in files if f.endswith((".md", ".jsonl", ".csv"))}; base = {f: open(f"{U}/{f}", encoding="utf-8", errors="replace").read() for f in os.listdir(U) if f.endswith((".md", ".json"))}
urls = sorted({m.rstrip(".,;`") for t in txt.values() for m in re.findall(r"https?://[^\s)>|\"]+", t)}); ou = [e["url"] for e in old]
if OFFLINE:
    _prev_path = f"{R}/07_archives_and_manifests/manifest_supplement.json"
    _prev_st = {}
    if os.path.exists(_prev_path):
        _pm = json.load(open(_prev_path))
        for _e in _pm.get("base_resources", []) + _pm.get("new_sources", []):
            _prev_st[_e["url"]] = _e.get("http_status_now", _e.get("http_status"))
    st = {u: (_prev_st.get(u), "") for u in set(ou + urls)}  # прежние HTTP-статусы сохраняем, сеть не дёргаем
else:
    with ThreadPoolExecutor(5) as P: st = dict(zip(ou + urls, P.map(http, ou + urls)))
def entry(u):
    c, e = st[u]; ax = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", u); doi = re.search(r"doi\.org/(10\.\S+)", u); key = ax[1] if ax else doi[1] if doi else u.split("://")[1].rstrip("/")
    return dict(url=u, final_url=e, http_status=c, access_date=D, ok=c == 200, reason=why(c), legal_alternative=alt(u, e) if c != 200 else None, metadata_only=c != 200, already_in_base=sorted(f for f, t in base.items() if key in t))
new = [entry(u) for u in urls if u not in ou]; prev = []
for e in old:
    c, f = st[e["url"]]; prev.append(dict(index=e["index"], url=e["url"], status_in_base=e["status"], error_in_base=e.get("error"), error_meaning="нет программы pandoc, доступ был" if "pandoc" in e.get("error", "") else None, http_status_now=c, reason=why(c), legal_alternative=alt(e["url"], f) if c != 200 else None, metadata_only=e["status"] == "failed", access_date=D))
bh = {}
for f in os.listdir(U):
    if os.path.isfile(f"{U}/{f}"): bh.setdefault(sha(f"{U}/{f}"), []).append(f)
skip = {f"{R}/07_archives_and_manifests/manifest_supplement.json", f"{R}/00_admin/SHA256SUMS.txt", f"{R}/00_admin/COMPLETION_REPORT.md"}; H = {}
for f in sorted(set(files) - skip): H.setdefault(sha(f), []).append(os.path.relpath(f, R))
out = dict(date=D, note="SHA-256 исходных файлов в 01_start_kit_manifest.json относятся к семи документам, которых нет в загрузке, поэтому сверить загруженные файлы с ним нельзя; ниже их текущие суммы", base_resources=prev, new_sources=new,
    duplicates=dict(new_vs_base=[dict(new=v, base=bh[k]) for k, v in H.items() if k in bh], within_new=[v for v in H.values() if len(v) > 1], within_base=[v for v in bh.values() if len(v) > 1]),
    new_files=[dict(path=p, sha256=k, bytes=os.path.getsize(f"{R}/{p}")) for k, v in H.items() for p in v], base_files=[dict(name=n, sha256=k) for k, v in sorted(bh.items(), key=lambda x: x[1]) for n in v])
json.dump(out, open(f"{R}/07_archives_and_manifests/manifest_supplement.json", "w"), ensure_ascii=False, indent=1)
with open(f"{R}/00_admin/SHA256SUMS.txt", "w") as g:
    for f in sorted(set(files) | {f"{R}/07_archives_and_manifests/manifest_supplement.json"}):
        if not f.endswith("SHA256SUMS.txt"): g.write(f"{sha(f)}  {os.path.relpath(f, R)}\n")
if OFFLINE:
    print("offline: HTTP пропущен; манифест и SHA256SUMS перегенерированы офлайн"); print("дубликаты", out["duplicates"])
else:
    print("новых ссылок", len(new), "открылись", sum(e["ok"] for e in new)); [print(e["http_status"], e["url"]) for e in new if not e["ok"]]; print("старые не 200:", [(e["index"], e["http_status_now"]) for e in prev if e["http_status_now"] != 200]); print("дубликаты", out["duplicates"]); print("уже в базе:", [(e["url"], e["already_in_base"]) for e in new if e["already_in_base"]])
