# Перепрогон после фиксов AUDIT (2026-12-24): было / стало

Все команды запускались из `Desktop_organized_supplement/03_code/` с собранным `g++ -O2 -std=c++17 -pthread b22_engine.cpp`. Полный перепрогон бенчмарка солверов НЕ делался (нужны бинарь TexasSolver и среда OpenSpiel; сделан только пересбор CSV из сохранённого JSON) — это TODO ниже, а не перегенерация.

| Блок | Команда | Seed / размер | Артефакты |
|---|---|---|---|
| B22 матрица | `B22_ENGINE=/tmp/b22_engine OUT_DIR=<out> bash b22_scripts/rows4.sh` | seed 24, как раньше; 20 строк (конфиг 2D cut=20 теряется: шуз «высыхает» на активной раздаче — как в оригинале) | `b22_raw/rows4.jsonl`, `blackjack_rules_matrix.csv` (+`_machine.csv`) |
| B22 база seed-sensitivity | `/tmp/b22_engine mode=stats decks=6 das=1 shoes=10000000 seed=25,26,27` | 10 млн шузов каждый | только этот отчёт |
| Подсчёт cnt | `B22_ENGINE=... bash b22_scripts/cnt.sh` затем `python3 counting_score.py <b22_raw> <04_results>` | seeds 31-35, 6-30 млн шузов | `b22_raw/cnt_*.json`, `card_counting_comparison.csv`, `card_counting_comparison_raw.json` |
| Kelly | `python3 kelly_supplement.py --engine /tmp/b22_engine --out ../04_results` + `kelly_table.py` | seed 20261223; exp2: 200k шузов seed 41 в движке | `kelly_sensitivity.json`, `kelly_comparison.csv`, `kelly_comparison_tidy.csv` |
| Солверы CSV | `python3 run_solver_benchmark.py --out ../04_results --rebuild-csv` | без перепрогона экспериментов (saved JSON) | `solver_benchmark.csv` 1677 -> 1681 строк (+LP), `solver_time_to_threshold.md` |

## Kelly exp2 (рост на 100 раундов)

| Правило | Было | Стало (edge/var, CLIP авт.) | Стало (точная по бину) |
|---|---:|---:|---:|
| полная Келли по Hi-Lo TC | 0.00165 | 0.00158 | — |
| половинная | 0.00123 | 0.00119 | — |
| полная, но минимум | 0.00089 | 0.00082 | — |
| точная Келли по эмпирическому распределению бина | — | — | 0.00165 |
| постоянная 1% без счёта | -0.01100 | -0.01100 | — |

CLIP: было fit ±10 / lookup ±20 с edge=0 для редких бинов; стало один CLIP=10 (хвосты на fit: -10: 8395, +10: 3899), edge — взвешенный PAVA. Просадка: перестановок 1 -> 20. Exp1: `shrunk` помечен `shrunk_is_oracle=true` (оракул по истинному p). Exp3: добавлены `prior_sensitivity` (7 априоров) и `sample_averaged_growth` (точное усреднение по Bin(400,p)).

## Подсчёт карт (6D S17 DAS, 75%, ставки 1-12)

| Система | SCORE было | SCORE стало | N0 стало ± SE |
|---|---:|---:|---:|
| Hi-Lo | 12.49 | 12.48 | 80133 ± 2005 |
| KO/REKO tags | 12.37 | 12.37 | 80864 ± 2173 |
| Zen | 12.76 | 12.75 | 78440 ± 2089 |
| Wong Halves | 13.87 | 13.86 | 72151 ± 1940 |

Halves против Hi-Lo после перепрогона: минимальный z = 6,90 по комбинациям (раньше 7,20 на старом методе) — вывод переживает Бонферрони (20 сравнений, порог |z|≈3,0). Ранги KO/Zen/Hi-Lo внутри шума (парные z<2) — не ранжировать без поправки.

## Матрица правил (уровень EV, % ставки; seed 24)

| Конфиг | Было | Стало | Комментарий |
|---|---:|---:|---|
| База 6D S17 DAS | -0.428% | -0.428% | strategy_optimal=1 |
| ENHC | -0.599% | -0.525% | strategy_optimal=1 |
| 6:5 | -1.786% | -1.786% | strategy_optimal=0 |
| 1D | -0.021% | +0.011% | strategy_optimal=0 |
| 2D S17 | -0.243% | -0.244% | strategy_optimal=1 |

Все прочие 6D-строки совпали бит-в-бит (стратегии для них не менялись). Для 6:5 `dist_box1`/`dist_round` теперь заполнены (сумма = rounds); раньше движок писал гистограммы только при bj==1.5.

Seed-sensitivity базы (10 млн шузов): seed24 −0,4276%, seed25 −0,4281%, seed26 −0,4222%, seed27 −0,4164% (SE одного прогона ≈0,006 п.п.) — headline −0,428% устойчив.

## Дополнение (этап 04, 2026-12-24)

| Блок | Команда | Seed / размер | Артефакты |
|---|---|---|---|
| PS16 сохранённые стратегии | `ps16_saved_strategies.py generate|verify ../04_results/ps16_saved_strategies.json` | CFR+ 20000 итераций, детерминированно; verify без перерешения | `ps16_saved_strategies.json`; полные 0,102925/0,123484 (было 0,103023/0,123222 при TensorCFR-5000), своя ~5e-8 |
| Устойчивость SCORE | `score_robustness.py <b22_raw> <04_results>` | split seeds 0–4, бутстрэп B=1000 seed 12345; канон. репликация max Δ 5,3e-15 | `score_robustness.csv` (260 строк), `score_robustness.md` |
| Безопасная эксплуатация расширенная | `safe_exploitation_extended.py ../04_results` | 6 моделей P2 × eps-сетка, игры с 1 и 2 ставками; CFR+ 20000 | `safe_exploitation_extended.json/.md`; uniform eps=0: 0,308823 (как раньше) |

Сводка и выводы: `../01_reports/stage04_ps16_score_safeexploit.md`. Этапы
16Б–16Д (400 досок, эмпирика ICM, AIVAT, CPU/GPU на OMEN) не выполнялись —
статусы прежней таблицы не менялись.

## Что НЕ перегенерировано (TODO)

- Бенчмарк солверов целиком: нужен бинарь TexasSolver (console, AGPL) и среда OpenSpiel/PokerKit/Torch; `--rebuild-csv` только привёл CSV в соответствие JSON (LP и wall_seconds). Полный перепрогон — отдельная задача на машине с TexasSolver.
- Полные тексты для 31 обзорного утверждения PS (приоритет PS16/19/21/22/23) — см. `../../stage2/EVIDENCE_AND_STAGE2B_TODO.md`; статусы не повышены.
- Stage2b: 52 карточки, ревью MAP, семантический валидатор — там же.
- Оптимальные стратегии по DP вместо таблиц WoO+отклонения; exact-Kelly для 1D (стратегия partial) — открытые научные задачи из AUDIT P2.
