# Correspondance entre le rapport de conception et le code

Chaque section du rapport de conception (`livrables/rapport_conception.pdf`) est mise en face du code qui l'implémente et du test ou de la mesure qui
la vérifie.

| Section du rapport | Contenu | Implémentation | Vérification |
|---|---|---|---|
| C.2 (1) | Découvrir la topologie en tuples (commutateur, port, voisin, port du voisin) | `drsir/monitoring/ryu_monitor.py` (sondes LLDP horodatées, `current_links`) ; simulateur : `drsir/topology/sim_backend.py` | validation Phase 4 : 24/24 tuples sur debug8 |
| C.2 (2) | Collecter les statistiques toutes les t_mon | `DrsirMonitor._monitor_loop` (PortStats + FlowStats) | `docs/results/phase4_validation` (débit à 0,04 % près) |
| C.2 (3) | Détecter un changement de topologie | `port_status_handler`, `_chad_loop` (1 s), `_topology_changed` | t_chad mesuré = 0,02 s (`docs/results/phase5_closed_loop`) |
| C.2 (4) | Métriques de chemin (bande passante, délai, perte) | `drsir/processing/path_state.py` | `tests/test_phase2_processing.py` |
| C.2 (5) | Chemin optimal parmi k = 20 par un agent DQN | `drsir/routing/` | `tests/test_phase3_routing.py` |
| C.2 (6) | Installation proactive | `drsir/installation/ryu_install.py` | dump-flows (validation Phase 4) |
| C.3 | Exigences non fonctionnelles (t_mon, temps de réaction, ressources) | `config/default.yaml` ; `ResourceSampler` (`experiments/campaign.py`) | campagnes : `reactions.csv`, `resources.csv` |
| C.4.3 | Ryu, OpenFlow 1.3 | `OFP_VERSIONS = [OFP_VERSION 1.3]` ; OVS `protocols=OpenFlow13`, `fail-mode=secure` (`topology/mininet_net.py`) | validation Phase 4 |
| D.1 / D.2 | 5 modules, 3 dépôts, plans SDN | Topology : `topology/` · Monitoring : `monitoring/` · Processing : `processing/` · Routing : `routing/` · Installation : `installation/` · dépôts : `repositories/store.py` | — |
| D.3 | Flux en 5 étapes toutes les 10 s | 1 `DrsirMonitor._write` → 2-3 `knowledge/daemon.py` + `knowledge/service.py` → 4-5 `DrsirInstaller._poll_loop` | `experiments/closed_loop.py` |
| D.4 | Déploiement (processus, stockage CSV/JSON) | processus séparés lancés par `drsir/launcher.py` ; dépôts JSON + CSV atomiques | `tests/test_phase1_skeleton.py` (écritures atomiques) |
| E.1.1 | Network Discovery | `DrsirMonitor._send_lldp`, `packet_in_handler` | validation Phase 4 |
| E.1.2 | Network Statistics | `port_stats_handler`, `flow_stats_handler` | validation Phase 4 |
| E.1.3 | Network Data Repository | `monitoring/netdata.py` (format), `Repositories.write_network_data` (`network_data.json` + `topology.csv`) | tests Phase 1 |
| E.2.1 | bwu, bwa, perte, délai LLDP/echo | `PathStateProcessor.link_metrics`, `_rates`, `offered_bytes` | tests Phase 2 (valeurs calculées à la main) ; écarts M1, M5, M6 |
| E.2.2 | Agrégation : min, somme, 1 − ∏(1 − l) | `PathStateProcessor.path_metrics` | `test_path_metrics_equations_2_3_4` |
| E.2.3 | Min-Max et récompense | `PathStateProcessor.normalize`, `Environment._build_rewards` | `test_reward_authors_form_hand_computed`, `test_reward_report_form_hand_computed` ; écart Q6 |
| E.2.4 | k plus courts chemins, Path-state Data Repository | `PathStateProcessor.all_k_paths`, `build` ; `path_state.json` + `path_state.csv` | `test_k_paths_match_authors_hop_lengths` |
| E.3.1 | États (paires), actions (k chemins), masque | `routing/environment.py` (`states`, `valid`, `encode`) | `test_environment_states_actions_and_mask` |
| E.3.2 | `RoutingModule` | `routing/routing_module.py` (`run_algorithm1`, `save_paths`) | `test_algorithm1_counts_steps_training_and_target_sync` |
| E.3.2 | `DQNAgent` | `routing/agent.py` (`select_action`, `store`, `train_step`, `targets`, `sync_target`, `best_paths`) | `test_target_uses_min_over_valid_actions_of_target_network` |
| E.3.2 | `Environment` | `routing/environment.py` (`random_state`, `step`, `reward`) | tests Phase 3 |
| E.3.2 | `QNetwork` | `routing/components.py` (`predict`, `train_batch`, `copy_weights`) | `test_qnetwork_shape_init_and_copy` |
| E.3.2 | `ReplayMemory` | `routing/components.py` (`add`, `sample`) | `test_replay_memory_capacity_and_sampling` |
| E.3.2 | `ExplorationPolicy` | `routing/components.py` (`epsilon`, `choose`) | `test_epsilon_schedule_report`, `test_greedy_takes_minimum_and_respects_mask` |
| E.3.2 | `PathStateProcessor` | `processing/path_state.py` | tests Phase 2 |
| E.3.3 | Réseaux Online/Target : 1 → 50 ReLU → k, Glorot, Adam, Q+ = R + γ min Q_target | `QNetwork`, `DQNAgent.targets` | tests Phase 3 |
| E.3.4 / Annexe 2 | Hyperparamètres | `config/default.yaml` (section `dqn`) | `test_config_defaults_match_report_annexe2` |
| E.4 | Installation proactive, t_inst | `DrsirInstaller.install` (mise à jour en ordre inverse avec barrières, suppression des règles obsolètes) | t_inst mesuré : `reactions.jsonl` |
| F.1 | Cycle périodique | `DrsirMonitor._monitor_loop` → `KnowledgeDaemon.step` → `DrsirInstaller._poll_loop` | `docs/results/phase5_closed_loop/knowledge_cycles.log` |
| F.2 | Changement de topologie : t_chad + t_lear + t_inst | `KnowledgeDaemon.poll_changes`, `step` (`reactions.jsonl`) | `docs/results/phase5_closed_loop` |
| F.3 / F.4 | Algorithme 1, pas d'apprentissage | `RoutingModule.run_algorithm1` (commentaires ligne par ligne) | `test_dqn_learns_optimal_paths_on_small_problem` |
| F.5 | Complexité, CPU et mémoire | `ResourceSampler` (campagnes, BA-48) | `resources.csv`, `fig6_resources.png` |
| F.6 | Plan de validation (métriques, topologies, trafic, approches) | `experiments/campaign.py`, `campaign_report.py`, `sweep.py` ; `baselines/` | `docs/results/` |
