# Этап 01 — аудит проекта «Покер» (baseline), Этап 02 — реестр источников, Этап 03 — декомпозиция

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
| . | 9 | 81403 |
| .github | 1 | 1482 |
| Desktop_organized_supplement | 72 | 3597361 |
| poker-knowledge | 43 | 11011711 |
| stage2 | 13 | 178789 |
| tests | 16 | 36849 |
| uploads | 42 | 5807925 |
| **Итого (без .git/кэшей)** | **196** | **20715520** |

- SQLite в checkout: ['poker-knowledge/knowledge_base/knowledge.db'] — `poker-knowledge/knowledge_base/knowledge.db`,
  построенная генератором из поставленного экспорта `knowledge.md` (95 карточек + таблицы приложения;
  см. `poker-knowledge/knowledge_base/README.md` и reconciliation.json). До этого экспорта checkout
  содержал только JSONL-выборки (`stage2/input/cards_scope.jsonl` — 82 карточки: 44 реальные карточки
  экспорта + 38 metadata-only P-заглушек; `poker_claims_supplement.jsonl` — 38 PS).
  Stage-01 материалы (`stage1_state.json`) фиксируют, что SQLite/JSONL совпадали в исходном архиве.
- PDF в checkout: 4 файла в `poker-knowledge/sources/` (Pluribus-Supp, AIVAT,
  Diaconis-Ethier, Kim-2025; размеры байт-в-байт совпали с манифестом uploads, SHA256 посчитаны по файлам).
  Остальные манифестные материалы (34 записи) представлены только манифестом `uploads/01_start_resource_manifest.json`;
  для отсутствующих файлов `local_file_sha256=null` — хэши не выдумываются, хэшируется запись реестра.
- JSONL/CSV активы: PS — 38 строк (хэши строк в `ps_index.csv` совпадают 38/38), карточек — 82,
  аннотаций arXiv — 50 записей в `arxiv_abstracts_supplement.json`, бенчмарк солверов — 1681 строка CSV.
- Целостность Desktop-дополнения: `SHA256SUMS.txt` — 71/71 OK при пересчёте.
- Git: 21 коммитов в --all; история — аудиты и перепрогоны (см. baseline_metrics.json).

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
| kuhn | 58 | 12 | 417 | os-cpp-cfr+: 0.0037 с (100 итер.) |
| leduc | 9457 | 936 | 394 | tensor-dcfr: 0.1521 с (200 итер.) |
| river | 307 | 24 | 445 | os-cpp-cfr+: 0.0079 с (50 итер.) |
| turn | 40699 | 3336 | 425 | tensor-cfr+: 0.1223 с (100 итер.) |
Пик RSS по бенчмарку: max 400.7 MiB, медиана 82.7 MiB.
Тестов: 40 функций в 16 файлах (см. baseline_metrics.json).

## 3. Реестр источников (Stage 02): `sources_registry.jsonl`

Записей: 69 (P0/P1 курируемые + все записи аннотаций arXiv).
С локальным файлом-«локатором»: 54; со ссылкой на uploads-манифест: 18; полных текстов в checkout: 4.

Запрошенные в задании материалы (present_in_checkout=True — четыре PDF загружены в poker-knowledge/sources/):
- `23_19-Science-Superhuman_Supp.pdf` → manifest #23 (23_19-Science-Superhuman_Supp.md, 577404 байт), present_in_checkout=True)
- `25_11481-13-15009-1-2-20201228.pdf` → manifest #25 (25_11481-13-15009-1-2-20201228.md, 524957 байт), present_in_checkout=True)
- `28_GR-ICM-11b.pdf` → manifest #28 (28_GR-ICM-11b.md, 1741211 байт), present_in_checkout=True)
- `29_2506.pdf` → manifest #29 (29_2506.md, 277443 байт), present_in_checkout=True)
- `14_expert-heads-up-no-limit-holdem-volume-1.html` → manifest #14 (14_expert-heads-up-no-limit-holdem-volume-1.md, 321097 байт), present_in_checkout=False)
- `34_hune.html` → manifest #34 (34_hune.md, 35053 байт), present_in_checkout=False)

Приоритетные источники P0 (Libratus, Pluribus + supplement, DeepStack, AIVAT, Gilbert, Diaconis–Ethier,
Kim-2025, Tipton vol.1-2, HoldemResources HUNE, Kill Everyone) и P1 (Acevedo, Janda, Brokos, Sklansky,
Upswing, PokerCoaching, OpenSpiel) заведены отдельными записями с авторами/DOI/venue там, где они сверены
с первоисточником (Science/AAAI/IEEE/Statistical Science) или честно помечены null. Книгам и веб-ресурсам
DOI не приписывались. Лицензии везде «not recorded» — в репозитории прав на тексты нет.

## 4. Декомпозиция и статусы (Stage 03): `claims_decomposed.jsonl`

Записей декомпозиции: 48 (38 PS, составные расщеплены; PS18 и PS31 расщеплены дополнительно).
Статусы по таксономии задания (верификация именно этим проектом):

| Статус | Записей |
|---|---|
| AUTHOR_ESTIMATE | 10 |
| HYPOTHESIS | 1 |
| NUMERICALLY_VERIFIED | 5 |
| REPRODUCED | 5 |
| SOURCE_SUPPORTED | 27 |

Правила, чтобы не завышать: FORMALLY_VERIFIED и EMPIRICALLY_VERIFIED не присваиваются никому (нет
проверенных доказательств и турнирного датасета в репозитории). REPRODUCED — только PS06/07/16/22 с
локальными артефактами; NUMERICALLY_VERIFIED — PS19 (перебор), PS23 (LP), PS18 (property-check ICM-свойств ниже).
Аннотационные PS остаются SOURCE_SUPPORTED (аннотация — не доказательство); PS20/PS31 — SOURCE_SUPPORTED уже по
полному тексту; PS21 — NUMERICALLY_VERIFIED (полный текст + собственное точное вычисление GR-цепи);
PS38 — HYPOTHESIS (пробел в просмотренных источниках). Скорости GPU (PS34-36) — AUTHOR_ESTIMATE: код авторов не запускался.

## 5. Карта зависимостей: `dependency_map.json/.csv`

Узлов: 154; рёбер: 160 — claim->card: 97, claim->code: 14, claim->result_artifact: 21, claim->source: 28.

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

`icm_property_check.py` (seed 20261223, 2000 случайных турниров 3-6 игроков):
двухигроковые честные ставки — нарушений T1/T2: 0/0
(max delta участника 2.7711166694643907e-13, min delta наблюдателя -3.694822225952521e-13 — в пределах float-шёпота от границы 0).
Многоигроковые ставки равной величины: контрпримеры к T1 (участник в выигрыше) — 1060 из 2000;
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
