"""Building blocks of the DQN agent (report E.3.2, Figure E.1).

  QNetwork           Online and Target networks (report E.3.3)
  ReplayMemory       experience replay (paper IV-A-5)
  ExplorationPolicy  decaying epsilon-greedy (paper IV-A-6, report Annexe 1 rule)
"""
from __future__ import annotations

import collections
from typing import Any, Deque, List, Optional, Sequence, Tuple

import numpy as np
import torch
from torch import nn

Experience = Tuple[int, int, float, int]  # (S_t, A_t, R_t, S_t+1) as state indices


class QNetwork(nn.Module):
    """Input layer (1 neuron for the scalar encodings, |S| for one-hot) -> hidden ReLU layers -> k outputs.

    Glorot uniform weights, zero biases (authors' code: glorot_uniform / zeros), Adam optimiser,
    squared-error loss averaged over the mini-batch (Eq. 7).
    """

    def __init__(self, input_size: int, output_size: int, hidden_layers: int = 1, neurons: int = 50,
                 lr: float = 0.01):
        super().__init__()
        layers: List[nn.Module] = []
        width = input_size
        for _ in range(hidden_layers):
            layers += [nn.Linear(width, neurons), nn.ReLU()]
            width = neurons
        layers.append(nn.Linear(width, output_size))
        self.net = nn.Sequential(*layers)
        for m in self.net:
            if isinstance(m, nn.Linear):
                nn.init.xavier_uniform_(m.weight)
                nn.init.zeros_(m.bias)
        self.optimizer = torch.optim.Adam(self.parameters(), lr=lr, betas=(0.9, 0.999), eps=1e-8)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)

    @torch.no_grad()
    def predict(self, states: torch.Tensor) -> torch.Tensor:
        """Q-values for a batch of encoded states, shape (batch, k)."""
        return self.net(states)

    def train_batch(self, states: torch.Tensor, actions: torch.Tensor, targets: torch.Tensor) -> float:
        """One gradient step on L = mean((Q+ - Q(S_t, A_t))^2) (Eq. 7, Algorithm 1 line 14)."""
        q = self.net(states).gather(1, actions.view(-1, 1)).squeeze(1)  # line 12: Q(S_t, A_t), Online NN
        loss = torch.mean((targets - q) ** 2)
        self.optimizer.zero_grad()
        loss.backward()
        self.optimizer.step()
        return float(loss.item())

    def copy_weights(self, source: "QNetwork") -> None:
        """Target <- Online (weights and biases, Algorithm 1 line 16)."""
        self.load_state_dict(source.state_dict())


class ReplayMemory:
    """Fixed-capacity FIFO of experiences; uniform mini-batches without replacement."""

    def __init__(self, capacity: int, rng: np.random.Generator):
        self.experiences: Deque[Experience] = collections.deque(maxlen=capacity)
        self.rng = rng

    def add(self, experience: Experience) -> None:
        self.experiences.append(experience)

    def sample(self, batch_size: int) -> List[Experience]:
        idx = self.rng.choice(len(self.experiences), size=batch_size, replace=False)
        return [self.experiences[i] for i in idx]

    def __len__(self) -> int:
        return len(self.experiences)


class ExplorationPolicy:
    """Decaying epsilon-greedy.

    schedule 'report':  eps = max(eps_min, eps_max - steps * decr)          (report F.3, Algorithm 1 line 5)
    schedule 'authors': eps = max(eps_min, eps_max + rss*decr - steps*decr)  capped at 1
                        (authors' code adds anneal_rate * replay_start_size to max_explore)
    Rule (report Annexe 1): explore (uniform random valid action) with probability eps,
    otherwise exploit (valid action with the MINIMUM Q-value, the reward being a cost).
    """

    def __init__(self, eps_max: float = 1.0, decr: float = 1 / 400, eps_min: float = 0.05,
                 schedule: str = "report", rss: int = 400):
        if schedule not in ("report", "authors"):
            raise ValueError(schedule)
        self.eps_max, self.decr, self.eps_min, self.schedule, self.rss = eps_max, decr, eps_min, schedule, rss

    def epsilon(self, steps: int) -> float:
        start = self.eps_max + (self.rss * self.decr if self.schedule == "authors" else 0.0)
        return float(min(1.0, max(self.eps_min, start - steps * self.decr)))

    @staticmethod
    def greedy(q_values: Sequence[float], valid: Sequence[bool]) -> int:
        q = np.where(np.asarray(valid, dtype=bool), np.asarray(q_values, dtype=np.float64), np.inf)
        return int(np.argmin(q))

    def choose(self, q_values: Sequence[float], valid: Sequence[bool], eps: float,
               rng: np.random.Generator) -> Tuple[int, bool]:
        """Return (action, explored)."""
        if rng.random() < eps:
            choices = np.flatnonzero(np.asarray(valid, dtype=bool))
            return int(rng.choice(choices)), True
        return self.greedy(q_values, valid), False
