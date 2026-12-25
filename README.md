<p align="center">
  <img src="assets/banner.svg" alt="The Rain Man Project" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Baghirovmurad1/The-Rain-man/actions"><img src="https://img.shields.io/github/actions/workflow/status/Baghirovmurad1/The-Rain-man/ci.yml?branch=master&label=CI&style=flat-square" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.12%20%7C%203.13-blue?style=flat-square" alt="Python">
  <img src="https://img.shields.io/badge/license-MIT-green?style=flat-square" alt="MIT">
  <img src="https://img.shields.io/badge/status-research%20archive-4c6ef5?style=flat-square" alt="Status">
</p>

# Проверяемая база знаний: покер, блэкджек и критерий Келли

Исследовательский репозиторий, в котором утверждения из научных обзоров отделены от собственных расчётов, а каждый численный результат привязан к правилам, допущениям, единицам и способу проверки. В состав входят структурированная база карточек, корпус с привязкой к строкам первоисточников, воспроизводимые программы на Python и C++, таблицы измерений и каталог доступности литературы.

**Две предметные ветки.**

- **A · Покер.** Выбор и проверка решателей: CFR, CFR+, DCFR, MCCFR, поиск в подыграх, оценка стратегий (AIVAT, Nash averaging, α-Rank), ICM и переход от малых игр к безлимитному холдему.
- **B · Блэкджек и Келли.** Влияние правил на распределение чистых выплат, среднее и дисперсию, системы подсчёта карт, доля Келли при неопределённости вероятностей, ограничение риска и конечный горизонт.

## Stage 05.1R · Контрольная версия

[Протокол и команды проверки](stage05/VALIDATION_05_1R.md) охватывают полный перебор Leduc на троих, правила OBO и ENHC, контрольные суммы и повторный расчёт статистики. Оценщик AIVAT использует полные истории симулятора. Для проверки среднего служат две фиксированные эвристики и три позиции неизвестного игрока. Архивные результаты разброса 04.2 относятся к прежней версии оценщика.

## Основные результаты

| Направление | Установленное | Проверка |
|---|---|---|
| CFR+ против CFR | На Leduc при exploitability 0,02 CFR+ проходит порог на 80-й итерации, CFR — на 510-й; медианное время обновлений 0,847 с и 4,363 с | `results/baseline/bench.json`, [A27–A29](docs/poker.md) |
| Ценность и устойчивость | В Куне найден профиль с равновесным EV и большой выгодой от одностороннего отклонения; на ривере увеличение ставки с ½ до 1 банка вдвое снизило EV первого игрока | `results/baseline/poker.json`, `results/baseline/river.json`, [A06–A08, A29](docs/validation.md) |
| Дисперсия блэкджека (B22) | Для 6D S17 DAS среднее, дисперсия и ковариация совпали с Wizard of Odds до 0,001; расхождение для NDAS локализовано в стратегии разделения пар | [B21–B22](docs/reports/b22_variance.md), `results/b22_protocol.json` |
| ENHC в блэкджеке (серия code/b22/stage04b) | На двух боксах переход от ранней проверки к ENHC с потерей всех ставок снижает EV на 0,1060 п.п. Адаптация четырёх решений возвращает 0,0615 п.п. | [Отчёт](code/b22/stage04b/Stage_04B_ENHC_RU.md) · [14 сравнений](code/b22/stage04b/results/primary.csv) · [ZIP](results/stage04b/Stage_04B_ENHC.zip) |
| ENHC в блэкджеке (серия fix_b2) | При двух боксах и 48 млн шузов полное изменение с адаптацией составляет −0,11047 п.п. Вклад адаптации составляет +0,06624 п.п. | [Серия fix](stage04b/data/analysis_fix.json) · [200 пакетов](stage04b/data/paired_fix_b2_batches.csv) |
| Подсчёт карт (B15) | Halves превосходит Hi-Lo во всех 20 сочетаниях правил по выгоде от изменения ставки; CAC2 остаётся вне рейтинга из-за закрытой спецификации | [отчёт](docs/reports/card_counting.md), [статус CAC2](docs/reports/cac2_status.md) |
| Келли при ошибке оценки (K17) | Переоценка вероятности с 51% до 55% делает даже половину расчётной доли избыточной; при доле 5% на горизонте 500 раундов вероятность уйти ниже половины старта — 55,99% | [эксперименты](docs/reports/kelly_experiments.md), `results/kelly_sensitivity.json` |
| Воспроизводимость | 10 базовых расчётных скриптов повторены с максимальной разницей 0; 6 из 6 контрольных задач и 8 из 8 регрессионных групп пройдены | `results/replay_base.json`, [проверка](docs/validation.md) |

