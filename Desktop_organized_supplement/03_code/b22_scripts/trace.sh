E="${B22_ENGINE:-/tmp/b22_engine}"; F="${FREEBJ:-freebj}"; CARDS="${CARDS:-shoe_1M}"; OUT_DIR="${OUT_DIR:-/tmp/b22_out}"; mkdir -p "$OUT_DIR"  # AUDIT P0-6
for o in "" "--das" "--h17" "--h17 --das" "--das --lsurr" "--h17 --das --lsurr"; do e=""; [[ $o == *das* ]] && e="$e das=1"; [[ $o == *h17* ]] && e="$e h17=1"; [[ $o == *lsurr* ]] && e="$e ls=1"
$F -n 1M -j 1 --no-playAA --shoe-file "$CARDS" $o -v 2>&1 | grep -oE '^res = .*|%res = .*|\.res = .*' | sed 's/.*res = //' > "$OUT_DIR/f.txt"
$E mode=replay stream="$CARDS" rounds=1000000 boxes=1 split=both dealerall=1 rsa=0 $e > "$OUT_DIR/m.json"
OUT_DIR="$OUT_DIR" python3 - "$o" <<'P'
import json,sys,os
d=os.environ["OUT_DIR"]
f=[float(x) for x in open(d+'/f.txt')]
m=json.load(open(d+'/m.json'))
diffs=[i for i,(a,b) in enumerate(zip(f,m)) if a!=b['net'][0]]
print(sys.argv[1],len(f),len(m),'diffs',len(diffs))
if diffs: print(diffs[0],f[diffs[0]],m[diffs[0]])
P
done
