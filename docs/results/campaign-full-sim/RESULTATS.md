# Résultats de la campagne `full` (backend : **SIMULÉ**)

> **Résultats simulés** (modèle fluide, `docs/sim_model.md`). Ils ne remplacent pas l'émulation Mininet et ne doivent pas être mélangés avec elle.

Unités exécutées en parallèle (`--jobs`) : routes et métriques identiques à une exécution séquentielle (unités indépendantes, graines fixées) ; les temps de calcul mesurés (t_proc, t_lear) sont gonflés par la concurrence entre processus (environ ×2).

Généré automatiquement à partir des fichiers bruts `units/*.json` par `drsir.experiments.campaign_report`. Tableaux : `results.csv`, `reactions.csv`.

Métriques mesurées comme dans l'article (vue du contrôleur, moyennes sur les liens et sur les cycles mesurés). Colonne `e2e_*` : vérité terrain de bout en bout (récepteurs udpgen sur Mininet, modèle sur le simulateur).

## Barabási-Albert 48 nœuds (Fig. 5)

Matrices : TM-00, TM-01, TM-03, TM-05, TM-07, TM-09, TM-10, TM-11, TM-12, TM-14, TM-16, TM-18, TM-20, TM-22. Échelle `traffic.scale` = 0.1 (capacités et trafic multipliés ensemble). Trafic offert : 96.7 à 145.0 Mbit/s. Figure : `fig_ba48.png`.

Colonne « Routes changées » : nombre moyen de paires (sur 2256) dont le chemin change à chaque cycle.

### Les quatre métriques de l'article (vue du contrôleur)

Moyennes sur les liens orientés et sur les cycles mesurés, comme dans l'article : stretch = nombre de sauts du chemin choisi / nombre de sauts du plus court chemin (Dijkstra en sauts), moyenne sur les paires ; délai = délai moyen **des liens** (LLDP et écho, file d'attente comprise) ; perte = perte moyenne des liens ; débit = débit moyen **des liens** (octets transmis par port).

| Algorithme | Stretch | Délai moyen des liens (ms) | Perte moyenne des liens | Débit moyen des liens (Mbit/s) | t_lear (s) | Routes changées |
|---|---|---|---|---|---|---|
| DRSIR | 1.590 | 11.879 | 0.0014 | 2.502 | 1.038 | 2109 |
| DRSIR one-hot* | 1.502 | 5.581 | 0.0007 | 2.425 | 13.702 | 1908 |
| RSIR | 1.561 | 31.310 | 0.0043 | 2.442 | 0.964 | 2212 |
| Dijkstra_delay | 2.030 | 78.150 | 0.0166 | 2.341 | 0.005 | 2248 |
| Dijkstra_loss | 1.001 | 0.881 | 0.0000 | 1.760 | 0.005 | 16 |
| Dijkstra_bw | 1.043 | 5.062 | 0.0004 | 1.848 | 0.005 | 1141 |
| Dijkstra_comp | 1.479 | 39.740 | 0.0093 | 2.006 | 0.005 | 1596 |
| DRSIR one-hot + chaud* | 1.285 | 0.401 | 0.0000 | 2.190 | 16.335 | 1241 |

### Bout en bout (récepteurs)

Modèle fluide : offert et reçu par flux à chaque cycle mesuré ; un flux sans débit livré compte pour 100 % de perte. Pas de paquets : les colonnes de paquets sont vides. « Flux sans réception » : moyenne par cycle.

