"""DP regeneration, finite peek, multi-hand settlement and paired MC gates."""
import csv
import json
from pathlib import Path

import pytest

MODELS = Path(__file__).resolve().parents[1]/'poker-knowledge/models'
DATA = MODELS/'replication'


@pytest.fixture(scope='module')
def model(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(MODELS))
        import blackjack_experiment as mod
        binary = tmp_path_factory.mktemp('dp')/'check'
        mod.compile_dp(binary)
        yield mod, binary


def test_finite_permutations_and_limits(model):
    mod, exe = model
    samples = mod.rows(exe,'mini')
    assert len(samples)==3
    assert sum(int(r[2]) for r in samples)==122580
    for _,_,_,ref,tab,opt in samples:
        assert float(ref)==pytest.approx(float(tab), abs=1e-12)
        assert float(opt)>=float(tab)-1e-12
    assert mod.rows(exe,'pair',1,10,8,500)[0][0]=='capped'
    aces = mod.rows(exe,'pair',1,10,1,500000)[0]
    fast = mod.rows(exe,'early',1,10,1,500000)[0]
    assert aces[:3]==fast[:3]==['solved','P','P']
    assert float(aces[4])==pytest.approx(float(fast[4]),abs=1e-12)


@pytest.mark.parametrize('decks', [0,1,2])
def test_dp_and_original_engine(model,decks):
    mod, exe = model
    records = json.loads((DATA/'blackjack.json').read_text())
    smoke = records['smoke'][decks]
    result = mod.run(exe,decks,smoke['n'],smoke['seed'])
    assert result['dp']==pytest.approx(smoke['dp'],abs=1e-12)
    for k in ('table','best','delta'):
        assert result['paired_mc'][k]['total']==smoke['paired_mc'][k]['total']
        assert result['paired_mc'][k]['squares']==smoke['paired_mc'][k]['squares']
    full=records['full'][decks]
    assert full['dp']==pytest.approx(result['dp'],abs=1e-12)
    assert full['dp']['delta']>=0
    assert full['n']==10000000 and full['engine_replay_mismatches']==0
    for k in ('table','best','delta'):
        est=full['paired_mc'][k]
        assert est['ci95'][0]<=full['dp'][k]<=est['ci95'][1]
    with (DATA/f'blackjack_{decks or "iid"}.csv').open() as f:
        roots=list(csv.DictReader(f))
    assert len(roots)==full['roots']
    assert sum(float(r['probability']) for r in roots)==pytest.approx(full['mass'],abs=1e-12)
    assert all(float(r['best_ev'])>=float(r['table_ev'])-1e-12 for r in roots)
    index={(int(r['a']),int(r['b']),int(r['up'])):r for r in roots}
    assert len(index)==len(roots)
    for up in (1,10):
        p=(16*decks-1) if up==1 else 4*decks-1
        chance=p/(52*decks-3) if decks else (4 if up==1 else 1)/13
        assert float(index[1,10,up]['best_ev'])==pytest.approx(1.5*(1-chance),abs=1e-12)
    if decks:
        assert all(a!=b for a,b,_ in index)
        assert full['paired_mc']['delta']['ci95'][0]>0
    else:
        assert index[8,8,10]['best']=='P'
        assert index[1,1,1]['best']=='P'


def test_finite_joint_eights_record(model):
    mod, _ = model
    saved=json.loads((DATA/'blackjack_eights.json').read_text())
    assert saved['best']==saved['table']=='P'
    assert saved['player_entries']<saved['cap_per_cache']
    assert saved['dealer_entries']<saved['cap_per_cache']
    assert saved['dp']['delta']==pytest.approx(saved['dp']['best']-saved['dp']['table'],abs=1e-12)
    assert saved['n']==3000000 and saved['engine_replay_mismatches']==0
    for key,r in saved['paired_mc'].items():
        stats=mod.stats(saved['n'],[r['total'],r['squares']],saved['dp'][key])
        assert stats['ci95']==pytest.approx(r['ci95'],abs=1e-12)
        assert stats['ci95'][0] <= saved['dp'][key] <= stats['ci95'][1]
    assert saved['paired_mc']['delta']['ci95'][0]>0


def test_joint_cap_and_independent_replication(model):
    mod,exe=model
    import eights_grid as grid
    capped=grid.parse(mod.rows(exe,'eights',2,10,10,0,500),2,10,10,0,500)
    assert capped['status']=='capped' and capped['n']==0 and 'dp' not in capped
    data=json.loads((DATA/'eights_grid.json').read_text())
    cases=data['cases']
    assert len(cases)==len(grid.RUNS)
    for r,params in zip(cases,grid.RUNS,strict=True):
        assert (r['decks'],r['up'])==params[:2]
        if r['status']=='capped':
            assert 'dp' not in r and r['n']==0
            assert max(r['player_entries'],r['dealer_entries'])==r['cap_per_cache']
        else:
            assert r['status']=='solved' and r['dp']['delta']>=0
            assert r['n']==params[2] and r['engine_replay_mismatches']==0
    assert cases[0]['dp']==cases[-1]['dp']
    assert abs(cases[0]['paired_mc']['delta']['z'])>1.96
    assert abs(cases[-1]['paired_mc']['delta']['z'])<1.96
    assert grid.report(cases)['combined_1d_up6']==data['combined_1d_up6']
