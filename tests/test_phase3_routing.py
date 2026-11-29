"""Phase 3: DQN agent components and Algorithm 1."""
import numpy as np
import pytest
import torch

from drsir.config import load_config
from drsir.routing.agent import DQNAgent
from drsir.routing.components import ExplorationPolicy, QNetwork, ReplayMemory
from drsir.routing.environment import Environment, zigzag_order
from drsir.routing.routing_module import RoutingModule


def path_state(pairs):
    """pairs: {(s,d): [(path, bwa, delay, loss), ...]}"""
    return {"k": 4, "seq": 1, "cycle_id": 1, "pairs": {
        "%d-%d" % p: {"paths": [x[0] for x in v], "bwa": [x[1] for x in v], "delay": [x[2] for x in v],
                      "loss": [x[3] for x in v]} for p, v in pairs.items()}}


def cfg_with(**over):
    items = ["processing.k=4"] + ["%s=%s" % (k.replace("__", "."), v) for k, v in over.items()]
    return load_config(overrides=items)


def small_ps():
    """3 nodes, 6 pairs; pair (1,2) has only 2 paths (actions 2,3 invalid)."""
    pairs = {}
    for s in (1, 2, 3):
        for d in (1, 2, 3):
            if s == d:
                continue
            other = 6 - s - d
            pairs[(s, d)] = [([s, d], 10.0, 1.0, 0.0), ([s, other, d], 5.0, 2.0, 0.1),
                             ([s, other, d], 2.0, 3.0, 0.2), ([s, other, d], 8.0, 0.5, 0.05)]
    pairs[(1, 2)] = pairs[(1, 2)][:2]
    return path_state(pairs)


# ----------------------------------------------------------------------------- exploration
def test_epsilon_schedule_report():
    p = ExplorationPolicy(1.0, 1 / 400, 0.05, "report", 400)
    assert p.epsilon(0) == 1.0
    assert p.epsilon(200) == pytest.approx(0.5)
    assert p.epsilon(380) == pytest.approx(0.05)
    assert p.epsilon(400) == 0.05 and p.epsilon(10_000) == 0.05   # floor, never 0


def test_epsilon_schedule_authors_starts_decaying_at_rss():
    p = ExplorationPolicy(1.0, 1 / 400, 0.05, "authors", 400)
    assert p.epsilon(0) == 1.0 and p.epsilon(400) == 1.0
    assert p.epsilon(600) == pytest.approx(0.5)
    assert p.epsilon(5000) == 0.05


def test_greedy_takes_minimum_and_respects_mask():
    valid = [True, True, False, False]
    assert ExplorationPolicy.greedy([3.0, 1.0, -5.0, 0.0], valid) == 1   # -5 is invalid
    rng = np.random.default_rng(0)
    p = ExplorationPolicy()
    picks = {p.choose([0, 0, 0, 0], valid, eps=1.0, rng=rng)[0] for _ in range(500)}
    assert picks == {0, 1}                                                 # exploration only among valid
    a, explored = p.choose([3.0, 1.0, -5.0, 0.0], valid, eps=0.0, rng=rng)
    assert (a, explored) == (1, False)


def test_exploration_probability_is_epsilon():
    rng = np.random.default_rng(1)
    p = ExplorationPolicy()
    n = 20_000
    frac = sum(p.choose([0, 1, 2, 3], [True] * 4, eps=0.3, rng=rng)[1] for _ in range(n)) / n
    assert frac == pytest.approx(0.3, abs=0.015)


# ----------------------------------------------------------------------------- replay memory
def test_replay_memory_capacity_and_sampling():
    m = ReplayMemory(5, np.random.default_rng(0))
    for i in range(8):
        m.add((i, 0, float(i), i + 1))
    assert len(m) == 5 and [e[0] for e in m.experiences] == [3, 4, 5, 6, 7]   # FIFO
    batch = m.sample(5)
    assert sorted(e[0] for e in batch) == [3, 4, 5, 6, 7]                     # without replacement
    with pytest.raises(ValueError):
        m.sample(6)


# ----------------------------------------------------------------------------- network
def test_qnetwork_shape_init_and_copy():
    torch.manual_seed(0)
    net = QNetwork(1, 20, hidden_layers=1, neurons=50)
    assert net.predict(torch.zeros(3, 1)).shape == (3, 20)
    linears = [m for m in net.net if isinstance(m, torch.nn.Linear)]
    assert [tuple(l.weight.shape) for l in linears] == [(50, 1), (20, 50)]
    bound = (6 / (1 + 50)) ** 0.5                                           # Glorot uniform limit
    assert linears[0].weight.abs().max() <= bound and torch.all(linears[0].bias == 0)
    other = QNetwork(1, 20)
    other.copy_weights(net)
    x = torch.rand(4, 1)
    assert torch.equal(other.predict(x), net.predict(x))
    deep = QNetwork(1, 20, hidden_layers=4, neurons=150)
    assert sum(isinstance(m, torch.nn.Linear) for m in deep.net) == 5


