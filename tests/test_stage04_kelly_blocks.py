"""Risk against initial wealth. Independent enumeration and exact binomial bounds."""
from itertools import product
from pathlib import Path
import json
import math
import pytest

MODELS=Path(__file__).resolve().parents[1]/'poker-knowledge/models'


@pytest.mark.parametrize('horizon,length',[(5,2),(6,3),(5,1)])
def test_first_crossing(monkeypatch,horizon,length):
    monkeypatch.syspath_prepend(str(MODELS))
    import kelly_blocks as model
    probs=(.31,.71)
    f=.24
    total=0.
    for latent in product(probs,repeat=math.ceil(horizon/length)):
        for draws in product((0,1),repeat=horizon):
            prob=.5**len(latent)
            wealth=1.
            hit=False
            for j,outcome in enumerate(draws):
                p=latent[j//length]
                prob*=p if outcome else 1-p
                wealth*=1+f if outcome else 1-f
                hit|=wealth<.5
            total+=prob*hit
    assert model.crossing(f,probs,length,horizon)==pytest.approx(total,abs=1e-12)


def test_limits(monkeypatch):
    monkeypatch.syspath_prepend(str(MODELS))
    import kelly_blocks as model
    assert model.upper_cp(0,100)==pytest.approx(1-.05**.01,abs=1e-12)
    assert model.upper_cp(100,100)==1.
    assert model.crossing(0,(.31,.71))==pytest.approx(0,abs=1e-12)
    assert model.crossing(.5,(0.,),1,1)==0
    assert model.crossing(.5,(0.,),1,2)==1


def test_paired_records(monkeypatch):
    monkeypatch.syspath_prepend(str(MODELS))
    import kelly_blocks as model
    result=json.loads((MODELS/'replication/kelly_blocks.json').read_text())
    for key in ('iid','dependent'):
        run=result[key]
        for rule in run['rules'].values():
            assert rule['within_budget']
            assert model.upper_cp(rule['breaches'],run['paths'])==pytest.approx(rule['cp95_upper'],abs=1e-12)
            assert model.crossing(rule['f'],run['biases'])==pytest.approx(rule['exact_risk'],abs=1e-12)
        assert run['paired_grid_minus_iid_rck']['ci95'][0]>0
    assert result['dependent']['rules']['iid_rck']['exact_risk']>result['iid']['rules']['iid_rck']['exact_risk']