Все суммы выражены в условных единицах одной начальной ставки. Полный список открытых вопросов и границ применимости — в [docs/limitations.md](docs/limitations.md).

## Структура репозитория

```text
.
├── assets/banner.svg          Заголовок проекта
├── docs/                      Исследовательские отчёты и справочники
│   ├── methodology.md         Статусы утверждений, единицы, протокол
│   ├── summary.md             Краткий итог по обеим веткам
│   ├── poker.md               A · решатели и теория игр
│   ├── blackjack_kelly.md     B · правила, подсчёт, Келли
│   ├── validation.md          Контрольные задачи, эталоны, регрессия
│   ├── conflicts.md           Расхождения и восстановленные формулы
│   ├── limitations.md         Границы результатов и открытые вопросы
│   ├── sources.md             Реестр источников и адресные ссылки
│   ├── reports/               Детальные отчёты по экспериментам
│   └── references/            Заметки по первоисточникам
├── code/
│   ├── b22/                   C++-движок симуляции блэкджека и протокол B22
│   ├── experiments/           Бенчмарк решателей, Келли, подсчёт, таблицы, сверка
│   ├── baseline/              Исходные расчётные программы
│   ├── crosswalk/             Сборка и проверка соответствия PS-утверждений
│   └── requirements.txt       Зафиксированные версии Python-зависимостей
├── data/
│   ├── cards.jsonl            95 проверяемых карточек
│   ├── corpus.jsonl           860 фрагментов корпуса с номерами строк
│   ├── corpus_origin.jsonl    244 сопоставления с исходными документами
│   ├── claims.jsonl           38 утверждений PS01–PS38
│   ├── crosswalk/             Таблицы и результат сопоставления
│   └── SHA256SUMS.txt         Контрольные суммы данных и результатов
├── results/                   Таблицы, протоколы и сырые прогоны
│   ├── baseline/              Результаты исходных расчётов
│   └── b22_raw/               Пакеты симуляций движка B22
└── references/                Аннотации arXiv и каталог доступности источников
```

## Быстрый старт

Проверка целостности и офлайн-валидация не требуют внешних зависимостей:

```bash
sha256sum -c data/SHA256SUMS.txt
sha256sum -c references/SHA256SUMS.txt
python3 code/crosswalk/validate_crosswalk.py
```

### Stage 04B · Проверка правил ENHC

[Отчёт](code/b22/stage04b/Stage_04B_ENHC_RU.md) разделяет влияние ранней проверки блэкджека дилера, момента выдачи карты, возврата дополнительных ставок и стратегии игрока. В [пакете эксперимента](code/b22/stage04b/) доступны код, исходные таблицы и результаты для одного и двух боксов. Для проверки нужен отдельный Python 3.12 с NumPy 2.3.5, а для тестов движка также Git и GNU g++ с поддержкой C++17. [Инструкция](code/b22/stage04b/README_RU.md) содержит команды для Windows и Linux и описание полного прогона.

```bash
python3 -m venv .venv/stage04b
.venv/stage04b/bin/python -m pip install -r code/b22/stage04b/requirements.txt
.venv/stage04b/bin/python code/b22/stage04b/reproduce.py verify
.venv/stage04b/bin/python code/b22/stage04b/reproduce.py tests
.venv/stage04b/bin/python code/b22/stage04b/reproduce.py analysis
```

### Остальные эксперименты

