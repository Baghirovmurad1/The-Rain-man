E="${B22_ENGINE:-/tmp/b22_engine}"; O="${OUT_DIR:-/tmp/b22_out}/rows2.jsonl"; mkdir -p "$(dirname "$O")" ; : > $O
r(){ $E boxes=2 shoes=4000000 seed=22 "$@" >> $O; }
A="P2v2:P,P2v3:P,P3v2:P,P3v3:P,P4v5:P,P4v6:P,P6v2:P"
r decks=6 h17=0 ov=$A
r decks=6 h17=1 ov=$A
r decks=6 h17=1 ls=1 ov=$A
r decks=6 h17=1 rsa=1 ov=$A
r decks=8 h17=1 cut=104 ov=$A
r decks=2 h17=1 das=1 cut=26 ov=H9v2:D,P6v7:P,P7v8:P
r decks=6 h17=0 ov=P4v5:P,P4v6:P
r decks=6 h17=0 ov=P2v2:P,P2v3:P,P3v2:P,P3v3:P,P6v2:P
