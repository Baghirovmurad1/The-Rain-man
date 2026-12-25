import os
from pathlib import Path
import sys,json,subprocess
sys.path.insert(0,str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'baseline'))
import importlib.util
s=importlib.util.spec_from_file_location('shoe',str(__import__('pathlib').Path(__file__).resolve().parents[2] / 'baseline' / 'shoe.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
shoe = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("B22_SHOE", "shoe_1M")
raw=Path(shoe).read_text();v=[10 if c=='T' else 1 if c=='A' else int(c) for c in raw if c in '123456789TA']
pos=0
def draw():
    global pos; c=v[pos%len(v)];pos+=1;return c
N=200000
def run(E):
    global pos
    pos=0;j=json.loads(subprocess.run([E,'mode=replay',f"stream={shoe}",f'rounds={N}','boxes=2','split=seq','dealerall=0','rsa=0'],capture_output=True,text=True,check=True).stdout)
    d=0;f=None
    for i,x in enumerate(j):
        p0=pos;r=m.round2(draw)
        cs=[v[k%len(v)] for k in range(p0,pos)]
        if r!=x['net'] or cs!=x['cards']:
            f=(i,cs,r,x);break
    print('rounds equal' if f is None else 'FIRST DIFF',i,f)
    if f or len(j) != N:
        sys.exit(1)
run(os.environ.get("B22_ENGINE", str(Path(__file__).resolve().parents[1] / "b22_engine")))
