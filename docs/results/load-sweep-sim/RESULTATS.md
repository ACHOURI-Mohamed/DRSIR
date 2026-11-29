# Balayage de charge - **SIMULÉ**

> **Résultats simulés** (modèle fluide, `docs/sim_model.md`). Ils ne remplacent pas l'émulation Mininet et ne sont pas mélangés avec elle.

Généré par `uv run python -m drsir.experiments.load_sweep report` à partir de `runs/load-sweep-sim/units`. Matrice de l'heure de pointe (heure dont le lien le plus chargé en routage par nombre de sauts est le plus chargé de la journée), jouée à 0,5×, 1×, 1,5× et 2× le niveau de calibrage `peak_hops` (à 1×, ce lien est exactement à 100 % de sa capacité en routage par sauts). 2 cycles de préchauffage, 10 cycles mesurés. Algorithmes à apprentissage : 3 graines (moyenne ± écart type entre graines) ; Dijkstra : 1 graine.

Colonnes : perte e2e et délai e2e = vérité du modèle (débit livré / offert sur tous les flux, un flux sans débit livré compte pour 100 %) ; perte des liens = vue du contrôleur (métrique de l'article) ; stretch et routes changées comme dans les campagnes.

Heure de pointe : GÉANT **TM-09** (et non TM-11, l'heure au plus fort volume total utilisée comme « pointe » dans les campagnes : à TM-09 le lien le plus chargé l'est davantage) ; BA-48 **TM-10**, heure absente de la campagne standard Mininet (TM-00, 05, 09, 11, 16, 20). Les unités tournent en parallèle (6 processus) : routes et métriques sont identiques à une exécution séquentielle (unités indépendantes et graines fixées), seuls les temps de calcul mesurés (t_lear) sont gonflés ; ils ne sont pas utilisés ici.

Figures : `fig_e2e_loss.png`, `fig_e2e_delay_ms.png`, `fig_mean_stretch.png`, `fig_n_changed_mean.png`.

## GÉANT 23 nœuds, TM-09

### Charge 0.5× (trafic offert 63.3 Mbit/s)

| Algorithme | Perte e2e (%) | Délai e2e (ms) | Délai e2e moyen des flux (ms) | Stretch | Perte des liens (%) | Routes changées (sur 506) |
|---|---|---|---|---|---|---|
| DRSIR | 3.15 ± 0.50 | 265.67 ± 97.85 | 671.38 ± 270.08 | 2.007 ± 0.269 | 0.68 ± 0.19 | 489 ± 30 |
| DRSIR one-hot* | 0.39 ± 0.50 | 32.02 ± 29.08 | 24.00 ± 26.11 | 1.700 ± 0.032 | 0.08 ± 0.09 | 441 ± 25 |
| RSIR | 0.00 ± 0.00 | 0.24 ± 0.01 | 0.47 ± 0.01 | 1.678 ± 0.022 | 0.00 ± 0.00 | 452 ± 4 |
| Dijkstra_delay | 2.41 | 57.39 | 387.19 | 1.714 | 0.20 | 458 |
| Dijkstra_loss | 0.00 | 0.29 | 0.63 | 1.000 | 0.00 | 0 |
| Dijkstra_bw | 0.00 | 0.10 | 0.34 | 1.067 | 0.00 | 160 |
| Dijkstra_comp | 0.00 | 0.09 | 0.21 | 1.011 | 0.00 | 122 |
| DRSIR one-hot + chaud* | 0.05 ± 0.07 | 12.87 ± 10.90 | 27.14 ± 23.26 | 2.091 ± 0.038 | 0.02 ± 0.03 | 390 ± 4 |

### Charge 1× (trafic offert 126.6 Mbit/s)

| Algorithme | Perte e2e (%) | Délai e2e (ms) | Délai e2e moyen des flux (ms) | Stretch | Perte des liens (%) | Routes changées (sur 506) |
|---|---|---|---|---|---|---|
| DRSIR | 3.84 ± 1.79 | 237.67 ± 74.25 | 924.39 ± 335.53 | 2.065 ± 0.074 | 1.15 ± 0.55 | 504 ± 3 |
| DRSIR one-hot* | 0.52 ± 0.13 | 78.56 ± 13.93 | 231.38 ± 41.33 | 1.858 ± 0.012 | 0.30 ± 0.08 | 447 ± 10 |
| RSIR | 0.00 ± 0.01 | 4.13 ± 5.36 | 18.82 ± 28.47 | 1.750 ± 0.033 | 0.00 ± 0.01 | 461 ± 7 |
| Dijkstra_delay | 6.71 | 155.91 | 541.99 | 1.779 | 0.50 | 464 |
| Dijkstra_loss | 0.06 | 32.98 | 81.35 | 1.006 | 0.05 | 11 |
| Dijkstra_bw | 0.00 | 0.47 | 1.28 | 1.087 | 0.00 | 208 |
| Dijkstra_comp | 0.00 | 9.87 | 39.32 | 1.058 | 0.00 | 152 |
| DRSIR one-hot + chaud* | 0.12 ± 0.20 | 10.20 ± 16.35 | 28.14 ± 45.91 | 2.171 ± 0.017 | 0.04 ± 0.07 | 397 ± 5 |

### Charge 1.5× (trafic offert 189.9 Mbit/s)

| Algorithme | Perte e2e (%) | Délai e2e (ms) | Délai e2e moyen des flux (ms) | Stretch | Perte des liens (%) | Routes changées (sur 506) |
|---|---|---|---|---|---|---|
| DRSIR | 4.48 ± 2.04 | 196.64 ± 64.15 | 963.99 ± 313.43 | 1.883 ± 0.167 | 1.57 ± 0.58 | 409 ± 47 |
| DRSIR one-hot* | 2.10 ± 0.73 | 150.32 ± 23.75 | 546.22 ± 85.04 | 1.857 ± 0.052 | 0.73 ± 0.15 | 447 ± 9 |
| RSIR | 2.62 ± 0.95 | 149.94 ± 33.76 | 534.92 ± 159.42 | 1.937 ± 0.056 | 0.53 ± 0.12 | 475 ± 6 |
| Dijkstra_delay | 14.69 | 272.84 | 968.24 | 1.721 | 1.33 | 464 |
| Dijkstra_loss | 1.40 | 118.69 | 449.86 | 1.033 | 0.53 | 73 |
| Dijkstra_bw | 1.00 | 84.90 | 255.10 | 1.095 | 0.14 | 218 |
| Dijkstra_comp | 1.20 | 103.20 | 269.49 | 1.532 | 0.17 | 444 |
| DRSIR one-hot + chaud* | 1.99 ± 0.95 | 127.59 ± 60.60 | 511.55 ± 325.14 | 2.296 ± 0.036 | 0.68 ± 0.46 | 407 ± 10 |

### Charge 2× (trafic offert 253.3 Mbit/s)

| Algorithme | Perte e2e (%) | Délai e2e (ms) | Délai e2e moyen des flux (ms) | Stretch | Perte des liens (%) | Routes changées (sur 506) |
|---|---|---|---|---|---|---|
| DRSIR | 8.15 ± 0.52 | 264.33 ± 22.16 | 1286.78 ± 210.81 | 1.953 ± 0.197 | 2.40 ± 0.27 | 499 ± 10 |
| DRSIR one-hot* | 7.99 ± 2.55 | 227.75 ± 43.73 | 1007.30 ± 232.73 | 1.912 ± 0.087 | 1.80 ± 0.44 | 463 ± 12 |
| RSIR | 8.21 ± 0.61 | 229.92 ± 11.54 | 739.36 ± 137.09 | 1.898 ± 0.033 | 1.43 ± 0.09 | 477 ± 2 |
| Dijkstra_delay | 23.87 | 333.48 | 1117.46 | 1.708 | 2.39 | 469 |
| Dijkstra_loss | 7.12 | 181.91 | 526.90 | 1.056 | 1.29 | 120 |
| Dijkstra_bw | 4.33 | 110.03 | 412.59 | 1.107 | 0.75 | 246 |
| Dijkstra_comp | 10.53 | 210.15 | 490.02 | 1.622 | 1.00 | 464 |
| DRSIR one-hot + chaud* | 5.87 ± 0.78 | 209.46 ± 44.37 | 807.28 ± 116.31 | 2.334 ± 0.033 | 1.44 ± 0.28 | 397 ± 3 |

## BA 48 nœuds, TM-10

### Charge 0.5× (trafic offert 72.5 Mbit/s)

| Algorithme | Perte e2e (%) | Délai e2e (ms) | Délai e2e moyen des flux (ms) | Stretch | Perte des liens (%) | Routes changées (sur 2256) |
|---|---|---|---|---|---|---|
| DRSIR | 0.00 ± 0.00 | 2.61 ± 1.10 | 2.47 ± 1.04 | 1.532 ± 0.081 | 0.00 ± 0.00 | 2128 ± 212 |
| DRSIR one-hot* | 0.00 ± 0.00 | 0.94 ± 0.08 | 0.84 ± 0.07 | 1.240 ± 0.032 | 0.00 ± 0.00 | 1574 ± 47 |
| RSIR | 0.58 ± 0.83 | 39.15 ± 31.19 | 45.01 ± 41.59 | 1.541 ± 0.032 | 0.02 ± 0.02 | 2203 ± 16 |
| Dijkstra_delay | 26.46 | 917.69 | 1449.68 | 2.030 | 0.59 | 2247 |
| Dijkstra_loss | 0.00 | 0.80 | 0.68 | 1.000 | 0.00 | 0 |
| Dijkstra_bw | 0.00 | 0.56 | 0.48 | 1.000 | 0.00 | 616 |
| Dijkstra_comp | 0.00 | 1.14 | 0.98 | 1.076 | 0.00 | 1387 |
| DRSIR one-hot + chaud* | 0.00 ± 0.00 | 0.74 ± 0.02 | 0.66 ± 0.01 | 1.220 ± 0.008 | 0.00 ± 0.00 | 1148 ± 144 |

### Charge 1× (trafic offert 145.0 Mbit/s)

| Algorithme | Perte e2e (%) | Délai e2e (ms) | Délai e2e moyen des flux (ms) | Stretch | Perte des liens (%) | Routes changées (sur 2256) |
|---|---|---|---|---|---|---|
| DRSIR | 5.98 ± 1.22 | 280.20 ± 50.78 | 345.99 ± 55.13 | 1.633 ± 0.082 | 0.34 ± 0.06 | 2102 ± 104 |
| DRSIR one-hot* | 2.49 ± 1.79 | 135.45 ± 69.91 | 159.72 ± 84.62 | 1.615 ± 0.103 | 0.15 ± 0.10 | 1971 ± 132 |
| RSIR | 11.06 ± 2.81 | 569.70 ± 13.84 | 663.45 ± 36.68 | 1.512 ± 0.001 | 0.61 ± 0.11 | 2206 ± 12 |
| Dijkstra_delay | 46.50 | 1128.06 | 2264.02 | 1.879 | 1.87 | 2245 |
| Dijkstra_loss | 0.03 | 37.80 | 25.89 | 1.003 | 0.00 | 91 |
| Dijkstra_bw | 1.60 | 141.54 | 125.30 | 1.076 | 0.10 | 1408 |
| Dijkstra_comp | 43.85 | 1083.23 | 2183.22 | 1.858 | 1.82 | 2193 |
| DRSIR one-hot + chaud* | 0.02 ± 0.04 | 8.26 ± 10.55 | 8.21 ± 10.85 | 1.349 ± 0.074 | 0.00 ± 0.00 | 1015 ± 159 |

### Charge 1.5× (trafic offert 217.6 Mbit/s)

| Algorithme | Perte e2e (%) | Délai e2e (ms) | Délai e2e moyen des flux (ms) | Stretch | Perte des liens (%) | Routes changées (sur 2256) |
|---|---|---|---|---|---|---|
| DRSIR | 15.06 ± 0.96 | 545.49 ± 37.92 | 721.77 ± 28.99 | 1.593 ± 0.056 | 1.13 ± 0.03 | 2138 ± 104 |
| DRSIR one-hot* | 11.01 ± 0.73 | 405.74 ± 47.37 | 520.88 ± 61.77 | 1.506 ± 0.066 | 0.81 ± 0.04 | 2040 ± 146 |
| RSIR | 30.16 ± 0.77 | 1159.98 ± 13.86 | 1411.56 ± 32.24 | 1.512 ± 0.004 | 2.24 ± 0.05 | 2225 ± 2 |
| Dijkstra_delay | 60.25 | 1492.62 | 3014.47 | 1.939 | 3.47 | 2248 |
| Dijkstra_loss | 6.16 | 316.59 | 345.70 | 1.030 | 0.52 | 805 |
| Dijkstra_bw | 16.86 | 785.89 | 850.96 | 1.196 | 1.37 | 1867 |
| Dijkstra_comp | 60.34 | 1312.04 | 2927.73 | 1.926 | 3.42 | 2249 |
| DRSIR one-hot + chaud* | 1.87 ± 0.43 | 155.27 ± 24.41 | 162.80 ± 29.14 | 1.576 ± 0.020 | 0.17 ± 0.04 | 1027 ± 60 |

### Charge 2× (trafic offert 290.1 Mbit/s)

| Algorithme | Perte e2e (%) | Délai e2e (ms) | Délai e2e moyen des flux (ms) | Stretch | Perte des liens (%) | Routes changées (sur 2256) |
|---|---|---|---|---|---|---|
| DRSIR | 22.69 ± 1.47 | 754.79 ± 60.95 | 976.00 ± 94.79 | 1.514 ± 0.102 | 2.17 ± 0.17 | 1989 ± 151 |
| DRSIR one-hot* | 19.46 ± 2.01 | 696.10 ± 36.47 | 855.90 ± 42.38 | 1.451 ± 0.031 | 1.84 ± 0.13 | 2013 ± 81 |
| RSIR | 43.02 ± 0.63 | 1543.31 ± 6.76 | 1899.24 ± 10.85 | 1.518 ± 0.003 | 3.98 ± 0.14 | 2231 ± 3 |
| Dijkstra_delay | 68.78 | 1679.57 | 3582.71 | 1.973 | 5.10 | 2247 |
| Dijkstra_loss | 19.81 | 688.14 | 783.12 | 1.094 | 1.91 | 1331 |
| Dijkstra_bw | 35.62 | 1282.02 | 1510.34 | 1.269 | 3.31 | 2023 |
| Dijkstra_comp | 68.36 | 1711.08 | 3364.26 | 1.883 | 5.10 | 2249 |
| DRSIR one-hot + chaud* | 8.37 ± 0.54 | 591.74 ± 7.38 | 604.04 ± 5.31 | 1.597 ± 0.029 | 1.00 ± 0.04 | 1190 ± 43 |
