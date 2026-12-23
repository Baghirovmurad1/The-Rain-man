E="${B22_ENGINE:-/tmp/b22_engine}"; O="${OUT_DIR:-/tmp/b22_out}/rows.jsonl"; mkdir -p "$(dirname "$O")" ; : > $O
r(){ $E boxes=2 shoes=4000000 seed=21 "$@" >> $O; }
r decks=6 h17=0 das=1 ls=1 rsa=1
r decks=6 h17=0
r decks=6 h17=1 das=1 ls=1 rsa=1
r decks=6 h17=1
r decks=6 h17=1 das=1
r decks=6 h17=1 ls=1
r decks=6 h17=1 rsa=1
r decks=8 h17=1 cut=104
r decks=2 h17=1 das=1 cut=26
r decks=6 h17=0 ov=H11vA:D
r decks=6 h17=0 ov=H11vA:D,S18v2:d,S19v6:d
r decks=6 h17=0 ov=S18v2:d,S19v6:d
r decks=6 h17=1 ov=H11vA:H,S18v2:S,S19v6:S
