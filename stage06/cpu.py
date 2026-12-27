"""Alternating full-tree CFR updates and a native C++ traversal."""
import ctypes as C
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import numpy as np


@lru_cache(maxsize=1)
def native():
    src = Path(__file__).parent / "native" / "traverse.cpp"
    key = hashlib.sha256(src.read_bytes()).hexdigest()[:20]
    directory = Path(tempfile.gettempdir()) / ("rainman-cpu-" + key)
    directory.mkdir(exist_ok=True)
    lib = directory / ("traverse.dll" if os.name == "nt" else "traverse.so")
    if not lib.exists():
        tmp = directory / ("build-" + str(os.getpid()) + lib.suffix)
        cmd = [os.environ.get("CXX", "g++"), "-O3", "-std=c++17", "-shared"]
        if os.name != "nt":
            cmd.append("-fPIC")
        subprocess.run(cmd + [str(src), "-o", str(tmp)], check=True)
        os.replace(tmp, lib)
    dll = C.CDLL(str(lib))
    ptr_i = np.ctypeslib.ndpointer(dtype=np.int32, flags="C_CONTIGUOUS")
    ptr_d = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    fn = dll.rainman_traverse
    fn.argtypes = ([C.c_int] * 5 + [ptr_i] * 5 + [ptr_d] * 2 +
                   [ptr_i] * 2 + [ptr_d] * 3 + [C.POINTER(C.c_double)])
    fn.restype = C.c_int
    return fn


def traverse(g, policy, player):
    delta = np.zeros(g.nslots)
    reach = np.empty(len(g.keys))
    value = C.c_double()
    status = native()(len(g.owner), g.players, len(g.keys), g.nslots, player,
                      g.owner, g.info, g.offsets, g.children, g.slots,
                      g.chance, g.payoff, g.info_owner, g.info_offsets,
                      policy, delta, reach, C.byref(value))
    if status:
        raise RuntimeError("native traversal failed")
    return delta, reach, value.value


def bininary_factors(t):
    """Zero-based schedule from b-inary 9d1509f, expressed independently."""
    if t < 0:
        raise ValueError("negative iteration")
    power = 0 if t == 0 else 4 ** ((t.bit_length() - 1) // 2)
    a = max(t - 1, 0) ** 1.5
    d = t - power
    return a / (a + 1), 0.5, (d / (d + 1)) ** 3


def regret_policy(g, regrets, counts=None):
    positive = np.maximum(regrets, 0)
    sums = np.add.reduceat(positive, g.info_offsets[:-1])
    counts = np.diff(g.info_offsets) if counts is None else counts
    denom = np.repeat(sums, counts)
    sizes = np.repeat(counts, counts)
    return np.divide(positive, denom, out=1.0 / sizes, where=denom > 0)


class Solver:
    """Players update in order. Average each player's pre-update behavior."""
    def __init__(self, game, method="cfrplus"):
        if method not in ("cfrplus", "dcfr", "bininary"):
            raise ValueError("unknown update rule")
        self.game, self.method = game, method
        self.regrets = np.zeros(game.nslots)
        self.average_sum = np.zeros(game.nslots)
        self.iteration = 0
        self.counts = np.diff(game.info_offsets)
        self.slot_owner = np.repeat(game.info_owner, self.counts)
        self.slot_info = np.repeat(np.arange(len(game.keys)), self.counts)
        self.player_slots = [np.flatnonzero(self.slot_owner == p) for p in range(game.players)]
        self.uniform_slots = 1.0 / np.repeat(self.counts, self.counts)

    def current(self):
        return regret_policy(self.game, self.regrets, self.counts)

    def average(self):
        g = self.game
        s = np.add.reduceat(self.average_sum, g.info_offsets[:-1])
        den = np.repeat(s, np.diff(g.info_offsets))
        return np.divide(self.average_sum, den, out=g.uniform(), where=den > 0)

    def step(self):
        g = self.game
        t = self.iteration
        for p in range(g.players):
            policy = self.current()
            delta, reach, _ = traverse(g, policy, p)
            if self.method == "bininary":
                alpha, beta, gamma = bininary_factors(t)
            mask = self.player_slots[p]
            ids = self.slot_info[mask]
            old = self.regrets[mask]
            inc = delta[mask]
            weight = reach[ids] * policy[mask]
            if self.method == "cfrplus":
                self.regrets[mask] = np.maximum(0, old + inc)
                self.average_sum[mask] += (t + 1) * weight
            elif self.method == "dcfr":
                alpha = t ** 1.5 / (t ** 1.5 + 1)
                self.regrets[mask] = old * np.where(old >= 0, alpha, 0.5) + inc
                self.average_sum[mask] += (t + 1) ** 2 * weight
            else:
                self.regrets[mask] = old * np.where(old >= 0, alpha, beta) + inc
                self.average_sum[mask] = gamma * self.average_sum[mask] + weight
        self.iteration += 1
