# The `sim` backend model

The simulator stands in for the Topology Module (Mininet + OVS) and for the two Ryu
applications. It lets the Processing Module, the agents, the baselines and the
dashboard run without root, and it gives a fallback for the demo. **Every result
it produces is labelled SIMULATED** (`backend: "sim"` in every repository document,
`run.label: SIMULATED` in the resolved configuration) and is never mixed with
Mininet results.

Code: `drsir/topology/sim.py` (data plane), `drsir/topology/sim_backend.py` (control plane).

## Data plane, per interval of length dt (= t_mon)

1. **Offered load.** Flow (s, d) offers `demand × m` Mbps. `m` is lognormal with
   mean 1 and coefficient of variation `sim.burst_cv` (default 0.3). It is drawn
   independently per flow and per interval, as a stand-in for the burstiness of
   unpaced UDP (the paper reports a coefficient of variation of 6 to 10 at 1 ms
   time scale; ours acts at the 10 s scale only).
2. **Forwarding.** A flow follows its installed path. With no rule, or with a path
   crossing a failed link, it is dropped at the last reachable switch (black hole).
3. **Drop-tail fluid model.** On directed link e (capacity C_e, arriving rate A_e),
   every flow keeps the fraction `min(1, C_e / A_e)`. Arrivals depend on upstream
   drops, so the computation is iterated to a fixed point (monotone, converges in
   a few iterations).
4. **Delay.** `rho = A_e / C_e`, packet time `s = 8 · packet_bytes / C_e`.
   - rho < 1: `q = s · rho / (1 − rho)` (M/M/1 waiting time), capped at `queue_pkts · s`
   - rho ≥ 1: `q = queue_pkts · s` (full buffer)

   Link delay = configured propagation delay + q.
5. **Counters.** The transmitting port counts the **offered** bytes and the
   receiving port counts the **carried** bytes. Losses are therefore modelled as
   happening on the link, so the report's formula `(btx − brx)/btx` observes them.
   This is a modelling choice. On Mininet, queue drops happen before the transmit
   counter, which is checked in Phase 4.

## Control plane

- **Echo RTT** per switch = `2c + N(0, σ)`. **LLDP time** c → si → sj → c =
  `2c + d(si, sj) + N(0, σ)`, with `c = sim.controller_delay_ms` and
  `σ = sim.measurement_noise_ms`. The Processing Module recovers d(si, sj) with the
  report's formula, so the noise and the clamping of negative values are exercised.
- **Statistics**: cumulative counters per (switch, port) with a timestamp per
  switch, exactly like `OFPPortStatsReply`; a port facing a failed link does not answer.
- **t_chad** is modelled as the time to the next tick of the periodic topology check.
  **t_inst** is the wall-clock time of applying the routes to the model. Both are
  marked `simulated_timing: true`.

## Known limits

- No packet-level dynamics: queues are steady-state, with no transient build-up
  between intervals and no TCP (the paper uses UDP only, so this matters little).
- Burstiness exists only at the interval scale.
- Proportional dropping is fair across flows. Real drop-tail is not exactly fair.
