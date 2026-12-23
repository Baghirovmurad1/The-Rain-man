E=${B22_ENGINE:-/tmp/b22_engine}; O=${1:-${OUT_DIR:-/tmp/b22_out}/rows4.jsonl}; mkdir -p "$(dirname "$O")"; : > $O  # AUDIT P0-6
r(){ $E boxes=2 seed=24 "$@" >> $O; }
# 2 decks: candidate explanations of the WoO 2D H17 DAS row
r shoes=6000000 decks=2 h17=1 das=1 cut=26 ov=S14v4:D
r shoes=6000000 decks=2 h17=1 das=1 cut=26 ov=S14v4:D,P6v7:P,P7v8:P
r shoes=6000000 decks=2 h17=1 das=1 cut=26 ov=P6v7:P,P7v8:P
r shoes=6000000 decks=2 h17=1 das=1 cut=20
# rule matrix: base 6D S17 DAS, one change at a time
N=10000000
r shoes=$N decks=6 das=1
r shoes=$N decks=6 das=1 h17=1
r shoes=$N decks=6 das=0
r shoes=$N decks=6 das=1 ls=1
r shoes=$N decks=6 das=1 rsa=1
r shoes=$N decks=6 das=1 bj=1.2
r shoes=$N decks=6 das=1 enhc=1
r shoes=$N decks=6 das=1 maxh=2
r shoes=$N decks=6 das=1 cut=52
r shoes=$N decks=6 das=1 cut=156
r shoes=$N decks=8 das=1 cut=104
r shoes=$N decks=4 das=1 cut=52
r shoes=20000000 decks=2 das=1 cut=26
r shoes=40000000 decks=1 das=1 cut=26
r shoes=6000000 decks=6 das=1 csm=1
r shoes=6000000 decks=6 csm=1
r shoes=6000000 decks=6 h17=1 csm=1
echo done >> $O.log