def test_train_batch_moves_q_toward_target():
    torch.manual_seed(0)
    net = QNetwork(1, 4, lr=0.05)
    s, a, y = torch.tensor([[0.5]]), torch.tensor([2]), torch.tensor([10.0])
    before = float(net.predict(s)[0, 2])
    for _ in range(200):
        net.train_batch(s, a, y)
    assert abs(float(net.predict(s)[0, 2]) - 10.0) < abs(before - 10.0) * 0.05


# ----------------------------------------------------------------------------- environment
def test_zigzag_matches_authors_sequence():
    assert zigzag_order(7) == [0, 2, 1, 4, 3, 6, 5]
    assert zigzag_order(6) == [0, 2, 1, 4, 3, 5]
    assert sorted(zigzag_order(506)) == list(range(506))


def test_environment_states_actions_and_mask():
    env = Environment(small_ps(), cfg_with(), np.random.default_rng(0))
    assert env.n_states == 6 and env.states[0] == (1, 2)                     # permutations order
    assert env.valid[0].tolist() == [True, True, False, False]
    assert env.valid[1:].all()
    with pytest.raises(ValueError):
        env.reward(0, 3)


def test_reward_authors_form_hand_computed():
    """Pair (1,3): bwa [10,5,2,8], d [1,2,3,0.5], l [0,0.1,0.2,0.05].
    1/bwa = [0.1, 0.2, 0.5, 0.125] -> n = [0, 25, 100, 6.25]
    d -> n = [20, 60, 100, 0]; l -> n = [0, 50, 100, 25]; R = 1 + sum."""
    env = Environment(small_ps(), cfg_with(), np.random.default_rng(0))
    i = env.index[(1, 3)]
    assert env.rewards[i].tolist() == pytest.approx([21.0, 136.0, 301.0, 32.25])


def test_reward_report_form_hand_computed():
    """bwa [10,5,2,8] -> n to [0.1,1] = [1, 0.4375, 0.1, 0.775]; inverse = [1, 2.2857, 10, 1.2903]
    d -> [0.2, 0.6, 1, 0]; l -> [0, 0.5, 1, 0.25]"""
    env = Environment(small_ps(), cfg_with(reward__form="report"), np.random.default_rng(0))
    i = env.index[(1, 3)]
    expected = [1 + 0.2 + 0, 1 / 0.4375 + 0.6 + 0.5, 10 + 1 + 1, 1 / 0.775 + 0 + 0.25]
    assert env.rewards[i].tolist() == pytest.approx(expected)


def test_reward_betas_and_global_scope():
    env = Environment(small_ps(), cfg_with(reward__betas="[0,1,0]"), np.random.default_rng(0))
    assert env.rewards[env.index[(1, 3)]].tolist() == pytest.approx([21.0, 61.0, 101.0, 1.0])
    g = Environment(small_ps(), cfg_with(reward__norm_scope="global"), np.random.default_rng(0))
    assert np.nanmin(g.rewards) >= 1.0 and np.nanmax(g.rewards) <= 301.0


def test_state_encodings():
    for enc, size in (("scalar", 1), ("scalar_raw", 1), ("onehot", 6)):
        env = Environment(small_ps(), cfg_with(dqn__state_encoding=enc), np.random.default_rng(0))
        x = env.encode(np.array([0, 5]))
        assert x.shape == (2, size) and env.input_size == size
    env = Environment(small_ps(), cfg_with(), np.random.default_rng(0))
    assert env.encode(np.array([0, 5])).ravel().tolist() == [0.0, 5.0]      # default: raw index (authors)
    env = Environment(small_ps(), cfg_with(dqn__state_encoding="scalar"), np.random.default_rng(0))
    assert env.encode(np.array([0, 5])).ravel().tolist() == [0.0, 1.0]      # campaign v1: scaled to [0,1]


def test_episode_has_m_steps_and_zigzag_successor():
    env = Environment(small_ps(), cfg_with(dqn__steps_per_episode=3), np.random.default_rng(0))
    s = env.random_state()
    seq, done = [], False
    while not done:
        _, nxt, done = env.step(s, 0 if not env.valid[s, 1] else 1)
        seq.append((s, nxt))
        s = nxt
    assert len(seq) == 3
    order = zigzag_order(6)
    assert all(order[(order.index(a) + 1) % 6] == b for a, b in seq)


