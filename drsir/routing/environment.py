"""Environment of the DQN agent (report E.3.1-E.3.2; paper IV-A-1..3).

States  : source-destination pairs, |S| = N(N-1), ordered like itertools.permutations(nodes, 2)
Actions : index of one of the k candidate paths of the pair; actions beyond the number of
          paths a pair actually has are INVALID and masked everywhere.
Reward  : a cost, computed once per run from the Path-state Data Repository.
  form 'authors' (default):  R = c + b1*n(1/bwa) + b2*n(d) + b3*n(l)      n -> [a,b] = [0,100], c = 1
  form 'report'            :  R = b1/n(bwa) + b2*n(d) + b3*n(l)           n(bwa) -> [0.1, 1], n(d), n(l) -> [0,1]
  Min-Max scope 'pair' (authors): over the paths of the pair; 'global': over all paths of all pairs.
Next state: 'zigzag' (authors' code: fixed successor of the state index, independent of the
            action), or 'random' (uniform). An episode ends after m steps.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from drsir.processing.path_state import PathStateProcessor
from drsir.repositories.store import split_pair

Pair = Tuple[int, int]


def zigzag_order(n: int) -> List[int]:
    """Authors' Environment.zigZag(): rearrange 0..n-1 as a < b > c < d ... (0, 2, 1, 4, 3, ...)."""
    states = list(range(n))
    flag = True
    for i in range(n - 1):
        if flag:
            if states[i] > states[i + 1]:
                states[i], states[i + 1] = states[i + 1], states[i]
        else:
            if states[i] < states[i + 1]:
                states[i], states[i + 1] = states[i + 1], states[i]
        flag = not flag
    return states


class Environment:
    def __init__(self, path_state: Dict[str, Any], cfg: Dict[str, Any], rng: np.random.Generator,
                 k: Optional[int] = None):
        self.cfg = cfg
        self.rng = rng
        self.k = int(k or path_state.get("k") or cfg["processing"]["k"])
        self.steps_per_episode = int(cfg["dqn"]["steps_per_episode"])
        self.next_mode = cfg["dqn"]["next_state"]
        self.encoding = cfg["dqn"]["state_encoding"]
        rcfg = cfg["reward"]
        self.betas = [float(b) for b in rcfg["betas"]]
        self.k_paths: List[List[List[int]]] = []
        self.states: List[Pair] = []
        pairs = {split_pair(key): entry for key, entry in path_state["pairs"].items()}
        nodes = sorted({n for p in pairs for n in p})
        for s in nodes:                       # itertools.permutations order (authors' obs_space)
            for d in nodes:
                if s != d and (s, d) in pairs and pairs[(s, d)]["paths"]:
                    self.states.append((s, d))
        self.index = {p: i for i, p in enumerate(self.states)}
        n_s = len(self.states)
        self.valid = np.zeros((n_s, self.k), dtype=bool)
        self.rewards = np.full((n_s, self.k), np.nan)
        metrics = []
        for i, p in enumerate(self.states):
            entry = pairs[p]
            n_p = min(len(entry["paths"]), self.k)
            self.k_paths.append([list(x) for x in entry["paths"][:n_p]])
            self.valid[i, :n_p] = True
            metrics.append((entry["bwa"][:n_p], entry["delay"][:n_p], entry["loss"][:n_p]))
        self._build_rewards(metrics, rcfg)
        self.order = zigzag_order(n_s)
        self.position = {s: i for i, s in enumerate(self.order)}
        self.state: int = 0
        self.t = 0

    # ------------------------------------------------------------------ reward table (report E.2.3)
    def _build_rewards(self, metrics: List[Tuple[List[float], List[float], List[float]]], rcfg: Dict[str, Any]) -> None:
        form, scope = rcfg["form"], rcfg["norm_scope"]
        floor = float(self.cfg["processing"]["min_bwa_mbps"])
        if form == "authors":
            a, b = rcfg["norm_range"]
            cols = [[1.0 / max(x, floor) for x in bw] for bw, _, _ in metrics], \
                   [list(d) for _, d, _ in metrics], [list(l) for _, _, l in metrics]
            ranges = [(a, b)] * 3
        elif form == "report":
            a, b = rcfg["report_bw_range"]
            if a <= 0:
                raise ValueError("report_bw_range must exclude zero: 1/n(bwa) is used")
            cols = [list(bw) for bw, _, _ in metrics], [list(d) for _, d, _ in metrics], \
                   [list(l) for _, _, l in metrics]
            ranges = [(a, b), (0.0, 1.0), (0.0, 1.0)]
        else:
            raise ValueError("unknown reward form %r" % form)
        normed = []
        for col, (lo, hi) in zip(cols, ranges):
            if scope == "pair":
                normed.append([PathStateProcessor.normalize(v, lo, hi) for v in col])
            elif scope == "global":
                flat = [x for v in col for x in v]
                gl = PathStateProcessor.normalize(flat, lo, hi)
                out, pos = [], 0
                for v in col:
                    out.append(gl[pos:pos + len(v)])
                    pos += len(v)
                normed.append(out)
            else:
                raise ValueError("unknown norm_scope %r" % scope)
        b1, b2, b3 = self.betas
        for i in range(len(metrics)):
            nb, nd, nl = (np.asarray(normed[j][i]) for j in range(3))
            if form == "authors":
                r = float(rcfg.get("constant_cost", 1.0)) + b1 * nb + b2 * nd + b3 * nl
            else:
                r = b1 / nb + b2 * nd + b3 * nl
            self.rewards[i, :len(r)] = r

    # ------------------------------------------------------------------ interface (Figure E.1)
    @property
    def n_states(self) -> int:
        return len(self.states)

    @property
    def input_size(self) -> int:
        return self.n_states if self.encoding == "onehot" else 1

    def encode(self, states: np.ndarray) -> np.ndarray:
        states = np.asarray(states, dtype=np.int64)
        if self.encoding == "onehot":
            out = np.zeros((len(states), self.n_states), dtype=np.float32)
            out[np.arange(len(states)), states] = 1.0
            return out
        if self.encoding == "scalar":
            scale = max(self.n_states - 1, 1)
            return (states.astype(np.float32) / scale).reshape(-1, 1)
        if self.encoding == "scalar_raw":
            return states.astype(np.float32).reshape(-1, 1)
        raise ValueError("unknown state encoding %r" % self.encoding)

    def random_state(self) -> int:
        """Algorithm 1 line 3: a random source-destination pair starts the episode."""
        self.state = int(self.rng.integers(self.n_states))
        self.t = 0
        return self.state

    def reward(self, state: int, action: int) -> float:
        if not self.valid[state, action]:
            raise ValueError("invalid action %d for state %d" % (action, state))
        return float(self.rewards[state, action])

    def next_state(self, state: int) -> int:
        if self.next_mode == "zigzag":
            return self.order[(self.position[state] + 1) % self.n_states]
        if self.next_mode == "random":
            return int(self.rng.integers(self.n_states))
        raise ValueError("unknown next_state mode %r" % self.next_mode)

    def step(self, state: int, action: int) -> Tuple[float, int, bool]:
        """Lines 7-8: reward of the chosen path, next state; done after m steps."""
        r = self.reward(state, action)
        nxt = self.next_state(state)
        self.t += 1
        self.state = nxt
        return r, nxt, self.t >= self.steps_per_episode

    def path(self, state: int, action: int) -> List[int]:
        return self.k_paths[state][action]
