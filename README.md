# workspace-supplement — покер, блэкджек, Келли

Репозиторий из трёх частей. Канонический обзор и дорожная карта недоработок —
в [`AUDIT.md`](AUDIT.md).

| Папка | Что это | Статус |
|---|---|---|
| `Desktop_organized_supplement/` | Дополнение к базе: отчёты (`01_reports/`), код (`03_code/`), результаты (`04_results/`), источники, манифесты | Результаты сохранены; часть чисел ждёт перепрогона после фиксов из AUDIT P0 |
| `uploads/` | Исходная база (47 файлов: `01_start_*`, `02_blackjack_B22_*`, `03_poker_solvers_*`, `04_CAC2_*`) | Заморожена, не редактируется; 5 файлов дублируют друг друга (см. AUDIT P1-3) |
| `stage2/` | Этап 02: сопоставление 38 утверждений PS01–PS38 с 82 карточками рабочей выборки | `validate_stage2.py` проходит; 52 карточки — очередь stage2b |

## Быстрый старт

```bash
# проверка целостности дополнения
cd Desktop_organized_supplement && sha256sum -c 00_admin/SHA256SUMS.txt && cd ..

# stage2 (без сети и зависимостей)
python3 stage2/build_stage2.py && python3 stage2/validate_stage2.py

# движок блэкджека
g++ -O3 -std=c++17 -pthread Desktop_organized_supplement/03_code/b22_engine.cpp -o /tmp/b22_engine
/tmp/b22_engine mode=stats decks=6 shoes=2000 seed=1

# Python-зависимости дополнения (см. AUDIT P1-4 про две среды)
pip install -r Desktop_organized_supplement/03_code/requirements_supplement.txt
```

Полные прогоны (бенчмарк солверов ~40 мин, B22 `--full` ~12 мин) описаны в
`Desktop_organized_supplement/00_admin/COMPLETION_REPORT.md`. Скрипты в
`03_code/b22_scripts/` принимают `B22_ENGINE` и `OUT_DIR` из окружения.
