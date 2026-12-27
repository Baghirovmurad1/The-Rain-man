"""External-sampling HU with exact own-reach averaging on the preflop tree."""
from .sampled_hu import SampledHU, regret_probs


class ExactPreflopAverageHU(SampledHU):
    """Keep sampled regret updates and average preflop policies every step."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        hands = [sorted({deal[p] for deal in self.hands}) for p in range(2)]
        self.preflop_plan = [[], []]
        self.preflop_sum = {}
        for player in range(2):
            def walk(state, raises, history, parent, hand):
                actor = state.turn
                actions = self.actions(state, 0, raises)
                key = (actor, str(hand) + "|" + repr(history))
                if actor == player:
                    self.preflop_plan[player].append((key, actions, parent))
                    self.preflop_sum[key] = [0.] * len(actions)
                for j, action in enumerate(actions):
                    nxt, street, nr, terminal, reveal = self.transition(state, 0, raises, action)
                    if terminal or reveal:
                        continue
                    next_parent = (key, j) if actor == player else parent
                    walk(nxt, nr, history + (self.label(action),), next_parent, hand)
            for hand in hands[player]:
                walk(self.root, 0, (), None, hand)

    def average_preflop(self, player):
        reach, policies = {}, {}
        for key, actions, parent in self.preflop_plan[player]:
            weight = 1. if parent is None else reach[parent[0]] * policies[parent[0]][parent[1]]
            reach[key] = weight
            entry = self.entries.get(key)
            probs = regret_probs(entry.regrets) if entry else [1/len(actions)] * len(actions)
            policies[key] = probs
            acc = self.preflop_sum[key]
            for j, p in enumerate(probs):
                acc[j] += weight * p

    def step(self):
        for player in (0, 1):
            self.average_preflop(1-player)
            delta, average, _ = self.sample_update(player)
            for key, inc in delta.items():
                row = self.entries[key].regrets
                for j, x in enumerate(inc):
                    row[j] += x
            for key, inc in average.items():
                row = self.entries[key].average
                for j, x in enumerate(inc):
                    row[j] += x
        self.iterations += 1

    def preflop_rows(self):
        out = []
        for plan in self.preflop_plan:
            for key, actions, _ in plan:
                acc = self.preflop_sum[key]
                total = sum(acc)
                probs = [x/total for x in acc] if total else [1/len(acc)] * len(acc)
                out.append([key[0], key[1], [self.label(a) for a in actions], probs])
        return sorted(out, key=lambda row: (row[0], row[1]))
