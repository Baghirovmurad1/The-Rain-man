#!/usr/bin/env bash
set -euo pipefail
E=${B22_ENGINE:-"$(dirname "$0")/../b22_engine"}
F=${FREEBJ:-freebj}
shoe=${1:-${B22_SHOE:-shoe_1M}}
test -r "$shoe" || { echo "Missing shoe: $shoe" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for o in "" "--das" "--h17" "--h17 --das" "--das --lsurr" "--h17 --das --lsurr"; do e=""; [[ $o == *das* ]] && e="$e das=1"; [[ $o == *h17* ]] && e="$e h17=1"; [[ $o == *lsurr* ]] && e="$e ls=1"
"$F" -n 1M -j 1 --no-playAA --shoe-file "$shoe" $o -v 2>&1 | grep -oE '^res = .*|%res = .*|\.res = .*' | sed 's/.*res = //' > "$work/f.txt"
"$E" mode=replay stream="$shoe" rounds=1000000 boxes=1 split=both dealerall=1 rsa=0 $e > "$work/m.json"
python3 - "$o" "$work" <<'P'
import json,sys
f=[float(x) for x in open(sys.argv[2] + "/f.txt")]
m=json.load(open(sys.argv[2] + "/m.json"))
d=[i for i,(a,b) in enumerate(zip(f,m)) if a!=b['net'][0]]
print(sys.argv[1],len(f),len(m),'diffs',len(d)); 
if d: print(d[0],f[d[0]],m[d[0]])
if d or len(f) != len(m) or not f: sys.exit(1)
P
done
