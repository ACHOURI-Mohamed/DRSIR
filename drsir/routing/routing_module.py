"""RoutingModule (report E.3.2): runs Algorithm 1 of the paper and returns the selected paths.

Algorithm 1 (paper p. 5), mapped line by line in run_algorithm1():
   1  Initialise Online NN (theta), Target NN (theta^) and Replay Memory
   2  for episode <- 1 to n
   3    S_t <- random source-destination pair
   4    while S_t+1 is not a final state (m steps)
   5      eps <- eps_max - steps * decr
   6      select A_t with epsilon-greedy (Eq. 8, report rule)
   7      R_t <- R(S_t, A_t) from the network path-state
   8      get S_t+1
   9      store (S_t, A_t, S_t+1, R_t)
  10      if steps > rss
  11-14     sample mini-batch, Q(S_t,A_t) by Online, Q+ by Target, gradient step on Eq. 7
  15-16     if steps % tup == 0: Target <- Online
  18      S_t <- S_t+1
  22  for every state, the path with the lowest Q-value
  23  store the paths in the Routes (Routing Paths) Data Repository  -> save_paths()
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch

from drsir.config import episodes_for
from drsir.routing.agent import DQNAgent
from drsir.routing.environment import Environment
from drsir.repositories.store import Repositories, pair_key

Pair = Tuple[int, int]


class RoutingModule:
    def __init__(self, cfg: Dict[str, Any], state_cache: Optional[Dict[str, Any]] = None,
                 episodes: Optional[int] = None, seed: Optional[int] = None):
        self.cfg = cfg
        self.dqn = cfg["dqn"]
        self.cache = state_cache if state_cache is not None else {}
        self.episodes = episodes
        self.seed = seed
        torch.set_num_threads(int(self.dqn.get("torch_threads", 1)))

    def _seed(self, ps: Dict[str, Any]) -> int:
        if self.seed is not None:
            return int(self.seed)
        if self.dqn.get("seed_mode", "per_cycle") == "fixed":   # same initial weights and draws every cycle
            return int(self.cfg["seed"]) * 1_000_003
        return int(self.cfg["seed"]) * 1_000_003 + int(ps.get("cycle_id") or 0) * 7919 + int(ps.get("seq") or 0)

    def run_algorithm1(self, ps: Dict[str, Any]) -> Tuple[Dict[Pair, List[int]], Dict[str, Any]]:
        seed = self._seed(ps)
        rng = np.random.default_rng(seed)
        torch.manual_seed(seed)
        env = Environment(ps, self.cfg, rng)
        n_nodes = len({n for p in env.states for n in p})
        n_episodes = self.episodes if self.episodes is not None else episodes_for(self.dqn, n_nodes, 40, 50)

        # line 1: initialise networks and replay memory (warm start keeps the Online weights)
        online = None
        warm = bool(self.dqn.get("warm_start")) and self.cache.get("drsir_dims") == (env.input_size, env.k)
        if warm:
            online = self.cache["drsir_online"]
        agent = DQNAgent(env, self.dqn, rng, online=online)

        # authors' Agent.step() stores (S_t, A_t, R_t, S_t+1) on the NEXT call, and
        # handle_episode_start() clears it: the last transition of each episode is never stored
        store_last = bool(self.dqn.get("store_last_transition", True))
        # authors' update_target_network() assigns a list the model never reads: their Target NN keeps
        # its random initial weights. Off by default (Algorithm 1 line 16); diagnostic only.
        sync = bool(self.dqn.get("target_sync", True))
        if not sync:   # authors: Target NN built independently, its own random Glorot weights forever
            for m in agent.target.net:
                if isinstance(m, torch.nn.Linear):
                    torch.nn.init.xavier_uniform_(m.weight)
                    torch.nn.init.zeros_(m.bias)
        t0 = time.perf_counter()
        training: List[Dict[str, Any]] = []
        for episode in range(n_episodes):                                   # line 2
            t_ep = time.perf_counter()
            state = env.random_state()                                      # line 3
            total, losses, explored, done = 0.0, [], 0, False
            while not done:                                                 # line 4
                action, was_random = agent.select_action(state)             # lines 5-6
                reward, nxt, done = env.step(state, action)                 # lines 7-8
                if store_last or not done:
                    agent.store((state, action, reward, nxt))               # line 9
                agent.steps += 1
                if agent.steps > agent.rss:                                 # line 10
                    losses.append(agent.train_step())                       # lines 11-14
                    if sync and agent.steps % agent.tup == 0:               # line 15
                        agent.sync_target()                                 # line 16
                total += reward
                explored += int(was_random)
                state = nxt                                                 # line 18
            training.append({"episode": episode, "reward": total, "epsilon": agent.epsilon,
                             "loss": float(np.mean(losses)) if losses else None,
                             "explored": explored, "duration_s": time.perf_counter() - t_ep})
        t_train = time.perf_counter() - t0

        q = agent.q_table()                                                  # line 22
        actions = np.argmin(q, axis=1)
        routes = {env.states[i]: env.path(i, int(a)) for i, a in enumerate(actions)}
        if self.dqn.get("warm_start"):
            self.cache["drsir_online"] = agent.online
            self.cache["drsir_dims"] = (env.input_size, env.k)
        q_values = {pair_key(*env.states[i]): {
            "q": [None if not np.isfinite(x) else round(float(x), 4) for x in q[i]],
            "cost": [None if not env.valid[i, j] else round(float(env.rewards[i, j]), 4) for j in range(env.k)],
            "chosen": int(actions[i])} for i in range(env.n_states)}
        info = {"episodes": n_episodes, "steps": agent.steps, "train_steps": max(0, agent.steps - agent.rss),
                "seed": seed, "warm_start": warm,
                "t_train": t_train, "final_epsilon": agent.epsilon, "training": training,
                "q_values": q_values, "n_states": env.n_states, "input_size": env.input_size}
        return routes, info

    @staticmethod
    def save_paths(repos: Repositories, doc: Dict[str, Any]) -> None:
        """Line 23: store the selected paths in the Routing Paths Repository."""
        repos.write_routing_paths(doc)
