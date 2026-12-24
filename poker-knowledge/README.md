# Как пользоваться базой

Начните с [краткого итога](summary.md), затем выберите [покер](poker.md) или [блэкджек и Келли](blackjack_kelly.md). Для перепроверки есть [задачи и тесты](validation.md), [расхождения](conflicts.md), [источники](sources.md), [таблицы корпуса](tables.md) и [прогнозы](predictions.md). Исходные выводы отделены от собственных испытаний. Все суммы выражены в условных единицах.

## Быстрый поиск

Из каталога work можно выполнить команды ниже. Для поиска достаточно Python со стандартным SQLite и поддержкой FTS5. Поиск по слову возвращает номера строк корпуса и подходящие карточки. По идентификатору выводится полная карточка, по номеру строки — исходный текст и привязки к документам.

```powershell
python -X utf8 code/find.py A29
python -X utf8 code/find.py дисперси
python -X utf8 code/find.py 557
python -X utf8 code/validate.py
```

Для следующей сессии ИИ достаточно передать весь архив. На старте прочитать state.json, summary.md и нужные карточки knowledge.jsonl. Затем открыть указанные строки fragments.jsonl и результаты из results. Для спорного вывода нужно проверить статус карточки, зависимости, версию и пределы применимости по conflicts.md и sources.md. Новые измерения лучше хранить отдельной версией.

## Полное воспроизведение

Расчёты проверены в Linux на CPython 3.12.16. На Windows для воспроизведения нативных модулей подходит отдельная среда Linux в WSL2 с Python 3.12. Файл requirements.txt фиксирует прямые версии испытанного набора. Повторный запуск run_all.py пишет результаты в новый каталог рядом с work, оставляя исходный отчёт и измерения доступными для сравнения. Время и шаг, достигнутый при бюджете в миллисекундах, зависят от нагрузки.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python code/run_all.py
```

Исходный пакет требуется только для повторной проверки его контрольной суммы и совпадения с отдельным планом. Пути ниже предполагают, что оба входных файла лежат на уровень выше work.

```bash
python3 code/check_kit.py ../AI_Study_Kit.zip ../AI_STUDY_PLAN.md
```

## Данные

| Путь | Содержимое |
|---|---|
| knowledge.jsonl | Карточки со статусами, источниками, условиями, единицами, способом проверки и ограничениями |
| knowledge.sqlite | Те же карточки, связи, источник, фрагменты и полнотекстовый индекс |
| fragments.jsonl | 1 104 части текста с нумерацией строк и автоматически найденными числовыми токенами |
| input_manifest.json, origin.jsonl | Порядок, хеши и сопоставление с шестью исходными документами |
| progress.jsonl, state.json | Решения по каждому блоку, этапы, открытые вопросы и следующее действие |
| results/bench.json, results/medians.json | Полные кривые и медианы порога, времени, ошибки и памяти |
| results/poker.json, results/river.json | Лучшие ответы, LP, сертификат Куна, ICM и обе ставки ривера |
| results/blackjack.json, results/pair.json | Условные EV, закон дилера, Монте-Карло и распределения после сплита |
| results/shoes.npz | По шузу хранятся число раундов, суммы первого и второго боксов, суммы их квадратов, сумма произведений. Отдельный массив первых выплат |
| results/first_difference.json, results/sensitivity.json | Первая разница ветвей и парный бутстреп |
| results/counts.json, results/count_bins.csv | Проверочные частоты, средние, стандартные ошибки и оценка пропуска карт |
| results/indices.csv | Модельные отклонения. Словарь полей приведён в разделе 3 отчёта о блэкджеке |
| results/risk.json, results/barrier.json | Параметры и независимая численная проверка ограничения на стартовый капитал |
| results/answers.json, results/comparison.json, results/regress.json | Вычисленные ответы, сверка допусков и регрессионные группы |
| results/coverage.json, SHA256SUMS.txt | Охват и контрольные суммы файлов пакета |

## Примеры запросов SQLite

```sql
SELECT id, claim, check_method FROM cards WHERE status='противоречие';
SELECT * FROM links WHERE id='A29';
SELECT line, part, body FROM search_text WHERE search_text MATCH 'дисперси*' LIMIT 10;
SELECT c.id, o.file, o.source_line, o.exact FROM cards c
JOIN links l ON c.id=l.id JOIN origin o ON o.line=l.line WHERE c.id='B03';
```
