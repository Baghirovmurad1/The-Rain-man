"""Exact AIVAT partitions and low-memory best response checks on saved strategies."""
import hashlib
import json
from pathlib import Path

import pytest

pytest.importorskip("pyspiel")
MODELS = Path(__file__).resolve().parents[1]/'poker-knowledge/models'
DATA = MODELS/'replication'


@pytest.fixture
def br(monkeypatch):
    monkeypatch.syspath_prepend(str(MODELS))
    import sequence_br
    return sequence_br


@pytest.mark.parametrize('name,count', [('kuhn_poker', 30), ('leduc_poker', 5520)])
def test_aivat_partitions(monkeypatch, name, count):
    monkeypatch.syspath_prepend(str(MODELS))
    import aivat_partitions as model
    records = json.loads((DATA/'aivat.json').read_text())
    subset = [r for r in records if r['game'] == name]
    assert len(subset) == 3
    for saved in subset:
        r = model.enumerate_game(name, saved['known']=='both', saved['exact_q'])
        assert r['probability'] == pytest.approx(1, abs=1e-12)
        assert 0 < r['H'] < count and 0 < r['W'] < count and r['terminals']==count
        assert r['max_abs_mean_correction'] < 1e-12
        for field in ('raw', 'imaginary', 'aivat'):
            assert abs(r[field]['bias']) < 1e-12
            assert r[field]['sd'] == pytest.approx(saved[field]['sd'], abs=1e-12)
        assert r['aivat']['sd'] < r['raw']['sd']
        if r['exact_q']:
            assert r['aivat']['sd'] < 1e-12
        else:
            assert abs(saved['mc']['z']) <= 3
            assert saved['mc']['ci95'][0] > 0


def test_aivat_new_opponent(monkeypatch):
    monkeypatch.syspath_prepend(str(MODELS))
    import aivat_partitions as model
    for bet in (.02, .95):
        r = model.enumerate_game('kuhn_poker', False, opponent_override=lambda _: {0:1-bet, 1:bet})
        assert abs(r['aivat']['bias']) < 1e-12
        assert r['max_abs_mean_correction'] < 1e-12
    with pytest.raises(ValueError):
        model.enumerate_game('kuhn_poker', False, True)


@pytest.mark.parametrize('name,info,terminals', [('kuhn_poker',48,312), ('leduc_poker',25800,1043952)])
def test_best_from_disk(br, name, info, terminals):
    curve = br.unpack(DATA/f'{name}_curve.json')
    path = DATA/curve['best_file']
    best = br.unpack(path)
    assert curve['sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()
    winner = min(curve['checkpoints'], key=lambda row: row['nash_conv'])
    assert hashlib.sha256(br.canonical(best['strategy'])).hexdigest()==winner['strategy_sha256']
    assert winner['nash_conv']==best['nash_conv']
    engine = br.Sequences(name)
    assert len(engine.info)==info and engine.seq.shape[1]==terminals
    def compare(path, reference):
        profile = br.unpack(path)
        result = engine.evaluate(profile)
        ref = br.unpack(DATA/reference)
        assert ref['sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
        assert profile['best_response_actions']==result['best_response_actions']
        for key in ('gains', 'expected_returns', 'best_response_values', 'nash_conv'):
            assert result[key] == pytest.approx(profile[key], abs=1e-9)
            assert result[key] == pytest.approx(ref[key], abs=1e-9)
        assert sum(result['gains'])==pytest.approx(result['nash_conv'], abs=1e-12)
        assert result['status']==profile['status']
        return result['nash_conv']
    if name=='kuhn_poker':
        assert compare(path,'kuhn_reference.json')<1e-6
        for player in range(3):
            assert br.reference(path,player)==pytest.approx(best['best_response_values'][player], abs=1e-9)
    else:
        old = br.unpack(MODELS/'leduc3_saved.json')
        assert engine.evaluate(old)['nash_conv']==pytest.approx(old['nash_conv'], abs=1e-9)
        original = next(r for r in curve['checkpoints'] if r['solver']=='mccfr_ext' and r['iterations']==200000)
        canonical = {k:sorted(v) for k,v in old['strategy'].items()}
        assert hashlib.sha256(br.canonical(canonical)).hexdigest()==original['strategy_sha256']
        milestone = compare(DATA/'leduc_cfrplus_100.json.xz','leduc_100_reference.json')
        assert milestone == pytest.approx(.0857236427254, abs=1e-9)
        assert compare(path,'leduc_reference.json') <= milestone < old['nash_conv']


def test_malformed_strategy(br):
    engine = br.Sequences('kuhn_poker')
    for bad in ([(0,-.1),(1,1.1)], [(0,.3),(0,.7)], [(0,.1),(1,.1)]):
        profile = br.unpack(DATA/'kuhn_poker_best.json.xz')
        profile['strategy'][next(iter(engine.info))] = bad
        with pytest.raises(ValueError):
            engine.evaluate(profile)
    profile['strategy'].popitem()
    with pytest.raises(ValueError):
        engine.evaluate(profile)


def test_regenerate_tiny(br, tmp_path):
    import leduc_checkpoints as solver
    solver.solve('kuhn_poker', 'mccfr_ext', [100], tmp_path, 0)
    br.summarize(tmp_path, tmp_path/'results', 'kuhn_poker')
    small = br.unpack(tmp_path/'results/kuhn_poker_curve.json')['checkpoints'][0]
    expected = next(r for r in br.unpack(DATA/'kuhn_poker_curve.json')['checkpoints']
                    if r['solver']=='mccfr_ext' and r['iterations']==100)
    assert small['nash_conv']==pytest.approx(expected['nash_conv'], abs=1e-9)