# ----------------------------------------------------------------------------- agent
def test_target_uses_min_over_valid_actions_of_target_network():
    env = Environment(small_ps(), cfg_with(), np.random.default_rng(0))
    agent = DQNAgent(env, cfg_with()["dqn"], np.random.default_rng(0))
    fake = torch.tensor([[5.0, 7.0, -100.0, -100.0],        # state 0: actions 2,3 invalid
                         [4.0, 3.0, 9.0, 8.0]])
    agent.target.predict = lambda x: fake[: x.shape[0]]
    t = agent.targets(torch.tensor([1.0, 2.0]), np.array([0, 1]))
    assert t.tolist() == pytest.approx([1.0 + 0.1 * 5.0, 2.0 + 0.1 * 3.0])  # gamma = 0.1, MIN not max


def test_best_paths_are_valid_even_if_invalid_q_is_lowest():
    env = Environment(small_ps(), cfg_with(), np.random.default_rng(0))
    agent = DQNAgent(env, cfg_with()["dqn"], np.random.default_rng(0))
    with torch.no_grad():
        agent.online.net[-1].bias[:] = torch.tensor([0.0, 0.0, -1e6, -1e6])
    best = agent.best_paths()
    assert best[0] in (0, 1)
    assert all(env.valid[i, a] for i, a in enumerate(best))


def test_algorithm1_counts_steps_training_and_target_sync(monkeypatch):
    cfg = cfg_with(dqn__rss=30, dqn__tup=10, dqn__steps_per_episode=10, dqn__batch_size=5)
    syncs = []
    monkeypatch.setattr(DQNAgent, "sync_target", lambda self: syncs.append(self.steps))
    routes, info = RoutingModule(cfg, episodes=6, seed=0).run_algorithm1(small_ps())
    assert info["steps"] == 60
    losses = [ep["loss"] for ep in info["training"]]
    assert losses[:3] == [None, None, None] and all(l is not None for l in losses[3:])   # training after rss
    assert syncs == [40, 50, 60]                                     # only when steps > rss
    assert set(routes) == {(s, d) for s in (1, 2, 3) for d in (1, 2, 3) if s != d}
    assert all(p[0] == s and p[-1] == d for (s, d), p in routes.items())


def test_dqn_learns_optimal_paths_on_small_problem():
    """Correctness check of the whole learner: with one-hot states the agent must find the
    cheapest path of (almost) every pair. The optimum is known exactly: the next state does
    not depend on the action, so the best action is argmin of the immediate cost."""
    cfg = cfg_with(dqn__state_encoding="onehot")
    ps = small_ps()
    routes, info = RoutingModule(cfg, episodes=120, seed=3).run_algorithm1(ps)
    env = Environment(ps, cfg, np.random.default_rng(0))
    best = np.nanargmin(np.where(env.valid, env.rewards, np.nan), axis=1)
    chosen = [info["q_values"]["%d-%d" % s]["chosen"] for s in env.states]
    assert (np.array(chosen) == best).mean() == 1.0
    early = np.mean([e["reward"] for e in info["training"][:10]])
    late = np.mean([e["reward"] for e in info["training"][-20:]])
    assert late < early                                              # reward (a cost) decreases


def test_warm_start_reuses_online_network():
    cfg = cfg_with(dqn__warm_start="true")
    cache = {}
    RoutingModule(cfg, cache, episodes=2, seed=0).run_algorithm1(small_ps())
    first = cache["drsir_online"]
    _, info = RoutingModule(cfg, cache, episodes=2, seed=1).run_algorithm1(small_ps())
    assert info["warm_start"] is True and cache["drsir_online"] is first


# ----------------------------------------------------------------------------- RSIR baseline
def test_rsir_finds_optimum_and_uses_min_not_argmin():
    from drsir.baselines.rsir import RSIRRouting

    cfg = cfg_with()
    ps = small_ps()
    routes, info = RSIRRouting(cfg, episodes=300, seed=0).run(ps)
    env = Environment(ps, cfg, np.random.default_rng(0))
    best = np.nanargmin(np.where(env.valid, env.rewards, np.nan), axis=1)
    chosen = [info["q_values"]["%d-%d" % s]["chosen"] for s in env.states]
    assert chosen == best.tolist()                          # tabular: exact optimum on a small problem
    # with gamma=0.1 and a constant successor chain, Q converges near R + 0.1 * min Q(s'):
    q = np.array([[x if x is not None else np.inf for x in info["q_values"]["%d-%d" % s]["q"]] for s in env.states])
    i = env.index[(1, 3)]
    assert q[i, best[i]] == pytest.approx(env.rewards[i, best[i]] + 0.1 * np.min(q[env.next_state(i)]), rel=0.05)
    assert all(env.valid[i, a] for i, a in enumerate(chosen))


def test_rsir_episode_defaults():
    from drsir.config import episodes_for

    assert episodes_for({"episodes": "auto"}, 23, 800, 2500) == 800
    assert episodes_for({"episodes": "auto"}, 48, 800, 2500) == 2500
