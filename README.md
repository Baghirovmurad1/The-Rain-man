# workspace-supplement — покер, блэкджек, подсчёт карт, Келли

Исследовательское дополнение: отчёты, код и сохранённые численные результаты по
трём темам — решатели покера (A33/A34), блэкджек B22/CAC2 и подсчёт карт (B15),
критерий Келли (K17), плюс этап 02 сопоставления утверждений о покере со Stage 01.
Канонический аудит недоработок и дорожная карта: [`AUDIT.md`](AUDIT.md) (arena-ветка)
и [`AUDIT_MASTER.md`](AUDIT_MASTER.md) (состояние опубликованного `master`).

## Карта репозитория

| Папка | Что это | Статус |
|---|---|---|
| `Desktop_organized_supplement/` | Дополнение к исходной базе: `00_admin/` (манифест, SHA-256, отчёт о завершении), `01_reports/` (текстовые отчёты), `03_code/` (код экспериментов), `04_results/` (CSV/JSON/MD результаты), `05_resources_markdown/`, `07_archives_and_manifests/` | Результаты сохранены; числа, зависящие от фиксов AUDIT P0, перегенерируются (см. «Перепрогоны» ниже) |
| `uploads/` | Исходная база (префиксы тем: `01_start_*`, `02_blackjack_B22_*`, `03_poker_solvers_*`, `04_CAC2_*`) | Исторический снимок; дубли 5 файлов `04_CAC2_counting_*` удалены, канон — `02_blackjack_B22_*` (см. ниже) |
| `stage2/` | Этап 02: сопоставление 38 утверждений PS01–PS38 с 82 карточками рабочей выборки | `validate_stage2.py` проходит; 52 карточки — очередь stage2b (список в `stage2/outputs/stage2_summary.json`) |
| `poker-knowledge/` | Этапы 01–03 научной надстройки «Покер»: baseline-аудит, реестр первоисточников (P0/P1 + arXiv), декомпозиция PS01–PS38 со статусами верификации, карта зависимостей claim↔card↔source↔code↔result, численная проверка теорем Гилберта об ICM; подкаталог `knowledge_base/` — поставленный экспорт базы знаний (95 карточек, JSONL + SQLite, reconciliation против stage2-выборки) | `build_poker_knowledge.py` (офлайн-генератор артефактов) + `validate_poker_knowledge.py` проходят; четыре P0-PDF в `poker-knowledge/sources/` с SHA256; остальные — только манифест uploads |

Нумерация `02_` и `06_` в `Desktop_organized_supplement/` отсутствует: папок с
такими номерами не было в исходной загрузке, нумерация сохранена как есть, чтобы
не ломать существующие ссылки в отчётах. Это не пропущенные данные внутри
`03_code/` или `04_results/`.

Канонические дубли (оставлен один путь):

- Блэкджек B22: канон `uploads/02_blackjack_B22_*`; побайтные копии
  `04_CAC2_counting_{count_bins.csv,counts.json,counts.py,sensitivity.json,shoe.py}` удалены.
- Утверждения покера: канон `stage2/input/poker_claims_supplement.jsonl`
  (Stage 02 читает оттуда); копия в `Desktop_organized_supplement/04_results/` удалена.

## Быстрый старт

```bash
# зависимости (канонический набор; см. также pyproject.toml)
pip install -r requirements.txt

# проверка целостности дополнения
cd Desktop_organized_supplement && sha256sum -c 00_admin/SHA256SUMS.txt && cd ..

# stage2 (без сети; нужен только Python из стандартной библиотеки)
python3 stage2/build_stage2.py && python3 stage2/validate_stage2.py

# движок блэкджека
g++ -O2 -std=c++17 -pthread Desktop_organized_supplement/03_code/b22_engine.cpp -o /tmp/b22_engine
/tmp/b22_engine mode=stats decks=6 shoes=2000 seed=1

# тесты (smoke): компиляция движка, stage2, SHA, Kelly exact vs MC, ICM vs brute force
pip install pytest numpy scipy
python3 -m pytest tests -q
```

