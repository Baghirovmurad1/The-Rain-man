# Реестр источников и вычислений

Срез собран 23 декабря 2026 года. Коды слева используются в поле source карточек. Для статьи указана проверенная часть, а для опубликованных программ отдельно обозначено наличие запуска. Измерения данного проекта хранятся в results. Повтор одного фрагмента в разных разделах корпуса считается одним свидетельством.

## Покер

| Код | Источник | Что проверено |
|---|---|---|
| CFR | [Zinkevich, Johanson, Bowling, Piccione, 2007](https://proceedings.neurips.cc/paper/2007/file/08d98638c6fcd194a4b1e6992063e944-Paper.pdf) | Теоремы 2–3, средняя стратегия, локальное сожаление |
| KUHN | [Neller и Lanctot, 2013](https://modelai.gettysburg.edu/2013/cfr/cfr.pdf) | Учебная постановка, разделы 2–3. Цены и лучшие ответы рассчитаны отдельно |
| CFRP | [Tammelin, 2014](https://arxiv.org/abs/1407.5042) | CFR+, также таблица 1 PDC |
| MCC | [Lanctot и соавторы, 2009](https://proceedings.neurips.cc/paper/2009/hash/00411460f7c92d2124a67ea0f4cb5f85-Abstract.html) | Семейство MCCFR, выборка исходов и внешняя выборка |
| DCFR | [Brown и Sandholm, 2019](https://arxiv.org/pdf/1809.04040) | Дисконтирование. Первая версия препринта 2018 года |
| PDC | [Xu и соавторы, IJCAI 2024](https://www.ijcai.org/proceedings/2024/0583.pdf) | Таблица 1, накопление и предсказание, авторство по [карточке публикации](https://www.ijcai.org/proceedings/2024/0583) |
| APC | [Meng и соавторы, 2503.12770](https://arxiv.org/abs/2503.12770) | Название и асимметрия шага, по аннотации |
| RT | [2509.13653](https://arxiv.org/abs/2509.13653) | Адаптивное преобразование и последняя итерация, по аннотации |
| MMD | [Sokota и соавторы, 2206.05825](https://arxiv.org/abs/2206.05825) | Цель регуляризации и постановка, по аннотации |
| DEEP | [Brown и соавторы, ICML 2019](https://proceedings.mlr.press/v97/brown19b.html) | Нейросетевая аппроксимация CFR |
| SD | [Steinberger, 1901.07621](https://arxiv.org/abs/1901.07621) | Хранение сетей итераций |
| DREAM | [Steinberger и соавторы, 2006.10410](https://arxiv.org/abs/2006.10410) | Advantage baselines и разные целевые равновесия |
| ESCHER | [McAleer и соавторы, 2206.04122](https://arxiv.org/abs/2206.04122) | Оценка истории |
| REBEL | [Brown и соавторы, 2007.13544](https://arxiv.org/abs/2007.13544) | Область теоретического результата и поиск |
| RIMPL | [facebookresearch/rebel](https://github.com/facebookresearch/rebel) | README, Liar’s Dice и дата архивирования |
| SOG | [Schmid и соавторы, 2112.03178](https://arxiv.org/abs/2112.03178) | Сочетание управляемого поиска и игры с собой |
| VR | [Xu и соавторы, 2511.08174](https://arxiv.org/abs/2511.08174) | Идентификатор и название, по аннотации |
| OLSS | [Liu и соавторы, ICML 2023](https://proceedings.mlr.press/v202/liu23k.html) | Поиск с ограничением поведения оппонента |
| RL | [Li, Fang, Huang, ICML 2024](https://proceedings.mlr.press/v235/li24t.html) | Выбор абстракции действий |
| WEVA | [Li и Huang, 2605.10900](https://arxiv.org/abs/2605.10900) | Предварительный проход и построение признаков, по аннотации |
| PAR | [Li и Huang, 2605.19928](https://arxiv.org/abs/2605.19928) | Показатель ускорения из индексированной аннотации |
| GPU | [GPU-CFR, 2609.11923](https://arxiv.org/abs/2609.11923) | Идентификация работы и заявления из заголовка. Численная проверка открыта |
| OS | [OpenSpiel 2.0.2](https://pypi.org/project/open-spiel/2.0.2/) | Локально установлены pyspiel и модуль тестов. [Определение метрики](https://github.com/google-deepmind/open_spiel/blob/master/open_spiel/python/algorithms/exploitability.py) сверено с установленным кодом. [Python CFR](https://github.com/google-deepmind/open_spiel/blob/master/open_spiel/python/algorithms/cfr.py) и C++ различаются |
| PK | [PokerKit 0.7.9](https://pypi.org/project/pokerkit/0.7.9/) | Запущены lookup-тесты и StandardHighHand |
| TEX | [TexasSolver](https://github.com/bupticybee/TexasSolver) и [выпуски](https://github.com/bupticybee/TexasSolver/releases) | README, benchmark для 0.1.0 и наличие v0.2.0 |

## Блэкджек и риск

| Код | Источник | Что проверено |
|---|---|---|
| WO9 | [Wizard of Odds, приложение 9](https://wizardofodds.com/games/blackjack/appendix/9/6ds17r4/) | Шесть колод, S17. Две строки B1 и правила расчёта сплитов |
| WOV | [Wizard of Odds, дисперсия](https://wizardofodds.com/games/blackjack/variance/) | Summary Table и метод оценки по нескольким рукам |
| PEN | [Blackjack in Color, глава 4](https://www.blackjackincolor.com/penetration3.htm) | Глубина, сценарий Hi-Lo и крайние значения графика |
| TAG | [QFIT, сравнение систем](https://qfit.com/card-counting.htm) | Теги по рангам, типы шкал |
| TC | [QFIT, пересчёт true count](https://www.qfit.com/CalculatingTrueCounts.htm) | Знаменатели и округление |
| REKO | [Начальный счёт](https://www.qfit.com/book/ModernBlackjackPage71.htm) и [стратегия REKO](https://www.qfit.com/cardcounting/REKO/) | Шесть колод и единый индекс |
| HILO | [Wizard of Odds, Hi-Lo](https://wizardofodds.com/games/blackjack/card-counting/high-low/) | Сверены числовые пороги Illustrious 18 и Fab 4 |
| FREE | [FreeBJ 1.2.2](https://docs.rs/freebj/1.2.2/freebj/) и [проект](https://github.com/kevin-lesenechal/freebj) | Интерфейс и каталог тестов, только обзор документации |
| RCK | [Busseti, Ryu и Boyd, 2016](https://web.stanford.edu/~boyd/papers/kelly.html) и [статья](https://arxiv.org/pdf/1603.06183) | Разделы 4–5.1, достаточная граница риска, исходная модель IID |
| DR | [Sun и Boyd, 1812.10371](https://arxiv.org/abs/1812.10371) | Максимум худшего роста и множество допустимых законов, по аннотации |

## Локальные доказательства

| Код | Файл или группа | Назначение |
|---|---|---|
| CORPUS | Сводный корпус иего разметка | Нумерация строк, справочники и соответствия `data/corpus_origin.jsonl` |
| TABLES | docs/tables.md | Восстановленные таблицы корпуса |
| MATH | poker.md и blackjack_kelly.md | Вывод формул и подстановки |
| POKER | code/baseline/poker.py | Кун, Leduc, ICM и P2 |
| RIVER | code/baseline/river.py | Лучшие ответы, LP, перестановки, блокеры |
| BENCH | code/baseline/bench.py | Независимые процессы и измерения времени |
| BJ | code/baseline/blackjack.py | Рекурсия и два теста Монте-Карло |
| PAIR | code/baseline/pair.py | Полное распределение после одного сплита |
| SHOE | code/baseline/shoe.py | Два бокса, срез, статистика по шузам |
| SENS | code/baseline/sensitivity.py | Парный повтор при ином решении |
| COUNT | code/baseline/counts.py | Калибровка и отложенная проверка |
| IND | code/baseline/indices.py | Условные модельные таблицы |
| RISK | code/baseline/risk.py и code/baseline/validate.py | Келли, пути, точная проверка барьера |
| TEST | code/baseline/regress.py | Восемь групп тестов по строке 405 |

## Адресные первоисточники

- [Neller и Lanctot, разделы 2–3](https://modelai.gettysburg.edu/2013/cfr/cfr.pdf), [исходную статью о CFR](https://proceedings.neurips.cc/paper/2007/file/08d98638c6fcd194a4b1e6992063e944-Paper.pdf), [CFR+](https://arxiv.org/abs/1407.5042) и [DCFR](https://arxiv.org/abs/1809.04040).
- [Deep CFR](https://proceedings.mlr.press/v97/brown19b.html), [ReBeL](https://arxiv.org/abs/2007.13544), [код CFR](https://github.com/google-deepmind/open_spiel/blob/master/open_spiel/python/algorithms/cfr.py) и [метрики OpenSpiel](https://github.com/google-deepmind/open_spiel/blob/master/open_spiel/python/algorithms/exploitability.py).
- [таблицу ожидаемых выплат для шести колод и S17](https://wizardofodds.com/games/blackjack/appendix/9/6ds17r4/), [описание дисперсии и ковариации](https://wizardofodds.com/games/blackjack/variance/) и [FreeBJ](https://github.com/kevin-lesenechal/freebj).
- [Келли с ограничением риска](https://web.stanford.edu/~boyd/papers/kelly.html) и [Келли при неопределённости распределения](https://arxiv.org/abs/1812.10371).