| Algorithme | Offert (Mbit/s) | Émis (Mbit/s) | Reçu (Mbit/s) | Paquets émis | Paquets reçus | Flux sans réception | Perte e2e (émis) | Perte e2e (séquences, v2) | Délai e2e par paquet (ms) | Délai e2e moyen des flux (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| DRSIR | 122.0 | 122.0 | 118.7 | — | — | 0.0 | 0.0251 | 0.0251 | 168.92 | 195.49 |
| DRSIR one-hot* | 122.0 | 122.0 | 120.4 | — | — | 0.0 | 0.0118 | 0.0118 | 73.87 | 87.92 |
| RSIR | 122.0 | 122.0 | 111.1 | — | — | 0.0 | 0.0870 | 0.0870 | 476.02 | 553.75 |
| Dijkstra_delay | 122.0 | 122.0 | 66.0 | — | — | 0.0 | 0.4545 | 0.4545 | 1460.02 | 2540.37 |
| Dijkstra_loss | 122.0 | 122.0 | 122.0 | — | — | 0.0 | 0.0001 | 0.0001 | 8.82 | 6.26 |
| Dijkstra_bw | 122.0 | 122.0 | 121.1 | — | — | 0.0 | 0.0064 | 0.0064 | 64.08 | 55.29 |
| Dijkstra_comp | 122.0 | 122.0 | 89.9 | — | — | 0.0 | 0.2373 | 0.2373 | 653.69 | 1233.82 |
| DRSIR one-hot + chaud* | 122.0 | 122.0 | 122.0 | — | — | 0.0 | 0.0000 | 0.0000 | 1.97 | 1.67 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | -1.9 | 9 |
| Stretch moyen | Dijkstra_delay | +21.7 | 23 |
| Stretch moyen | Dijkstra_loss | -58.9 | 7 |
| Stretch moyen | Dijkstra_bw | -52.4 | -1 (< 1 %) |
| Stretch moyen | Dijkstra_comp | -7.5 | 17 |
| Stretch moyen | DRSIR one-hot* | -5.9 | — |
| Stretch moyen | DRSIR one-hot + chaud* | -23.7 | — |
| Délai moyen des liens | RSIR | +62.1 | 24 |
| Délai moyen des liens | Dijkstra_delay | +84.8 | 57 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×13 plus haut | 36 |
| Délai moyen des liens | Dijkstra_bw | -134.7 | 33 |
| Délai moyen des liens | Dijkstra_comp | +70.1 | 54 |
| Délai moyen des liens | DRSIR one-hot* | -112.9 | — |
| Délai moyen des liens | DRSIR one-hot + chaud* | DRSIR ×30 plus haut | — |
| Taux de perte moyen | RSIR | +68.2 | 10 |
| Taux de perte moyen | Dijkstra_delay | +91.8 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_loss | DRSIR ×161 plus haut | 36 (groupe) |
| Taux de perte moyen | Dijkstra_bw | -227.2 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_comp | +85.2 | 36 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | -110.0 | — |
| Taux de perte moyen | DRSIR one-hot + chaud* | DRSIR ×5034 plus haut | — |
| Débit moyen des liens | RSIR | -2.5 | au plus 13 |
| Débit moyen des liens | Dijkstra_delay | -6.9 | au plus 36 |
| Débit moyen des liens | Dijkstra_loss | -42.2 | au plus 34 |
| Débit moyen des liens | Dijkstra_bw | -35.4 | au plus 25 |
| Débit moyen des liens | Dijkstra_comp | -24.8 | au plus 40 |
| Débit moyen des liens | DRSIR one-hot* | -3.2 | — |
| Débit moyen des liens | DRSIR one-hot + chaud* | -14.3 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 24 % plus bas ; nous : +62.1 % (11.879 ms contre 31.310 ms, même sens que l'article).

## GÉANT 23 nœuds (Fig. 4)

Matrices : TM-00, TM-01, TM-03, TM-05, TM-07, TM-08, TM-09, TM-10, TM-11, TM-12, TM-13, TM-15, TM-17, TM-19, TM-21, TM-23. Échelle `traffic.scale` = 1.0 (capacités et trafic multipliés ensemble). Trafic offert : 65.8 à 126.9 Mbit/s. Figure : `fig_geant23.png`.

Colonne « Routes changées » : nombre moyen de paires (sur 506) dont le chemin change à chaque cycle.

### Les quatre métriques de l'article (vue du contrôleur)

Moyennes sur les liens orientés et sur les cycles mesurés, comme dans l'article : stretch = nombre de sauts du chemin choisi / nombre de sauts du plus court chemin (Dijkstra en sauts), moyenne sur les paires ; délai = délai moyen **des liens** (LLDP et écho, file d'attente comprise) ; perte = perte moyenne des liens ; débit = débit moyen **des liens** (octets transmis par port).

| Algorithme | Stretch | Délai moyen des liens (ms) | Perte moyenne des liens | Débit moyen des liens (Mbit/s) | t_lear (s) | Routes changées |
|---|---|---|---|---|---|---|
| DRSIR | 2.011 | 204.749 | 0.0094 | 5.925 | 0.651 | 462 |
| DRSIR one-hot* | 1.791 | 67.052 | 0.0022 | 5.391 | 5.161 | 441 |
| RSIR | 1.777 | 17.484 | 0.0005 | 5.634 | 0.284 | 461 |
| Dijkstra_delay | 1.716 | 58.468 | 0.0044 | 5.410 | 0.001 | 459 |
| Dijkstra_loss | 1.004 | 22.112 | 0.0005 | 3.362 | 0.001 | 7 |
| Dijkstra_bw | 1.075 | 12.434 | 0.0002 | 3.493 | 0.001 | 177 |
| Dijkstra_comp | 1.107 | 16.714 | 0.0003 | 3.745 | 0.001 | 185 |
| DRSIR one-hot + chaud* | 2.170 | 25.257 | 0.0008 | 6.469 | 5.632 | 405 |

### Bout en bout (récepteurs)

Modèle fluide : offert et reçu par flux à chaque cycle mesuré ; un flux sans débit livré compte pour 100 % de perte. Pas de paquets : les colonnes de paquets sont vides. « Flux sans réception » : moyenne par cycle.

| Algorithme | Offert (Mbit/s) | Émis (Mbit/s) | Reçu (Mbit/s) | Paquets émis | Paquets reçus | Flux sans réception | Perte e2e (émis) | Perte e2e (séquences, v2) | Délai e2e par paquet (ms) | Délai e2e moyen des flux (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| DRSIR | 102.2 | 102.2 | 98.7 | — | — | 0.0 | 0.0329 | 0.0329 | 230.21 | 742.13 |
| DRSIR one-hot* | 102.2 | 102.2 | 101.6 | — | — | 0.0 | 0.0049 | 0.0049 | 72.40 | 193.66 |
| RSIR | 102.2 | 102.2 | 102.1 | — | — | 0.0 | 0.0011 | 0.0011 | 19.50 | 65.89 |
| Dijkstra_delay | 102.2 | 102.2 | 95.2 | — | — | 0.0 | 0.0631 | 0.0631 | 140.61 | 631.00 |
| Dijkstra_loss | 102.2 | 102.2 | 102.1 | — | — | 0.0 | 0.0006 | 0.0006 | 20.96 | 71.60 |
| Dijkstra_bw | 102.2 | 102.2 | 102.2 | — | — | 0.0 | 0.0002 | 0.0002 | 11.96 | 40.51 |
| Dijkstra_comp | 102.2 | 102.2 | 102.1 | — | — | 0.0 | 0.0003 | 0.0003 | 16.04 | 55.73 |
| DRSIR one-hot + chaud* | 102.2 | 102.2 | 102.0 | — | — | 0.0 | 0.0018 | 0.0018 | 25.76 | 68.32 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | -13.2 | jusqu'à 8 |
| Stretch moyen | Dijkstra_delay | -17.2 | 5 |
| Stretch moyen | Dijkstra_loss | -100.3 | 10 |
| Stretch moyen | Dijkstra_bw | -87.1 | -6 |
| Stretch moyen | Dijkstra_comp | -81.7 | 5 |
| Stretch moyen | DRSIR one-hot* | -12.3 | — |
| Stretch moyen | DRSIR one-hot + chaud* | +7.3 | — |
| Délai moyen des liens | RSIR | DRSIR ×12 plus haut | 14 |
| Délai moyen des liens | Dijkstra_delay | -250.2 | 43 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×9 plus haut | 59 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×16 plus haut | 25 |
| Délai moyen des liens | Dijkstra_comp | DRSIR ×12 plus haut | 15 |
| Délai moyen des liens | DRSIR one-hot* | -205.4 | — |
| Délai moyen des liens | DRSIR one-hot + chaud* | DRSIR ×8 plus haut | — |
| Taux de perte moyen | RSIR | DRSIR ×20 plus haut | 17 |
| Taux de perte moyen | Dijkstra_delay | -114.2 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_loss | DRSIR ×19 plus haut | 51 (groupe) |
| Taux de perte moyen | Dijkstra_bw | DRSIR ×47 plus haut | 51 (groupe) |
| Taux de perte moyen | Dijkstra_comp | DRSIR ×35 plus haut | 51 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | DRSIR ×4 plus haut | — |
| Taux de perte moyen | DRSIR one-hot + chaud* | DRSIR ×11 plus haut | — |
| Débit moyen des liens | RSIR | -5.2 | 20 |
| Débit moyen des liens | Dijkstra_delay | -9.5 | 18 |
| Débit moyen des liens | Dijkstra_loss | -76.2 | 33 |
| Débit moyen des liens | Dijkstra_bw | -69.6 | 18 |
| Débit moyen des liens | Dijkstra_comp | -58.2 | 30 |
| Débit moyen des liens | DRSIR one-hot* | -9.9 | — |
| Débit moyen des liens | DRSIR one-hot + chaud* | +8.4 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 14 % plus bas ; nous : DRSIR ×12 plus haut (204.749 ms contre 17.484 ms, **sens contraire** à l'article).

## Réaction à un changement de topologie (section V-E-4)

Moyennes sur les pannes (sens « panne »). Figure : `fig_reaction.png`. Temps **modélisés** sur le simulateur (t_chad fixé à 1 s).

t_proc = calcul des k chemins (Processing Module). t_inst = installation complète, **lecture des compteurs (t_snap) comprise** ; t_inst − t_snap = envoi des règles et barrières. Total = t_chad + t_proc + t_lear + t_inst + délai de lecture du document de routes (quelques ms). Délais d'attente du snapshot : nombre de réactions où au moins un commutateur n'a pas répondu en 0,5 s.

| Topologie | Algorithme | n | t_chad | t_proc (k chemins) | t_lear | t_snap | t_inst − t_snap | t_inst | Total | Bout en bout | Snapshot hors délai | Article (t_chad + t_lear + t_inst = total) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ba48 | DRSIR | 10 | 1.000 | 2.384 | 1.030 | sans objet | — | 0.002 | 4.416 | — | — | 1.0 + 7.2 + 1.6 = 9.8 s |
| ba48 | RSIR | 10 | 1.000 | 2.444 | 0.970 | sans objet | — | 0.002 | 4.416 | — | — | 1.0 + 4.7 + 1.6 = 7.3 s |
| geant23 | DRSIR | 10 | 1.000 | 0.626 | 0.658 | sans objet | — | 0.000 | 2.285 | — | — | 1.0 + 5.3 + 1.6 = 7.9 s |
| geant23 | RSIR | 10 | 1.000 | 0.640 | 0.271 | sans objet | — | 0.000 | 1.911 | — | — | 1.0 + 2.8 + 1.6 = 5.4 s |

## Différences de protocole à garder en tête

- Machine, versions et échelle du trafic différentes de l'article (voir `docs/ecarts.md`).
- Durée de mesure par matrice : 28 cycles de 10 s (l'article : 28 cycles pour 23 nœuds, 38 pour 48).
- Perte mesurée par les compteurs des règles (Mininet) : la formule de l'article sur les compteurs de ports ne voit pas les pertes en file (écart M5).
- « DRSIR one-hot* » est notre amélioration (encodage de l'état), absente de l'article.
