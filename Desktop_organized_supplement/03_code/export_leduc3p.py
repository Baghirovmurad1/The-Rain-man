#!/usr/bin/env python3
"""Export the Leduc-3p tree built by leduc3p_cfr.py to plain-text arrays
for the C++ solver (leduc3p_cfr.cpp).  Deterministic: node order is the
order in which build_leduc_3p constructs the tree.

Edge alignment: exactly one action code and one probability per child edge.
Chance edges get action -1 and their probability; player edges get the
action code (f=0, c=1, r=2) and probability 0."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import leduc3p_cfr as L


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("leduc3p_tree")
    out.mkdir(parents=True, exist_ok=True)
    T = L.build_leduc_3p()
    n = len(T.kind)
    cstart, children, actions, probs = [], [], [], []
    for i in range(n):
        cstart.append(len(children))
        children.extend(T.children[i])
        if T.kind[i] == 0:
            assert len(T.probs[i]) == len(T.children[i])
            actions.extend([-1] * len(T.children[i]))
            probs.extend(T.probs[i])
        elif T.kind[i] == 1:
            assert len(T.actions[i]) == len(T.children[i])
            actions.extend(L.ACT[a] for a in T.actions[i])
            probs.extend([0.0] * len(T.children[i]))
        else:
            assert not T.children[i]
    assert len(children) == len(actions) == len(probs)

    def w(name, vals, fmt="{}"):
        (out / name).write_text("\n".join(fmt.format(v) for v in vals) + "\n")

    w("kind.txt", T.kind)
    w("player.txt", T.player)
    w("infoset.txt", T.infoset)
    w("nchild.txt", [len(c) for c in T.children])
    w("cstart.txt", cstart)
    w("children.txt", children)
    w("actions.txt", actions)
    w("probs.txt", probs, "{:.17g}")
    w("payoff.txt", [f"{a:.17g} {b:.17g} {c:.17g}" for a, b, c in T.payoff])
    (out / "meta.txt").write_text(f"{n} {len(T.infoset_keys)} {T.root}\n")
    print("exported", T.stats(), "edges", len(children), "to", out)


if __name__ == "__main__":
    main()
