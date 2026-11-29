# Investigation après la campagne standard v1

Analyse et conclusions : `docs/ecarts.md`, section 8. Tous les fichiers sont produits par
`uv run python -m drsir.experiments.investigate <commande>`.

| Fichier | Commande | Contenu |
|---|---|---|
| `traffic_calibration.txt` / `.csv` | `traffic` | trafic offert, capacité, utilisation moyenne / 90ᵉ centile / max des liens sous routage en nombre de sauts, par topologie et par heure, calibrage des auteurs et règle v2 |
| `dqn_mininet_geant23_TM-11.*`, `dqn_mininet_ba48_TM-11.*`, `dqn_sim_geant23_TM-11.*` | `dqn --snapshot …` | histogramme de l'indice choisi, dispersion des Q, surcoût par rapport à l'optimum, références « indice aléatoire » et « meilleur indice fixe » (10 graines par variante) |
| `simcheck_peak.*` | `simcheck` | boucle fermée **simulée** (TM-11) : DRSIR (3 variantes), indice aléatoire, chacun des 20 indices fixes, Dijkstra en sauts, RSIR |
| `churn_peak.*` | `churn --snapshot … --closed-loop` | routes changées : même instantané avec d'autres graines ou en démarrage à chaud ; boucle fermée simulée avec graine par cycle, graine fixe, démarrage à chaud |
| `mininet_ab_geant23_TM-11.*` | `mininet-ab` | Mininet, GÉANT TM-11 : attribution de la perte v1 et v2 ; graine par cycle, graine fixe, démarrage à chaud |
| `bias_v1.*` | `bias runs/campaign-standard-mininet` | perte vue du contrôleur et perte de bout en bout ; lien avec les routes changées ; effet du terme de perte sur le chemin optimal |
| `reaction_v1.*` | `reaction runs/campaign-standard-mininet` | t_chad, t_proc, t_lear, t_inst par topologie ; voie de détection ; pas d'entraînement |
| `e2e_check_blackhole.json`, `e2e_check_dijkstra_bw_*.json` | `e2e-check` | Mininet : un flux sans réception compte pour 100 % de perte (lien coupé sans reroutage) ; Dijkstra_bw revérifié avec les compteurs d'émission, avant et après la correction M8 (section 9.1) |
| `snapshots/` | — | `path_state.json` du dernier cycle DRSIR à TM-11 (Mininet, campagne v1), entrées des commandes `dqn`, `churn` et `bias` |

Les résultats simulés sont étiquetés **SIMULÉ** et ne sont jamais mélangés aux résultats Mininet.
