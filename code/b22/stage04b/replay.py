"""Replay fixtures supplied with Stage 04 using the unmodified pinned engine."""
import json, subprocess, tempfile, os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
def run():
    with tempfile.TemporaryDirectory() as d:
        exe = Path(d)/('pinned.exe' if os.name=='nt' else 'pinned')
        src = ROOT/'pinned/code/b22/b22_engine.cpp'
        subprocess.run(['g++','-O3','-std=c++17','-pthread',str(src),'-o',str(exe)],check=True)
        cases = json.loads((ROOT/'settlement_tests.json').read_text())
        for case in cases:
            deck = Path(d)/'deck.txt'
            deck.write_text(case['stream']+'23456789T',encoding='ascii')
            args = [str(exe),'mode=replay','boxes=1','decks=6','h17=0','das=1','ls=0',
                    'rounds=1',f"enhc={case['enhc']}",f'stream={deck}']
            result = json.loads(subprocess.check_output(args))[0]
            if result != case['observed'] or result['net']!=[case['expected_net']]:
                raise ValueError((case,result))
            print('PASS',case['case'],case['stream'],result['net'])
if __name__ == '__main__':
    run()
