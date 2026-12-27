"""Shared preflop raise-size schedule for explicit and sampled HU games."""
from dataclasses import dataclass
from fractions import Fraction


@dataclass(frozen=True)
class PreflopGrid:
    open_to: tuple = (25,)
    multipliers: tuple = ("3", "2.2")
    shove_only: bool = True

    def __post_init__(self):
        if (not self.open_to or any(type(x) is not int or x <= 0 for x in self.open_to)
                or tuple(sorted(set(self.open_to))) != self.open_to
                or any(Fraction(str(x)) <= 1 for x in self.multipliers)
                or type(self.shove_only) is not bool):
            raise ValueError("invalid preflop grid")

    @property
    def max_raises(self):
        return 1 + len(self.multipliers) + int(self.shove_only)

    def sizes(self, raises, current):
        if raises < 0 or current < 0:
            raise ValueError("invalid betting state")
        if raises == 0:
            return self.open_to
        if raises <= len(self.multipliers):
            return (int(Fraction(str(self.multipliers[raises - 1])) * current),)
        return ()

    def specification(self):
        return {"open_to": list(self.open_to), "multipliers": [str(x) for x in self.multipliers],
                "shove_only_final_raise": self.shove_only, "max_raises": self.max_raises,
                "all_in": "legal all-in available at each raise opportunity"}