Для воспроизведения расчётов нужны Python 3.12–3.13 и пакеты из `code/requirements.txt`:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r code/requirements.txt
.venv/bin/python code/experiments/replay_base.py     # повтор 10 базовых скриптов и сверка чисел
```

Дополнительные длительные прогоны (запускать из корня репозитория):

```bash
# Сборка C++-движка и проверка протокола B22 (~12 минут с --full)
g++ -O3 -march=native -std=c++17 -pthread code/b22/b22_engine.cpp -o code/b22/b22_engine
python3 code/b22/b22_reproduction.py --out results

# Бенчмарк решателей (до 40 минут на 2 CPU; --quick для короткого прогона)
python3 code/experiments/run_solver_benchmark.py --out results --quick

# Опыты по Келли и пересборка таблиц
python3 code/experiments/kelly_experiments.py --engine code/b22/b22_engine --out results
python3 code/experiments/kelly_table.py results
python3 code/experiments/counting_score.py results/b22_raw results
python3 code/experiments/blackjack_matrix.py results

# Пересборка соответствия PS-утверждений и карточек
python3 code/crosswalk/build_crosswalk.py
```

Внешние инструменты: Rust и `freebj` (`91e9294`) для сверки стороннего блэкджек-движка, `TexasSolver` (`02c8021`, AGPL-3.0) с [патчем консоли](results/texassolver_console_46_to_44.patch) для сопоставления на turn. Сохранённые измерения не перезаписываются при проверке.

## Формат базы знаний

Каждая строка `data/cards.jsonl` — карточка с устойчивым кодом (`A06`, `B22`, `K17`, `M01`, `D04`, `P01`), темой, формулировкой, допущениями, метрикой, единицей измерения, источником, статусом проверки, способом проверки, зависимостями, ограничениями и ссылками на строки `data/corpus.jsonl`.

```jsonl
{"id": "M01", "topic": "Метрика и иерархия источников", "claim": "Сравнимое время до порога требует одинаковой игры, дерева, нормировки ошибки и бюджета.", "status": "извлечено из обзора"}
```

Идентификаторы `PS01–PS38` относятся к внешнему реестру утверждений; их соответствие карточкам базы описано в [docs/reports/claim_crosswalk.md](docs/reports/claim_crosswalk.md) и `data/crosswalk/ps_claim_mapping.jsonl`. Связь означает тематическую опору и не повышает статус доказательства.

## Документация

- [Методология](docs/methodology.md) — статусы, единицы, структура данных
- [Краткий итог](docs/summary.md) — ответы по обеим веткам и охват проверок
- [Покер](docs/poker.md) · [Блэкджек и Келли](docs/blackjack_kelly.md) — сводные карты методов
- [Проверка результатов](docs/validation.md) — контрольные задачи, эталоны, регрессионные группы
- [Журнал расхождений](docs/conflicts.md) · [Таблицы корпуса](docs/tables.md) · [Прогнозы](docs/predictions.md)
- [Ограничения](docs/limitations.md) · [Источники](docs/sources.md)

Отчёты по экспериментам: [B22 и внешний движок](docs/reports/b22_variance.md), [первая разница ветвей](docs/reports/b22_first_difference.md), [бенчмарк решателей](docs/reports/solver_benchmark.md), [подсчёт карт](docs/reports/card_counting.md), [статус CAC2](docs/reports/cac2_status.md), [опыты Келли](docs/reports/kelly_experiments.md), [матрица правил блэкджека](docs/reports/blackjack_rules.md), [38 утверждений PS](docs/reports/poker_claims.md), [соответствие утверждений](docs/reports/claim_crosswalk.md).

## Ограничения

Полный безлимитный холдем не решался; измерения выполнены на одной машине с 2 CPU, 2 ГБ RAM и без GPU. Подсчёт карт рассчитан без индексов, страховки и ошибок игрока; реальные журналы игры для опытов Келли отсутствуют; спецификация CAC2 и часть издательских текстов недоступны открыто. Подробности — в [docs/limitations.md](docs/limitations.md).

## Лицензия

Код распространяется по [MIT](LICENSE). Данные и документация в составе проекта сопровождаются ссылками на первоисточники; при использовании результатов укажите репозиторий и конкретные идентификаторы карточек.
