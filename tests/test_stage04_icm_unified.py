"""Rational oracle, direction of finish order and chip-fair bets."""
from fractions import Fraction as F
from pathlib import Path
import json
import pytest

MODELS=Path(__file__).resolve().parents[1]/'poker-knowledge/models'


@pytest.fixture
def model(monkeypatch):
    monkeypatch.syspath_prepend(str(MODELS))
    import icm_unified
    return icm_unified


@pytest.mark.parametrize('s',[(1,), (1,2), (2,3,5), (2,2,15,10), (2,6,1,4,5)])
def test_exact_orders(model,s):
    p=tuple(range(len(s),0,-1))
    estimate=model.values(s,p)
    assert estimate==model.values(s,p,'permutations')
    assert sum(estimate)==sum(p)
    assert model.values(s,[1])==tuple(F(x,sum(s)) for x in s)
    assert model.values(s,[3]*len(s))==(3,)*len(s)


def test_elimination_direction(model):
    for s in ((1,1,10),(2,3,5),(5,2,3),(10,10,10)):
        p=(70,30,0)
        expected=tuple(map(float,model.values(s,p)))
        assert model.values(s,p,'icm_orders')==pytest.approx(expected, abs=1e-12)
        for method in ('gr','adjusted'):
            assert sum(model.values(s,p,method))==pytest.approx(100,abs=1e-9)
        assert model.values(s,[1],'gr')==pytest.approx(tuple(x/sum(s) for x in s),abs=1e-10)
    with pytest.raises(ValueError):
        model.values((2,3,4,5),(3,1),'gr')


def test_fairness_and_exclusions(model):
    s=(4,3,1)
    paths=((F(1,3),(2,-2,0)),(F(2,3),(-1,1,0)))
    assert model.fair_change(s,[1],paths)==(0,0,0)
    change=model.fair_change(s,[1,1],paths)
    assert max(change[:2])<0<change[2] and sum(change)==0
    with pytest.raises(ValueError,match='chip-fair'):
        model.fair_change(s,[1,1],[(1,(1,-1,0))])
    with pytest.raises(ValueError,match='conserve'):
        model.fair_change(s,[1,1],[(1,(1,0,0))])
    with pytest.raises(ValueError,match='positive'):
        model.fair_change(s,[1,1],[(F(1,2),(3,-3,0)),(F(1,2),(-3,3,0))])
    with pytest.raises(ValueError):
        model.values(s,[1,2,0])


def test_multiway_exact_witness(model):
    data=model.witness()
    delta=tuple(map(F,data['delta']))
    assert sum(delta)==0 and delta[0]==delta[1]==F(1055,262548)
    assert delta[3]==-F(82897,49729680)
    assert data['bystander']==3


def test_unified_grid(model):
    saved=json.loads((MODELS/'replication/icm_unified.json').read_text())
    got=model.run()
    assert got['full']==saved['full'] and got['smoke']==saved['smoke']
    assert got['full']['prize_cases']==9800
    assert got['full']['strict_sign_violations']==0
    assert got['three_way']['delta']==saved['three_way']['delta']
    for a,b in zip(got['examples'], saved['examples'],strict=True):
        for method,ev in a['estimates'].items():
            assert ev==pytest.approx(b['estimates'][method],abs=1e-9)
