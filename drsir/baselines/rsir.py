"""RSIR baseline (RSIRpaths, paper V-E-1): tabular Q-learning on the SAME states, actions and
reward as DRSIR (Environment), as in the authors' qlearning.py / RL_paths_threading.py.

  Q initialised uniformly at random in [0, 1)                    (authors: init_q(type="random"))
  action: with probability exploit_prob = 0.8 the valid action of minimum Q, otherwise a
          uniformly random valid action                          (authors: epsilon=0.8 means EXPLOIT)
  update: Q[s,a] += alpha * (R + gamma * min_a' Q[s',a'] - Q[s,a])   (Eq. 1)
          at the last step of an episode: Q[s,a] += alpha * (R - Q[s,a])   (authors' terminal update)
          The authors' code adds gamma * argmin (an INDEX) instead of the minimum value: fixed here.
  alpha = 0.98, gamma = 0.1, 800 episodes (N <= 32) or 2500 episodes (N > 32), 30 steps each.
  Output: for every state, the valid action of minimum Q.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from drsir.config import episodes_for
from drsir.repositories.store import pair_key
from drsir.routing.environment import Environment

Pair = Tuple[int, int]


class RSIRRouting:
    def __init__(self, cfg: Dict[str, Any], state_cache: Optional[Dict[str, Any]] = None,
                 episodes: Optional[int] = None, seed: Optional[int] = None):
        self.cfg = cfg
        self.rcfg = cfg["rsir"]
        self.episodes = episodes
        self.seed = seed

    def run(self, ps: Dict[str, Any]) -> Tuple[Dict[Pair, List[int]], Dict[str, Any]]:
        seed = self.seed if self.seed is not None else (
            int(self.cfg["seed"]) * 1_000_003 + int(ps.get("cycle_id") or 0) * 7919 + int(ps.get("seq") or 0))
        rng = np.random.default_rng(seed)
        cfg = dict(self.cfg)
        cfg["dqn"] = dict(self.cfg["dqn"], steps_per_episode=int(self.rcfg["steps_per_episode"]))
        env = Environment(ps, cfg, rng)
        n_nodes = len({n for p in env.states for n in p})
        n_episodes = self.episodes if self.episodes is not None else episodes_for(self.rcfg, n_nodes, 800, 2500)
        alpha, gamma, p_exploit = float(self.rcfg["alpha"]), float(self.rcfg["gamma"]), float(self.rcfg["exploit_prob"])
        if self.rcfg.get("q_init", "random") == "random":
            q = rng.random((env.n_states, env.k))
        else:
            q = np.zeros((env.n_states, env.k))
        valid = env.valid
        valid_idx = [np.flatnonzero(valid[i]) for i in range(env.n_states)]
        masked = lambda row, i: np.where(valid[i], row, np.inf)
        t0 = time.perf_counter()
        training = []
        for episode in range(n_episodes):
            s = env.random_state()
            total, done, explored = 0.0, False, 0
            while not done:
                if rng.random() < p_exploit:
                    a = int(np.argmin(masked(q[s], s)))
                else:
                    a = int(rng.choice(valid_idx[s]))
                    explored += 1
                r, s2, done = env.step(s, a)
                if done:
                    q[s, a] += alpha * (r - q[s, a])
                else:
                    q[s, a] += alpha * (r + gamma * float(np.min(masked(q[s2], s2))) - q[s, a])
                total += r
                s = s2
            training.append({"episode": episode, "reward": total, "epsilon": 1 - p_exploit, "loss": None,
                             "explored": explored})
        t_train = time.perf_counter() - t0
        qm = np.where(valid, q, np.inf)
        actions = np.argmin(qm, axis=1)
        routes = {env.states[i]: env.path(i, int(a)) for i, a in enumerate(actions)}
        # every 20th episode only, to keep the time series small (2500 episodes on 48 nodes)
        step = max(1, n_episodes // 200)
        q_values = {pair_key(*env.states[i]): {
            "q": [None if not np.isfinite(x) else round(float(x), 4) for x in qm[i]],
            "cost": [None if not valid[i, j] else round(float(env.rewards[i, j]), 4) for j in range(env.k)],
            "chosen": int(actions[i])} for i in range(env.n_states)}
        info = {"episodes": n_episodes, "seed": seed, "t_train": t_train, "training": training[::step],
                "q_values": q_values, "n_states": env.n_states}
        return routes, info
