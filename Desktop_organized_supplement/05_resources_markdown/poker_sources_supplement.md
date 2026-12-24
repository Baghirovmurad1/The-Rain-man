# Источники по покеру: дополнение

Дата доступа: 2026-12-23. Утверждения с ограничениями лежат в `../../stage2/input/poker_claims_supplement.jsonl` (канонический путь после дедупликации). Если не сказано иное, прочитана только аннотация.

Уже есть в базе, поэтому здесь только недостающее (вывод и ограничение): 1612.06915 (№24), 0911.3100 (№27), 2506.00180 (№29) в `01_start_resource_manifest.json`; 2006.10410, 2605.10900, 2605.19928, 2609.11923 в главном отчёте базы.

## Игры 3+

- [Learning to Correlate in Multi-Player General-Sum Sequential Games](https://arxiv.org/abs/1910.06228), Andrea Celli и др., 2019. preprint. CFR с поведенческими стратегиями может не сходиться к CCE; варианты CFR-S и CFR-Jr подходят к множеству CCE. Ограничение: скорость зависит от игры.
- [Regret Minimization in Non-Zero-Sum Games with Applications to Building Champion Multiplayer Computer Poker Agents](https://arxiv.org/abs/1305.0034), Richard Gibson, 2013. preprint. В играх не с нулевой суммой CFR избегает итеративно строго доминируемых действий; для двух игроков есть граница худшего случая. Ограничение: это слабее равновесия Нэша.

## CE и EFCE

- [Simple Uncoupled No-Regret Learning Dynamics for Extensive-Form Correlated Equilibrium](https://arxiv.org/abs/2104.01520), Gabriele Farina и др., 2021. preprint, расширенная версия NeurIPS 2020. Есть несвязанная динамика без сожалений, сходящаяся к EFCE в общих играх n игроков с идеальной памятью. Ограничение: не равновесие Нэша.
- [Faster No-Regret Learning Dynamics for Extensive-Form Correlated and Coarse Correlated Equilibria](https://arxiv.org/abs/2202.05446), Ioannis Anagnostides и др., 2022. preprint. Ускоренная динамика даёт приближение к EFCE порядка T^(-3/4) вместо T^(-1/2). Ограничение: константы зависят от игры.

## Несколько равновесий

- [Simplified three player Kuhn poker](https://arxiv.org/abs/1704.08124), John Billingham, 2017. preprint. В упрощённой игре Куна на троих при большом банке есть три разных равновесия. Ограничение: упрощённые правила.

## NashConv 3+

- [Projected Exploitability Descent for Nash Equilibrium Computation in Multiplayer Imperfect-Information Games](https://arxiv.org/abs/2606.29169), Sam Ganzfried, 2026. preprint. Алгоритм PED ровно улучшает стратегию в Kuhn на троих; FP и CFR лучше на первых итерациях. Ограничение: не воспроизводилось.

## Subgame solving

- [Safe Subgame Resolving in Multiplayer Games](https://arxiv.org/abs/2611.25981), Boning Li и др., 2026. preprint. Для 3+ игроков доказана условная безопасность; без проверки 12–100% обновлений ухудшали разрыв. Ограничение: Leduc на троих и Kuhn до 6 игроков, не полный холдем.
- [Safe and Nested Subgame Solving for Imperfect-Information Games](https://arxiv.org/abs/1705.02955), Noam Brown и др., 2017. preprint статьи NIPS 2017. Безопасное и вложенное решение подыгр снижает exploitability; метод входил в Libratus. Ограничение: гарантия для двух игроков с нулевой суммой.

## Depth-limited

- [Depth-Limited Solving for Imperfect-Information Games](https://arxiv.org/abs/1805.08195), Noam Brown и др., 2018. preprint. Бот с ограниченной глубиной победил двух прежних сильных ботов на 4 ядрах и 16 ГБ. Ограничение: матчи с ботами, не измерение exploitability.
- [Value Functions for Depth-Limited Solving in Zero-Sum Imperfect-Information Games](https://arxiv.org/abs/1906.06412), Vojtěch Kovařík и др., 2019. preprint. Дано формальное определение игр с ограничением глубины и функций ценности. Ограничение: нулевая сумма.

## Online search

- [Sound Algorithms in Imperfect Information Games](https://arxiv.org/abs/2006.08740), Michal Šustr и др., 2020. preprint, AAMAS 2021 extended abstract. Обычная exploitability плохо описывает онлайн-алгоритм; предложена epsilon-soundness. Ограничение: два игрока, нулевая сумма.

## Абстракция карт

- [Imperfect-Recall Abstractions with Bounds in Games](https://arxiv.org/abs/1409.3302), Christian Kroer и др., 2014. peer-reviewed (EC 2016), препринт. Есть общая граница качества равновесия для абстракций с неидеальной памятью. Ограничение: для определённого класса игр.
- [Effective, Efficient, and General Information Abstraction for Imperfect-Information Extensive-Form Games](https://arxiv.org/abs/2605.10900), Boning Li и др., 2026. preprint. Метод WEVA снижает exploitability максимум более чем на 80% против абстракций по силе руки. Ограничение: заявление авторов, три игры.

## Ошибка абстракции

- [Equilibrium Approximation Quality of Current No-Limit Poker Bots](https://arxiv.org/abs/1612.07547), Viliam Lisy и др., 2016. preprint, воркшоп AAAI-17. Локальный лучший ответ показал, что боты на абстракциях далеки от равновесия. Ограничение: нижняя граница; боты 2016 года.

## ICM

- [The Independent Chip Model and Risk Aversion](https://arxiv.org/abs/0911.3100), George T. Gilbert, 2009. preprint. Честная ставка с одним соперником снижает ожидание игрока по ICM и повышает ожидание остальных. Ограничение: для ставки троих и более не всегда верно.
- [Empirical Validation of the Independent Chip Model](https://arxiv.org/abs/2506.00180), Juho Kim, 2025. peer-reviewed. На 10 000+ турнирах ICM занижает результат больших стеков и завышает коротких. Ограничение: выборка и метод подробно не разбирались.

## Safe exploitation

- [Agents That Certify Their Own Exploits: Confidence-Scheduled Restricted Responses for Safe Opponent Exploitation](https://arxiv.org/abs/2607.28520), Boning Li и др., 2026. preprint. CS-RNR держит потери в заданном бюджете и получает в 6,2 раза больше сравниваемого правила. Ограничение: заявление авторов.
- [Safe Opponent Exploitation For Epsilon Equilibrium Strategies](https://arxiv.org/abs/2307.12338), Linus Jeary и др., 2023. preprint. Безопасная эксплуатация обобщена на приближённые равновесия. Ограничение: гарантия относительно пересмотренной цены игры.

## Opponent modeling

- [Bayes' Bluff: Opponent Modelling in Poker](https://arxiv.org/abs/1207.1411), Finnegan Southey и др., 2012. preprint статьи UAI 2005. Байесовская модель соперника с априорным законом Дирихле. Ограничение: работа 2005 года.
- [Opponent Modeling in Multiplayer Imperfect-Information Games](https://arxiv.org/abs/2212.06027), Sam Ganzfried и др., 2022. preprint. Модель соперника в Kuhn на троих обошла точные равновесные стратегии против набора реальных соперников. Ограничение: результат зависит от набора соперников.

## Оценка популяции

- [Re-evaluating Evaluation](https://arxiv.org/abs/1806.02643), David Balduzzi и др., 2018. preprint статьи NIPS 2018. Nash averaging не смещается от дублирующихся агентов и задач. Ограничение: нулевая сумма агент против агента.
- [$α$-Rank: Multi-Agent Evaluation by Evolution](https://arxiv.org/abs/1903.01373), Shayegan Omidshafiei и др., 2019. preprint. Alpha-Rank ранжирует агентов эволюционной динамикой в играх многих игроков. Ограничение: ранг зависит от параметра.
- [Population-based Evaluation in Repeated Rock-Paper-Scissors as a Benchmark for Multiagent Reinforcement Learning](https://arxiv.org/abs/2303.03196), Marc Lanctot и др., 2023. preprint. Повторяемая игра «камень, ножницы, бумага» предложена как бенчмарк для популяций. Ограничение: не покер.

## Оценка

- [AIVAT: A New Variance Reduction Technique for Agent Evaluation in Imperfect Information Games](https://arxiv.org/abs/1612.06915), Neil Burch и др., 2016. preprint, воркшоп AAAI-17. AIVAT снижает нужное число раздач более чем в 10 раз без смещения. Ограничение: нужна известная стратегия хотя бы одного агента.

## Нейросети

- [DREAM: Deep Regret minimization with Advantage baselines and Model-free learning](https://arxiv.org/abs/2006.10410), Eric Steinberger и др., 2020. preprint. DREAM сходится к Нэшу в играх двоих с нулевой суммой и к EFCCE в остальных. Ограничение: утверждение авторов о формальной версии.

## Варианты CFR

- [Faster Game Solving via Predictive Blackwell Approachability: Connecting Regret Matching and Mirror Descent](https://arxiv.org/abs/2007.14358), Gabriele Farina и др., 2020. preprint статьи AAAI 2021. RM и RM+ связаны с FTRL и OMD через предсказательную подходимость Блэкуэлла. Ограничение: нулевая сумма.

## GPU

- [GPU-Accelerated Counterfactual Regret Minimization](https://arxiv.org/abs/2408.14778), Juho Kim, 2024. preprint. До 401,2 раза быстрее Python OpenSpiel и до 203,6 раза быстрее C++; на малых играх медленнее C++ до 85,5 раза. Ограничение: нет GPU, не воспроизводилось.
- [GPU-CFR: 80x Faster Counterfactual Regret Minimization by Compiling the Game to Static Dataflow and CUDA Graph Replay](https://arxiv.org/abs/2609.11923), Boning Li и др., 2026. preprint. На A100 в 29,8–80,4 раза быстрее прежнего GPU CFR и в 14–258 раз быстрее LiteEFG на четырёх крупных играх. Ограничение: нет GPU, не воспроизводилось.
- [Real-Time Parallel Counterfactual Regret Minimization](https://arxiv.org/abs/2605.19928), Boning Li и др., 2026. preprint. Parallel CFR ускоряет решение в 3,3–3,4 раза на постфлопе NLHE. Ограничение: DGX Spark; не воспроизводилось.
- [Solving Pasur Using GPU-Accelerated Counterfactual Regret Minimization](https://arxiv.org/abs/2508.06559), Sina Baghal, 2025. preprint. CUDA-версия CFR применена к карточной игре Pasur. Ограничение: не покер.
