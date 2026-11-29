# Confirmation sur Mininet d'un point du balayage de charge

Backend **MININET** (1 graine) à côté du même point **SIMULÉ** (3 graines, `docs/results/load-sweep-sim`). Généré par `uv run python -m drsir.experiments.load_sweep mininet`. Perte e2e Mininet = 1 − reçus / émis (compteurs udpgen, tous les flux). 2 cycles de préchauffage, 10 mesurés.

## BA 48 nœuds, TM-10, charge 1.5×

| Algorithme | Backend | Perte e2e (%) | Délai e2e par paquet (ms) | Délai e2e moyen des flux (ms) | Stretch | Perte des liens (%) | Routes changées (sur 2256) |
|---|---|---|---|---|---|---|---|
| RSIR | MININET | 17.73 | 559.63 | 521.89 | 1.534 | 4.73 | 2087 |
| RSIR | SIMULÉ (3 graines) | 30.16 | 1159.98 | 1411.56 | 1.512 | 2.24 | 2225 |
| Dijkstra_loss | MININET | 21.78 | 623.35 | 595.19 | 1.381 | 7.08 | 2033 |
| Dijkstra_loss | SIMULÉ (1 graine) | 6.16 | 316.59 | 345.70 | 1.030 | 0.52 | 805 |
| Dijkstra_bw | MININET | 0.81 | 41.71 | 30.26 | 1.025 | 1.33 | 838 |
| Dijkstra_bw | SIMULÉ (1 graine) | 16.86 | 785.89 | 850.96 | 1.196 | 1.37 | 1867 |
| DRSIR one-hot + chaud* | MININET | 2.16 | 153.43 | 144.20 | 1.565 | 0.56 | 785 |
| DRSIR one-hot + chaud* | SIMULÉ (3 graines) | 1.87 | 155.27 | 162.80 | 1.576 | 0.17 | 1027 |

Lecture (29 novembre 2026) : les agents à apprentissage se comportent de la même façon sur les deux backends (one-hot + démarrage à chaud : 2,2 % contre 1,9 % ; RSIR mauvais dans les deux cas). Les Dijkstra réactifs à la charge, non : Dijkstra_bw perd 0,8 % sur Mininet contre 16,9 % simulé, Dijkstra_loss 21,8 % contre 6,2 %. Le simulateur ne suffit donc pas pour classer ces deux Dijkstra ; sur Mininet à ce point, Dijkstra_bw est le meilleur. Voir `docs/ecarts.md`, section 9.6.
