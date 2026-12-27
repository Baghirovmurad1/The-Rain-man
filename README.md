<p align="center">
  <img src="assets/banner.svg" alt="The Rain Man Project" width="100%">
</p>

[![CI](https://github.com/Baghirovmurad1/The-Rain-man/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/Baghirovmurad1/The-Rain-man/actions/workflows/ci.yml)
![Python 3.12–3.13](https://img.shields.io/badge/Python-3.12%20%7C%203.13-blue)
![License MIT](https://img.shields.io/badge/license-MIT-green)

# The Rain Man Project

Исследовательский репозиторий по вычислительной теории игр, моделированию блэкджека и риску капитала. Код на Python и C++, данные экспериментов и независимые проверки математических утверждений. Это исследование, а не обещание прибыли от игры.

## Состояние проекта

В `master` находится контрольная версия Stage 05.1R: исправления оценки AIVAT на Leduc-3p, проверка правил OBO и ENHC, повторный расчёт статистики и контроль целостности. [Протокол и команды](stage05/VALIDATION_05_1R.md).

| Направление | Материалы |
|---|---|
| Покер: CFR, MCCFR, оценка стратегий, ICM | [Обзор](docs/poker.md), [бенчмарк](docs/reports/solver_benchmark.md), [Stage 05](stage05/REPORT_RU.md) |
| Блэкджек: правила, распределение выплат | [B22](docs/reports/b22_variance.md), [Stage 04B](stage04b/REPORT_RU.md), [независимая репликация](code/b22/stage04b/README_RU.md) |
| Критерий Келли и неопределённость | [Эксперименты](docs/reports/kelly_experiments.md), [ограничения](docs/limitations.md) |
| Валидация и источники | [Методология](docs/methodology.md), [проверки](docs/validation.md), [первичные источники](docs/sources.md) |

Прототипы Stage 06 (префлоп и стратегическое постфлоп-продолжение) развиваются отдельно от `master`: [preflop-solver](https://github.com/Baghirovmurad1/The-Rain-man/tree/stage06/preflop-solver), [strategic-postflop-hu](https://github.com/Baghirovmurad1/The-Rain-man/tree/stage06/strategic-postflop-hu). Их результаты не входят в контрольную версию Stage 05.1R.

## Воспроизведение

Из корня репозитория. Для проверки контрольных сумм и сопоставления утверждений достаточно Git, Python 3 и `sha256sum` (в Windows — Git Bash или WSL).

```bash
sha256sum -c SHA256SUMS
sha256sum -c data/SHA256SUMS.txt
sha256sum -c references/SHA256SUMS.txt
python3 code/crosswalk/validate_crosswalk.py
```

Для расширенной валидации используется Python 3.12 и компилятор с поддержкой C++17. Команды ниже рассчитаны на Linux/WSL:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ci.txt -c stage05/constraints-ci.txt
bash Desktop_organized_supplement/03_code/build_blackjack_ext.sh
python stage05/verify_reproducibility.py --checksums-only
python -m pytest -q -rs
```

[Полный протокол Stage 05.1R](stage05/VALIDATION_05_1R.md) включает численные, регрессионные и архивные проверки. Для остальных расчётов см. [зависимости](code/requirements.txt) и [методологию](docs/methodology.md). Не перезаписывайте сохранённые результаты при повторных экспериментах.

## Основные результаты

- В сравнении на Leduc CFR+ прошёл порог exploitability 0,02 на 80-й итерации, CFR на 510-й в условиях опубликованного эксперимента. [Бенчмарк](docs/reports/solver_benchmark.md), `results/baseline/bench.json`.
- Для 6D S17 DAS результаты B22 по среднему, дисперсии и ковариации совпали с Wizard of Odds до 0,001. Расхождение NDAS локализовано в стратегии разделения пар. [Протокол](docs/reports/b22_variance.md), `results/b22_protocol.json`.
- Независимая проверка Stage 05.1R выявила и исправила два источника смещения AIVAT. Для воспроизведения требуется полная история симулятора; применение к обычным публичным журналам игры не подтверждено. [Валидация](stage05/VALIDATION_05_1R.md).

Остальные численные результаты, условия сравнения и допуски находятся в [сводке](docs/summary.md) и [отчётах](docs/reports/). Сравнивайте результаты только в пределах описанного протокола.

## Код и данные

| Каталог | Назначение |
|---|---|
| [`code/`](code/) | Движки и исходные расчётные программы |
| [`stage04b/`](stage04b/), [`stage05/`](stage05/) | Модели, протоколы и проверка соответствующих этапов |
| [`tests/`](tests/) | Регрессионные тесты |
| [`data/`](data/) | Карточки утверждений, корпус, соответствия источникам |
| [`results/`](results/) | Сохранённые измерения и сырые прогоны |
| [`docs/`](docs/), [`references/`](references/) | Документация и источники |
| [`assistant/`](assistant/README_RU.md) | Экспериментальный интерфейс и проверка соответствия движку |
| [`poker-knowledge/`](poker-knowledge/README.md), [`stage2/`](stage2/README.md) | Ранние базы знаний и архив сопоставления утверждений |
| [`uploads/`](uploads/README.md), [`Desktop_organized_supplement/`](Desktop_organized_supplement/) | Исходные материалы и исторический пакет дополнения |

Каждая карточка в `data/cards.jsonl` содержит идентификатор, утверждение, статус проверки, допущения и источник. Связь с другой карточкой не считается новым доказательством. Форматы и статусы описаны в [методологии](docs/methodology.md).

## Ограничения

Полный NLHE в контрольной версии не решён. Результаты малых игр и ограниченных деревьев не доказывают сходимость в полном многопользовательском холдеме. Для Блэкджека и Келли выводы зависят от правил, допущений и доступной информации. Исторические расчёты проводились на ограниченном оборудовании, реальные журналы игры для опытов Келли отсутствуют. [Ограничения и открытые вопросы](docs/limitations.md).

## Вклад и лицензия

[Правила внесения изменений](CONTRIBUTING.md). Собственный код проекта распространяется по [MIT](LICENSE); условия использования сторонних материалов и инструментов перечислены в [THIRD_PARTY.md](THIRD_PARTY.md).
