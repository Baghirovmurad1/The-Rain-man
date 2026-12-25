# knowledge_base/ — экспорт базы знаний проекта «Покер» (95 карточек)

Поставленный владельцем проекта экспорт `knowledge.md` (665 952 байт,
SHA256 `0b0cf246cbab9ede99c29e2b93b655bb2c275acd3ee0bcbaf275aa158d88cecc`):
95 карточек (M01–M05, A01–A35, B01–B27, K01–K17, C01–C07, D01–D04) и приложение
«дополнительные таблицы SQLite» из шести таблиц. Это и есть корпус, на который
ссылается Stage 01/02 (`stage2/input/cards_scope.jsonl`, строки корпуса в карточках).

## Файлы

| Файл | Что это |
|---|---|
| `knowledge.md` | Исходный экспорт как поставлен (не редактируется; хэш сверяется валидатором) |
| `build_knowledge_base.py` | Детерминированный офлайн-парсер: md → JSONL + SQLite + reconciliation |
| `cards.jsonl` | 95 карточек: все поля (claim, assumptions, metric/unit, corpus_lines, source_codes, version, source_type, status, verification_method, depends_on, limitations, formula, evidence_base, source_descriptions) |
| `blocks.jsonl` / `sources.jsonl` / `dependencies.jsonl` / `links.jsonl` / `origin.jsonl` / `fragments.jsonl` | Таблицы приложения дословно (29 / 49 / 59 / 417 / 540 / 1104 строк) |
| `knowledge.db` | SQLite-база, построенная из тех же таблиц (cards + 6 таблиц приложения, индексы по links/dependencies) — первая SQLite в checkout |
| `reconciliation.json` | Машинная сверка с `stage2/input/cards_scope.jsonl` и все инварианты целостности |

## Сверка с репозиторием (reconciliation)

Stage-02 выборка `cards_scope.jsonl` содержала 82 записи: 44 реальные карточки
экспорта (M01–M03, A01–A35, C01/C02/C05/C06, D01/D03) и 38 metadata-only
заглушек P01–P38 без текста. Экспорт поставляет недостающие **51 карточку**
(B01–B27 «Аудит симуляторов блэкджека» и правила, K01–K17 Келли, M04/M05,
C03/C04/C07, D02/D04). Все 44 пересекающиеся карточки совпадают с выборкой
дословно по claim, topic и status (проверяется генератором, валидатором и тестами).

Инварианты, подтверждённые на экспорте:

- счётчики приложения совпадают с объявленными: blocks 29, sources 49,
  dependencies 59, links 417, origin 540, fragments 1104 — все строки валидный JSON;
- коды источников карточек (49) ↔ таблица sources — взаимно однозначное соответствие;
- зависимости карточек == таблица dependencies (59 рёбер), граф ацикличен;
- строки корпуса карточек == таблица links по каждой карточке (417);
- блоки карточек ↔ таблица blocks — биекция (29 блоков, все используются);
- 28 карточек с формулой, 38 с доказательной базой (JSON разобран);
- статусы карточек: проверено расчётом 38, сверено с первоисточником 27,
  извлечено из обзора 12, воспроизведено экспериментом 11, открытый вопрос 4
  (A33, A34, B15, K17), противоречие 3 (B22, C02, C05).

## Границы

- Это **данные**, а не новые утверждения проекта: статусы карточек — авторские
  статусы экспорта (в т.ч. «противоречие» у B22/C02/C05), они не переносятся
  автоматически в таксономию верификации Stage 03 (`claims_decomposed.jsonl`).
- Новых связей PS→card для 51 новой карточки не утверждается: это кандидаты
  для будущего stage2b-прохода. Исторический `stage2/input/cards_scope.jsonl`
  не изменён (байт-в-байт вход Stage 02).
- Текстовый корпус, на который указывают `origin.jsonl`/`fragments.jsonl`
  (6 исходных md-файлов ресёрча), в checkout по-прежнему отсутствует.

## Команды

```bash
python3 poker-knowledge/knowledge_base/build_knowledge_base.py
python3 poker-knowledge/validate_poker_knowledge.py
python3 -m pytest tests/test_poker_knowledge.py -q
```
