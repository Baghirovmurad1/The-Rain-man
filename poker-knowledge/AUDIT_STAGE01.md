# Этап 01 — аудит проекта «Покер» (baseline), Этап 02 — реестр источников, Этап 03 — декомпозиция

Дата сборки: из текущего checkout ветки `arena/179d01c8-workspace-supplement` (HEAD `e9c3799` + этот проход).
Генератор: `build_poker_knowledge.py` (офлайн, детерминированно). Валидатор: `validate_poker_knowledge.py`.
Исходный текст задания обрывается на заголовке «Этап 04 — разработка и совершен…»: содержание этапов 04+
в этом проходе не додумывалось; вместо него выполнен только проверяемый вычислительный кирпич
(icm_property_check, см. ниже), который относится к верификации PS18/PS19.

## 1. Архитектура и инвентарь (Stage 01)

| Каталог/файл | Файлов | Байт |
|---|---:|---:|
| . | 9 | 73954 |
| .github | 1 | 1418 |
| Desktop_organized_supplement | 72 | 3597361 |
| poker-knowledge | 11 | 248525 |
| stage2 | 13 | 178789 |
| tests | 10 | 20336 |
| uploads | 42 | 5807925 |
| **Итого (без .git/кэшей)** | **158** | **9928308** |

- SQLite в checkout **нет** (`sqlite_files=[]`): база 2.0 присутствует только как JSONL-выборки
  (`stage2/input/cards_scope.jsonl` — 82 карточки; `poker_claims_supplement.jsonl` — 38 PS).
  Stage-01 материалы (`stage1_state.json`) фиксируют, что SQLite/JSONL совпадали в исходном архиве,
  но сам бинарный архив в репозиторий не входит.
- PDF в checkout **нет** (`pdf_files=[]`): все «предоставленные материалы» из задания представлены
  только манифестом `uploads/01_start_resource_manifest.json` (34 записи: URL, формат, байты, имя md) —
  см. реестр источников. SHA256 самих PDF в репозитории не существует; выдумывать их нельзя,
  поэтому в реестре `local_file_sha256=null`, а хэшируются сама запись реестра и файл аннотаций.
- JSONL/CSV активы: PS — 38 строк (хэши строк в `ps_index.csv` совпадают 38/38), карточек — 82,
  аннотаций arXiv — 50 записей в `arxiv_abstracts_supplement.json`, бенчмарк солверов — 1681 строка CSV.
- Целостность Desktop-дополнения: `SHA256SUMS.txt` — 71/71 OK при пересчёте.
- Git: 9 коммитов в --all; история — аудиты и перепрогоны (см. baseline_metrics.json).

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
Тестов: 22 функций в 10 файлах (см. baseline_metrics.json).

## 3. Реестр источников (Stage 02): `sources_registry.jsonl`

Записей: 69 (P0/P1 курируемые + все записи аннотаций arXiv).
С локальным файлом-«локатором»: 50; со ссылкой на uploads-манифест: 18; полных текстов в checkout: 0.

Запрошенные в задании материалы — все присутствуют только как манифестные ссылки (файлов нет):
- `23_19-Science-Superhuman_Supp.pdf` → manifest #23 (23_19-Science-Superhuman_Supp.md, 577404 байт), present_in_checkout=False
- `25_11481-13-15009-1-2-20201228.pdf` → manifest #25 (25_11481-13-15009-1-2-20201228.md, 524957 байт), present_in_checkout=False
- `28_GR-ICM-11b.pdf` → manifest #28 (28_GR-ICM-11b.md, 1741211 байт), present_in_checkout=False
- `29_2506.pdf` → manifest #29 (29_2506.md, 277443 байт), present_in_checkout=False
- `14_expert-heads-up-no-limit-holdem-volume-1.html` → manifest #14 (14_expert-heads-up-no-limit-holdem-volume-1.md, 321097 байт), present_in_checkout=False
- `34_hune.html` → manifest #34 (34_hune.md, 35053 байт), present_in_checkout=False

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
| NUMERICALLY_VERIFIED | 4 |
| PENDING | 1 |
| REPRODUCED | 5 |
| SOURCE_SUPPORTED | 27 |

Правила, чтобы не завышать: FORMALLY_VERIFIED и EMPIRICALLY_VERIFIED не присваиваются никому (нет
проверенных доказательств и турнирного датасета в репозитории). REPRODUCED — только PS06/07/16/22 с
локальными артефактами; NUMERICALLY_VERIFIED — PS19 (перебор), PS23 (LP), PS18 (property-check ICM-свойств ниже).
Аннотационные PS остаются SOURCE_SUPPORTED (аннотация — не доказательство); PS21 — PENDING (прочитана
только первая страница); PS38 — HYPOTHESIS (пробел в просмотренных источниках). Скорости GPU (PS34-36) —
AUTHOR_ESTIMATE: код авторов не запускался.

## 5. Карта зависимостей: `dependency_map.json/.csv`

Узлов: 150; рёбер: 156 — claim->card: 97, claim->code: 13, claim->result_artifact: 18, claim->source: 28.

## 6. Открытые противоречия и задачи (Stage 01)

- Карточки-противоречия C02 (пара времён даёт 1,41x, а не >5x) и C05 (авторство PDCFR+) — в 82-карточной
  выборке, связей с PS не имеют (обе в unmapped 52).
- 52 карточки без связи с PS (очередь stage2b); 31 PS — только на уровне аннотации arXiv.
- PS38: проверенной exploitability полного 3+ NLHE в просмотренных источниках нет — открыто.
- Полные тексты P0-PDF отсутствуют; стр. 23/25/28/29 и т.п. нельзя цитировать по страницам, пока файлы не в checkout.
- Эвристика split_parts (compound=8) не валидирована на размеченном подмножестве.
- Известные дефекты/ограничения кода — AUDIT.md + AUDIT_MASTER.md (не дублируются здесь).

## 7. Вычислительная проверка теорем Гилберта (PS18/PS19)

`icm_property_check.py` (seed 20261223, 2000 случайных турниров 3-6 игроков):
двухигроковые честные ставки — нарушений T1/T2: 0/0
(max delta участника 2.7711166694643907e-13, min delta наблюдателя -3.694822225952521e-13 — в пределах float-шёпота от границы 0).
Многоигроковые ставки равной величины: контрпримеры к T1 (участник в выигрыше) — 1060 из 2000;
контрпримеров к T2 в этом семействе ставок не найдено (нужны неравные ставки вне семейства). Это численная
верификация, а не доказательство: FORMALLY_VERIFIED по-прежнему не присваивается.

## 8. Команды

```bash
python3 poker-knowledge/build_poker_knowledge.py     # перегенерация всех артефактов
python3 poker-knowledge/validate_poker_knowledge.py  # проверка целостности
python3 poker-knowledge/icm_property_check.py poker-knowledge/icm_property_check.json --trials 2000
python3 -m pytest tests/test_poker_knowledge.py tests/test_icm.py -q
```
