"""DQNAgent (report E.3.2): chooses actions, stores experience, trains Online, syncs Target."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import torch

from drsir.routing.components import ExplorationPolicy, QNetwork, ReplayMemory
from drsir.routing.environment import Environment


class DQNAgent:
    def __init__(self, env: Environment, dqn_cfg: Dict[str, Any], rng: np.random.Generator,
                 online: Optional[QNetwork] = None):
        self.env = env
        self.gamma = float(dqn_cfg["gamma"])
        self.batch_size = int(dqn_cfg["batch_size"])
        self.rss = int(dqn_cfg["rss"])
        self.tup = int(dqn_cfg["tup"])
        self.rng = rng
        self.steps = 0
        self.epsilon = 1.0
        self.policy = ExplorationPolicy(float(dqn_cfg["eps_max"]), float(dqn_cfg["eps_decr"]),
                                        float(dqn_cfg["eps_min"]), dqn_cfg["eps_schedule"], self.rss)
        make = lambda: QNetwork(env.input_size, env.k, int(dqn_cfg["hidden_layers"]),
                                int(dqn_cfg["neurons"]), float(dqn_cfg["lr"]))
        self.online = online if online is not None else make()
        self.target = make()
        self.target.copy_weights(self.online)           # identical at start (paper IV-A-4)
        self.memory = ReplayMemory(int(dqn_cfg["replay_capacity"]), rng)
        self._valid_t = torch.as_tensor(env.valid)
        self._enc_cache = torch.as_tensor(env.encode(np.arange(env.n_states)))

    def _x(self, states: np.ndarray) -> torch.Tensor:
        return self._enc_cache[torch.as_tensor(states, dtype=torch.long)]

    # ------------------------------------------------------------------ Figure E.1 methods
    def select_action(self, state: int) -> Tuple[int, bool]:
        """Lines 5-6: update epsilon, then epsilon-greedy over the valid actions (min Q exploits)."""
        self.epsilon = self.policy.epsilon(self.steps)
        q = self.online.predict(self._x(np.array([state])))[0].numpy()
        return self.policy.choose(q, self.env.valid[state], self.epsilon, self.rng)

    def store(self, experience: Tuple[int, int, float, int]) -> None:
        """Line 9: save (S_t, A_t, R_t, S_t+1) into the Replay Memory."""
        self.memory.add(experience)

    def train_step(self) -> float:
        """Lines 11-14."""
        batch = self.memory.sample(self.batch_size)                         # line 11
        s = np.array([e[0] for e in batch])
        a = torch.as_tensor([e[1] for e in batch], dtype=torch.long)
        r = torch.as_tensor([e[2] for e in batch], dtype=torch.float32)
        s2 = np.array([e[3] for e in batch])
        targets = self.targets(r, s2)                                        # line 13
        return self.online.train_batch(self._x(s), a, targets)               # lines 12 and 14

    def targets(self, rewards: torch.Tensor, next_states: np.ndarray) -> torch.Tensor:
        """Line 13: Q+(S_t, A_t) = R_t + gamma * min over VALID a of Q_target(S_t+1, a)."""
        with torch.no_grad():
            q_next = self.target.predict(self._x(next_states))
            valid = self._valid_t[torch.as_tensor(next_states, dtype=torch.long)]
            q_next = torch.where(valid, q_next, torch.full_like(q_next, float("inf")))
            return rewards + self.gamma * q_next.min(dim=1).values

    def sync_target(self) -> None:
        """Line 16."""
        self.target.copy_weights(self.online)

    def q_table(self) -> np.ndarray:
        """Q-values of every state from the final Online NN (invalid actions = +inf)."""
        q = self.online.predict(self._enc_cache).numpy().astype(np.float64)
        return np.where(self.env.valid, q, np.inf)

    def best_paths(self) -> List[int]:
        """Line 22: for every state, the action with the lowest Q-value."""
        return [int(a) for a in np.argmin(self.q_table(), axis=1)]
