E="${B22_ENGINE:-/tmp/b22_engine}"; O="${OUT_DIR:-/tmp/b22_out}/rows3.jsonl"; mkdir -p "$(dirname "$O")" ; : > $O
r(){ $E boxes=2 shoes=3000000 seed=23 "$@" >> $O; }
L=(P2v2:P P2v3:P P3v2:P P3v3:P P4v5:P P4v6:P P6v2:P)
for x in "${L[@]}"; do s=""; for y in "${L[@]}"; do [[ $x != $y ]] && s="$s,$y"; done; r decks=6 h17=0 ov=${s:1}; done
r decks=2 h17=1 das=1 cut=26 ov=H9v2:D
r decks=2 h17=1 das=1 cut=26 ov=P6v7:P
r decks=2 h17=1 das=1 cut=26 ov=P7v8:P
r decks=2 h17=1 das=1 cut=52
