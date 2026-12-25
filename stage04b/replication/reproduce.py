"""Compile the B22 simulator, verify settlement examples and run the paired checks."""
from pathlib import Path
import json
import os
import subprocess
import tempfile
import verify_stage04 as check

here=Path(__file__).resolve().parent
os.chdir(here)
with tempfile.TemporaryDirectory(dir=here) as t:
    exe=Path(t)/('b22_engine.exe' if os.name=='nt' else 'b22_engine')
    subprocess.run(['g++','-O3','-std=c++17','-pthread','b22_engine.cpp','-o',str(exe)],check=True)
    cases=[('peek',0,'5T6A',-1),('double',1,'5T65A',-2),('split',1,'8T8TTA',-2),
           ('natural_tie',1,'ATTA',0),('split_bust',1,'8T85TTA',-2)]
    traces=[]
    for label,enhc,cards,expected in cases:
        src=Path(t)/'shoe.txt'
        src.write_text(cards+'23456789T',encoding='ascii')
        args=[str(exe),'mode=replay','boxes=1','decks=6','h17=0','das=1','ls=0',
              'rounds=1',f'enhc={enhc}',f'stream={src}']
        result=json.loads(subprocess.check_output(args))[0]
        assert result['cards']==[{'A':1,'T':10}.get(c,ord(c)-48) for c in cards]
        assert result['net']==[expected],(label,result)
        traces.append(dict(case=label,enhc=enhc,stream=cards,expected_net=expected,observed=result))
    Path('settlement_tests.json').write_text(json.dumps(traces,indent=2),encoding='utf-8')
    subprocess.run([str(exe),'mode=path','decks=6','das=1','h17=0','cut=78','shoes=200000','seed=41','out=path.bin'],check=True)
check.b15()
check.k17()
print('Checks passed.')
