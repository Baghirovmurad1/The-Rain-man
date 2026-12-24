# poker-knowledge/ — исследовательская система проекта «Покер» (этапы 01–04)

Единая проверяемая надстройка над Stage 01/02 (`stage2/`): аудит-baseline,
реестр первоисточников, декомпозиция математических утверждений со статусами
верификации и карта зависимостей claim ↔ card ↔ source ↔ code ↔ result.

## Файлы

| Файл | Что это |
|---|---|
| `AUDIT_STAGE01.md` | Этап 01: архитектура, инвентарь, baseline-метрики (точность/скорость/память сохранённого бенчмарка), противоречия и открытые задачи; сводки этапов 02–03 |
| `baseline_metrics.json` | Машинный baseline: инвентарь файлов, git-история, solver baseline из `solver_benchmark.csv`, счётчики тестов/утверждений/источников, проверки хэшей (Desktop manifest, строки PS) |
| `sources_registry.jsonl` | Этап 02: реестр источников (P0/P1 + все записи `arxiv_abstracts_supplement.json`). Для каждого: авторы, дата, DOI, URL, venue/версия, доступность полного текста, лицензия («not recorded»), `record_sha256` записи. Файлов PDF в checkout нет ⇒ `local_file_sha256=null`, а не выдуманный хэш |
| `claims_decomposed.jsonl` | Этап 03: 48 записей декомпозиции PS01–PS38 (составные расщеплены) со статусами таксономии задания |
| `dependency_map.json` / `.csv` | Граф: claim → card/source/code/result_artifact (узлы и рёбра с типами) |
| `icm_property_check.py` / `.json` | Численная проверка теорем Гилберта (PS18): 2000 случайных турниров, seed 20261223 |
| `gambler_ruin_icm_check.py` / `.json` | Точный решатель цепи разорения Диакониса–Этьера (PS21): GR vs ICM, асимптотика const/N³ |
| `sources/` | Четыре полных текста PDF с хэшами (см. `sources/README.md`) |
| [STAGE04_REPLICATION.md](STAGE04_REPLICATION.md) | Продолжение Этапа 04. Партиционный AIVAT, новые кривые Leduc-3p, проверка из файла, DP блэкджека, единый ICM, симметрия GR–ICM и риск Келли на конечном горизонте |
| [models/replication](models/replication/) | Стратегии с лучшими ответами, численные проверки OpenSpiel, результаты экспериментов, CSV и SHA-256 |
| `STAGE04_TRANCHE1_REPORT.md` | Отчёт первого транша Этапа 04 (AIVAT-smoke, GR-sparse+регрессия, Kuhn/Leduc-3p, B22, робастный Келли) со сверкой по критериям реконструкции |
| `models/` | Модули Этапа 04: `aivat_smoke.py`, `gambler_ruin_sparse.py`, `multiplayer_saved.py` (+сохранённые стратегии), `b22_ndas_check.py`, `robust_kelly.py` и их JSON-результаты |
| `STAGES_04_10_RECONSTRUCTION.md` | Реконструкция (не оригинал) программы этапов 04–10: задачи, мат. требования, протоколы, критерии приёмки, артефакты по каждому этапу; поиск дословного оригинала по истории Git — раздел 0 документа |
| `knowledge_base/` | Экспорт базы знаний `knowledge.md`: 95 карточек (51 отсутствовали в stage2-выборке) + 6 таблиц приложения в JSONL и SQLite (`knowledge.db`), reconciliation против `cards_scope.jsonl` (см. `knowledge_base/README.md`) |
| `build_poker_knowledge.py` | Офлайн-генератор всех артефактов выше из существующих входов репозитория |
| `validate_poker_knowledge.py` | Валидатор целостности (stdlib, без сети) |

## Статусы верификации (Stage 03)

`FORMALLY_VERIFIED · NUMERICALLY_VERIFIED · EMPIRICALLY_VERIFIED · REPRODUCED ·
SOURCE_SUPPORTED · AUTHOR_ESTIMATE · HYPOTHESIS · CONFLICT · REFUTED · PENDING`

Семантика — верификация **этим проектом**, без завышения:

- `REPRODUCED` — есть локальный код+результат (PS06, PS07, PS16, PS22);
- `NUMERICALLY_VERIFIED` — точный перебор/LP/property-check (PS19, PS23, часть PS18);
- `SOURCE_SUPPORTED` — источник прочитан на записанном уровне (обычно аннотация arXiv) — это не доказательство;
- `AUTHOR_ESTIMATE` — количественные заявления авторов без локального запуска (GPU-скорости PS34–36 и др.);
- `PENDING` — пока не используется (PS21 закрыта полным текстом и точным вычислением);
- `HYPOTHESIS` — PS38 (пробел в просмотренных источниках);
- `FORMALLY_VERIFIED`/`EMPIRICALLY_VERIFIED` сейчас не присваиваются никому: формально проверенных
  доказательств и турнирного датасета в репозитории нет. Валидатор это охраняет assert'ом.

## Команды

```bash
python3 poker-knowledge/build_poker_knowledge.py
python3 poker-knowledge/validate_poker_knowledge.py
python3 poker-knowledge/icm_property_check.py poker-knowledge/icm_property_check.json --trials 2000 --seed 20261223
python3 -m pytest tests/test_poker_knowledge.py -q
```

## Границы этого прохода

- Текст исходного задания оборван на заголовке Этапа 04; этапы 04+ не додумывались.
- Четыре PDF загружены в `sources/` (Pluribus-Supp, AIVAT, Diaconis-Ethier, Kim-2025) с настоящими
  SHA256; PS21 поднят до NUMERICALLY_VERIFIED (полный текст + `gambler_ruin_icm_check.py`).
  Остальные P0 (Libratus, Pluribus main, DeepStack...) и HTML (`34_hune`, `14_expert`) по-прежнему
  только в манифесте uploads.
- SQLite теперь есть: `knowledge_base/knowledge.db`, лабораторно построенная генератором из поставленного экспорта `knowledge.md` (не исходный бинарный архив 2.0). Исходные тексты корпуса (6 md ресёрча из origin.jsonl) в checkout отсутствуют.
