# Отчёт о завершении

Дата: 2026-12-23. Папка: `Desktop_organized_supplement`. Исходные файлы в `uploads` не менялись.

**Работа выполнена, но подтверждено не всё.** Часть ключевых вопросов упирается в закрытые спецификации и отсутствие GPU.

## Статус по вопросам

| Вопрос | Статус | Главное | Файл |
|---|---|---|---|
| B22, внешний движок | частично | DAS совпал с WoO до 0,001; NDAS сходится, только если делить пары по таблице DAS; это не подтверждено WoO | `04_results/b22_external_engine_comparison.md` |
| A33, решатели | закрыто для малых игр | 12 методов и вариантов (с LP) на Kuhn, Leduc, river, turn | `04_results/solver_comparison.md` |
| A34, GPU | открыто | измерений нет, только заявления авторов | там же |
| B15, CAC2 | открыто | теги закрыты, система вне рейтинга | `04_results/cac2_status.md` |
| B15, другие системы | частично | Halves выше Hi-Lo во всех 20 сочетаниях; только выгода от ставок | `04_results/card_counting_comparison.md` |
| K17, Келли | закрыто на симуляции | три опыта и конечный горизонт | `01_reports/kelly_supplement.md` |
| Harville (1973) | открыто | полного текста нет, есть метаданные и аннотация | `05_resources_markdown/harville_icm_status.md` |
| Покер | частично | опыты на малых играх, 38 утверждений с источниками | `01_reports/poker_supplement.md` |
| Blackjack | частично | матрица правил; heat и backoff без данных | `01_reports/blackjack_supplement.md` |

Подробный список пробелов: `00_admin/MISSING_supplement.md`.

## Что воспроизведено

- **Все 10 доступных расчётных скриптов базы** дали те же числа: максимальная разница 0. Файл: `04_results/replay_base.json`.
- **Исходный бенчмарк решателей**, 21 прогон: итерации и кривые совпали точно, время отличается из-за процессора. Файл: `04_results/replay_base_bench.json`.
- В `validate.py` численные проверки совпали, проверка корпуса не прошла: нет входных файлов.
- Тесты OpenSpiel `cfr_test`: 31 из 31. PokerKit `test_lookups`: 11 из 11. freebj: 58 + 3 + 5.
- Повторный полный прогон B22 с теми же seed: 23 строки совпали точно.

## Выводы базы, которые изменились или уточнились

1. Расхождение с WoO по дисперсии получило конкретное место: стратегия пар при NDAS, а не порядок карт и не отсечка.
2. Консольная версия TexasSolver на turn решает не совсем ту игру: сообщает 0,025% банка вместо 0,365%. Приложено исправление.
3. Harville (1973) это статья о скачках. ICM в аннотации не упомянут, хотя база называет её статьёй об ICM.
4. Остальные численные выводы базы не изменились.

## Недоступные источники

Полный список с кодами ответа и легальными заменами: `07_archives_and_manifests/manifest_supplement.json`.

| Источник | Ответ | Замена |
|---|---|---|
| Harville, Taylor & Francis; перепечатка World Scientific | 403 | библиотека; открытой копии нет |
| Decision Analysis: 2 статьи | 403 | для Metel есть arXiv 1701.02814; Baker, McHale только метаданные |
| J. Stat. Mech., IEEE, Journal of Investing | 403, 202, 302 | препринты arXiv |
| Форум blackjacktheforum | 403 при последней проверке, раньше открывался | страница QFIT |
| dandbpoker.com, №11, 14, 16 манифеста | сейчас 403, раньше загружались | фрагменты книг №12, 15, 17 |

Из 34 ссылок базы сейчас открываются 30, из 53 новых 44. Ошибка `pandoc` в исходном манифесте означает отсутствие программы, а не отказ сайта.

## Ограничения

- Одна машина: 2 CPU, 2 ГБ памяти, без GPU.
- Полный NLHE не решался нигде.
- Подсчёт карт без индексов, страховки, ошибок игрока и побочного счёта.
- Опыты Келли 1 и 3 с выплатой 1:1; реальных журналов игры нет.
- По большинству статей arXiv прочитана только аннотация. Это указано у каждой записи.
- `01_start_kit_manifest.json` содержит суммы семи документов, которых нет в загрузке. Поэтому целостность загруженных файлов по нему не проверить; их текущие суммы записаны в `manifest_supplement.json`.

## Дубликаты

Среди новых файлов дубликатов нет, с базой совпадений нет. В самой базе пять пар одинаковых файлов: `02_blackjack_B22_*` и `04_CAC2_counting_*` (`counts.py`, `counts.json`, `count_bins.csv`, `shoe.py`, `sensitivity.json`). Они не удалялись. 11 использованных источников уже были в базе, к ним добавлены только выводы и ограничения.

## Зависимости

Python 3.13 и `03_code/requirements_supplement.txt`; g++ 14.2; curl. По желанию: Rust и freebj `91e9294`, TexasSolver `02c8021`.

## Запуск

Из папки `03_code`:

```bash
pip install -r requirements_supplement.txt
g++ -O3 -march=native -std=c++17 -pthread b22_engine.cpp -o /tmp/b22_engine

python replay_base.py ПУТЬ/uploads ../04_results                        # 1 минута
python b22_reproduction.py --shoe-py ПУТЬ/uploads/02_blackjack_B22_shoe.py --out ../04_results   # с --full 12 минут
python run_solver_benchmark.py --out ../04_results                      # до 40 минут
python kelly_supplement.py --engine /tmp/b22_engine --out ../04_results # 2–3 минуты
python kelly_table.py ../04_results
python counting_score.py ../04_results/b22_raw ../04_results
python blackjack_matrix.py ../04_results
python poker_supplement_experiments.py ../04_results                    # 30 секунд
python finalize_supplement.py ПУТЬ/uploads                              # ссылки, дубликаты, SHA-256
```

`b22_reproduction.py` без `--freebj` не сверяет внешний движок и перезапишет `b22_protocol.json` без этих строк.

## Новые файлы и контрольные суммы

SHA-256 всех файлов, включая этот: `00_admin/SHA256SUMS.txt`. Проверка из корня папки: `sha256sum -c 00_admin/SHA256SUMS.txt`.

| Папка | Содержимое |
|---|---|
| `00_admin` | этот отчёт, список пробелов, контрольные суммы |
| `01_reports` | покер, blackjack, Келли |
| `03_code` | движок, симуляции, бенчмарк, проверки |
| `04_results` | таблицы, протоколы, исходные прогоны в `b22_raw` |
| `05_resources_markdown` | источники по покеру, системы счёта, Harville |
| `07_archives_and_manifests` | дополнительный манифест, аннотации arXiv |