Основные эксперименты (в `Desktop_organized_supplement/03_code/`, пути — env/argparse, без хардкода `/home/user`):

```bash
cd Desktop_organized_supplement/03_code
python3 kelly_supplement.py --engine /tmp/b22_engine --out ../04_results   # K17, ~минуты; нужен cvxpy
python3 kelly_table.py ../04_results                                       # широкая + tidy CSV Келли

B22_ENGINE=/tmp/b22_engine OUT_DIR=../04_results/b22_raw bash b22_scripts/cnt.sh    # подсчёт, большие прогоны
B22_ENGINE=/tmp/b22_engine OUT_DIR=../04_results/b22_raw bash b22_scripts/rows4.sh  # матрица правил, большие прогоны
python3 counting_score.py ../04_results/b22_raw ../04_results              # SCORE по cnt_*.json
python3 blackjack_matrix.py ../04_results                                  # матрица правил из rows4.jsonl (+_machine.csv)

python3 run_solver_benchmark.py --out ../04_results --quick                # быстрый smoke солверов
python3 run_solver_benchmark.py --out ../04_results --rebuild-csv          # CSV из сохранённого JSON без перепрогона

# этап 04: PS16 по сохранённым стратегиям, устойчивость SCORE, безопасная эксплуатация
python3 ps16_saved_strategies.py generate ../04_results/ps16_saved_strategies.json   # нужен pyspiel
python3 ps16_saved_strategies.py verify ../04_results/ps16_saved_strategies.json     # без перерешения
python3 score_robustness.py ../04_results/b22_raw ../04_results          # только numpy
python3 safe_exploitation_extended.py ../04_results                      # нужен pyspiel
```

Полные прогоны (бенчмарк солверов ~40 мин, B22 `--full` ~12 мин) описаны в
`Desktop_organized_supplement/00_admin/COMPLETION_REPORT.md`.

## Отсутствующие входы (важно)

В загрузку намеренно не вошли корпусные файлы исходной базы: `knowledge.jsonl`,
`fragments.jsonl`, `progress.jsonl`, `origin.jsonl`, `sources.md`, бинарный
`results/shoes.npz` (см. `uploads/00_README.md`) и скрипты `trace.py`, `tables.py`,
`database.py`. Поэтому:

- `uploads/03_poker_solvers_run_all.py` целиком не запускается: теперь он сначала
  проверяет наличие этих файлов и заканчивается понятным сообщением, а не трейсбеком.
- Корпусная часть `uploads/02_blackjack_B22_validate.py` (`corpus()`) пропускается с
  пометкой SKIP, если файлов нет; kontrolьная часть (`controls()`) работает по сохранённым `results/*.json`.
- Эти пути не входят в обязательный CI smoke. Список пробелов: `Desktop_organized_supplement/00_admin/MISSING_supplement.md`.

## Лицензия и сторонние компоненты

Собственный код и результаты — MIT (`LICENSE`). TexasSolver (AGPL-3.0) не вендорится:
в репозитории только патч `texassolver_console_46_to_44.patch`; freebj и TexasSolver
подключаются externally через env (`$FREEBJ`, `--texas-solver`). Детали: `THIRD_PARTY.md`.

## Известные ограничения (не починены, зафиксированы)

Полный список — в `AUDIT_MASTER.md`. Коротко: покерный бенчмарк — маленькая игра
(6×6 рук, одна ставка, без рейзов), выводы на полный NLHE не переносятся;
27/38 утверждений опираются только на аннотации arXiv; в блэкджеке нет early
surrender/страховки/индексов/сайд-счёта тузов; headline-числа в сохранённых
результатах местами на одном сиде. Где это возможно, ограничения теперь помечены
в самих таблицах/докстрингах, а не только прозой в отчётах.
