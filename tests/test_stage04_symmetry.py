"""Regression guard on the per-triple and per-order criteria, PS21."""
from pathlib import Path
import json

import pytest

MODELS = Path(__file__).resolve().parents[1]/'poker-knowledge/models'


def test_gr_equivariance(monkeypatch):
    monkeypatch.syspath_prepend(str(MODELS))
    import gr_symmetry as model
    gr=model.gr
    coef=gr.fit_regression(*gr.solve_all_starts(60),60)
    for value in model.predict(coef,(20,20,20)).values():
        assert value==pytest.approx(1/6,abs=1e-12)
    caps=(3,12,45)
    ref=model.predict(coef,caps)
    for p in gr.ORDERS:
        pred=model.predict(coef,tuple(caps[i] for i in p))
        assert sum(pred.values())==pytest.approx(1,abs=1e-12)
        for o in gr.ORDERS:
            assert pred[o]==pytest.approx(ref[tuple(p[i] for i in o)],abs=1e-12)


def test_gr_held_out(monkeypatch):
    monkeypatch.syspath_prepend(str(MODELS))
    import gr_symmetry as model
    expected=json.loads((MODELS/'replication/gr_symmetry.json').read_text())
    for row,ref in zip(model.run()['grids'], expected['grids'], strict=True):
        assert row['original']['worse_triples']>0
        assert row['symmetric']['worse_triples']==0
        assert row['symmetric']['worse_orders']>0
        for method in ('original','symmetric','icm'):
            assert row[method]['max_error']==pytest.approx(ref[method]['max_error'],abs=1e-9)
