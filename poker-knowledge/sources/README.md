# poker-knowledge/sources/ — полные тексты первоисточников (4 PDF)

Загружены владельцем проекта 2026-12-24. Размеры байт-в-байт совпадают с
манифестом `uploads/01_start_resource_manifest.json`; SHA256 посчитаны по файлам
и сверяются валидатором (`validate_poker_knowledge.py`) и тестами.

| Файл | Источник | Манифест | Страниц | Что проверено по полному тексту |
|---|---|---:|---:|---|
| `23_19-Science-Superhuman_Supp.pdf` | Brown & Sandholm, Pluribus supplementary (Science) | #23, 577404 B | 30 | Linear MCCFR, negative-regret pruning 95%, depth-limited search, память (реестр SRC-P0-PLURIBUS-SUPP) |
| `25_11481-13-15009-1-2-20201228.pdf` | Burch et al., AIVAT (AAAI 2018) | #25, 524957 B | 8 | Теорема 1 (несмещённость, стр.5); SD −85%, в 44 раза меньше игр (стр.7–8) — PS31 |
| `28_GR-ICM-11b.pdf` | Diaconis & Ethier, Gambler's Ruin and the ICM (Statistical Science 2022) | #28, 1741211 B | 31 | ICM неадекватна (аннотация, стр.1); точное вычисление до N=200 (стр.3); асимптотика const/N³ (стр.2, 2.5) — PS21 |
| `29_2506.pdf` | Kim, Empirical Validation of the ICM (IEEE CoG 2025, arXiv:2506.00180v2, CC BY 4.0 по метаданным PDF) | #29, 277443 B | 4 | Таблица III стр.3: large +5,59e-3 (p=0,004), small −4,44e-3 (p<0,001); ограничение независимости тестов (III.D) — PS20 |

Права: сами тексты — издательские/авторские произведения, лицензией MIT
репозитория не покрываются (см. `THIRD_PARTY.md`); Kim — CC BY 4.0 по
метаданным arXiv-PDF. Остальные P0-материалы (Libratus, основной Pluribus,
DeepStack, Tipton, HoldemResources HTML и т.д.) в checkout по-прежнему
отсутствуют и представлены только манифестом uploads.
