E=/home/user/.cache/b22_engine; F=/home/user/.cache/fbj/release/freebj
for o in "" "--das" "--h17" "--h17 --das" "--das --lsurr" "--h17 --das --lsurr"; do e=""; [[ $o == *das* ]] && e="$e das=1"; [[ $o == *h17* ]] && e="$e h17=1"; [[ $o == *lsurr* ]] && e="$e ls=1"
$F -n 1M -j 1 --no-playAA --shoe-file /tmp/src/freebj/rc/shoe_1M $o -v 2>&1 | grep -oE '^res = .*|%res = .*|\.res = .*' | sed 's/.*res = //' > /home/user/.cache/f.txt
$E mode=replay stream=/tmp/src/freebj/rc/shoe_1M rounds=1000000 boxes=1 split=both dealerall=1 rsa=0 $e > /home/user/.cache/m.json
python3 - "$o" <<'P'
import json,sys
f=[float(x) for x in open('/home/user/.cache/f.txt')]
m=json.load(open('/home/user/.cache/m.json'))
d=[i for i,(a,b) in enumerate(zip(f,m)) if a!=b['net'][0]]
print(sys.argv[1],len(f),len(m),'diffs',len(d)); 
if d: print(d[0],f[d[0]],m[d[0]])
P
done
