# Résultats de la campagne `standard` (backend : **MININET**)

Généré automatiquement à partir des fichiers bruts `units/*.json` par `drsir.experiments.campaign_report`. Tableaux : `results.csv`, `reactions.csv`, `resources.csv`.

Métriques mesurées comme dans l'article (vue du contrôleur, moyennes sur les liens et sur les cycles mesurés). Colonne `e2e_*` : vérité terrain de bout en bout (récepteurs udpgen sur Mininet, modèle sur le simulateur).

## Barabási-Albert 48 nœuds (Fig. 5)

Matrices : TM-00, TM-05, TM-09, TM-11, TM-16, TM-20. Échelle `traffic.scale` = 0.1 (capacités et trafic multipliés ensemble). Trafic offert : 96.7 à 143.4 Mbit/s. Figure : `fig_ba48.png`.

Colonne « Routes changées » : nombre moyen de paires (sur 2256) dont le chemin change à chaque cycle.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) | Routes changées |
|---|---|---|---|---|---|---|---|---|
| DRSIR | 1.454 | 7.516 | 0.0094 | 2.372 | 0.0134 | 89.98 | 1.773 | 1978 |
| DRSIR one-hot* | 1.335 | 1.860 | 0.0077 | 2.295 | 0.0068 | 30.65 | 7.920 | 1680 |
| RSIR | 1.535 | 9.651 | 0.0285 | 2.481 | 0.0559 | 179.46 | 1.484 | 2127 |
| Dijkstra_delay | 1.312 | 13.745 | 0.0192 | 2.117 | 0.0881 | 248.19 | 0.009 | 1160 |
| Dijkstra_loss | 1.423 | 15.607 | 0.0526 | 2.104 | 0.1187 | 351.52 | 0.010 | 2015 |
| Dijkstra_bw | 1.001 | 0.363 | 0.0068 | 1.802 | 0.0000 | 0.25 | 0.007 | 509 |
| Dijkstra_comp | 1.846 | 29.240 | 0.0694 | 2.062 | 0.3125 | 619.17 | 0.010 | 2175 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | +5.3 | 9 |
| Stretch moyen | Dijkstra_delay | -10.8 | 23 |
| Stretch moyen | Dijkstra_loss | -2.2 | 7 |
| Stretch moyen | Dijkstra_bw | -45.2 | -1 (< 1 %) |
| Stretch moyen | Dijkstra_comp | +21.2 | 17 |
| Stretch moyen | DRSIR one-hot* | -9.0 | — |
| Délai moyen des liens | RSIR | +22.1 | 24 |
| Délai moyen des liens | Dijkstra_delay | +45.3 | 57 |
| Délai moyen des liens | Dijkstra_loss | +51.8 | 36 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×21 plus haut | 33 |
| Délai moyen des liens | Dijkstra_comp | +74.3 | 54 |
| Délai moyen des liens | DRSIR one-hot* | DRSIR ×4 plus haut | — |
| Taux de perte moyen | RSIR | +67.1 | 10 |
| Taux de perte moyen | Dijkstra_delay | +50.9 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_loss | +82.1 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_bw | -39.3 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_comp | +86.4 | 36 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | -21.5 | — |
| Débit moyen des liens | RSIR | +4.4 | au plus 13 |
| Débit moyen des liens | Dijkstra_delay | -12.0 | au plus 36 |
| Débit moyen des liens | Dijkstra_loss | -12.7 | au plus 34 |
| Débit moyen des liens | Dijkstra_bw | -31.6 | au plus 25 |
| Débit moyen des liens | Dijkstra_comp | -15.0 | au plus 40 |
| Débit moyen des liens | DRSIR one-hot* | -3.3 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 24 % plus bas ; nous : +22.1 % (7.516 ms contre 9.651 ms, même sens que l'article).

## GÉANT 23 nœuds (Fig. 4)

Matrices : TM-00, TM-05, TM-08, TM-11, TM-15, TM-21. Échelle `traffic.scale` = 1.0 (capacités et trafic multipliés ensemble). Trafic offert : 71.6 à 126.9 Mbit/s. Figure : `fig_geant23.png`.

Colonne « Routes changées » : nombre moyen de paires (sur 506) dont le chemin change à chaque cycle.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) | Routes changées |
|---|---|---|---|---|---|---|---|---|
| DRSIR | 1.573 | 42.539 | 0.0081 | 4.796 | 0.0128 | 41.35 | 0.833 | 383 |
| DRSIR one-hot* | 1.414 | 1.404 | 0.0048 | 4.520 | 0.0002 | 1.99 | 5.866 | 347 |
| RSIR | 1.767 | 0.417 | 0.0077 | 5.660 | 0.0010 | 5.53 | 0.372 | 452 |
| Dijkstra_delay | 1.192 | 7.366 | 0.0102 | 4.061 | 0.0028 | 12.36 | 0.002 | 154 |
| Dijkstra_loss | 1.385 | 1.786 | 0.0124 | 4.349 | 0.0341 | 41.07 | 0.001 | 347 |
| Dijkstra_bw | 1.068 | 0.051 | 0.0041 | 3.500 | 0.0000 | 0.16 | 0.001 | 160 |
| Dijkstra_comp | 1.626 | 0.565 | 0.0098 | 5.239 | 0.0030 | 9.53 | 0.002 | 413 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | +11.0 | jusqu'à 8 |
| Stretch moyen | Dijkstra_delay | -32.0 | 5 |
| Stretch moyen | Dijkstra_loss | -13.6 | 10 |
| Stretch moyen | Dijkstra_bw | -47.3 | -6 |
| Stretch moyen | Dijkstra_comp | +3.3 | 5 |
| Stretch moyen | DRSIR one-hot* | -11.2 | — |
| Délai moyen des liens | RSIR | DRSIR ×102 plus haut | 14 |
| Délai moyen des liens | Dijkstra_delay | DRSIR ×6 plus haut | 43 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×24 plus haut | 59 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×832 plus haut | 25 |
| Délai moyen des liens | Dijkstra_comp | DRSIR ×75 plus haut | 15 |
| Délai moyen des liens | DRSIR one-hot* | DRSIR ×30 plus haut | — |
| Taux de perte moyen | RSIR | -6.1 | 17 |
| Taux de perte moyen | Dijkstra_delay | +20.5 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_loss | +34.2 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_bw | -97.3 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_comp | +16.7 | 51 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | -67.7 | — |
| Débit moyen des liens | RSIR | +15.3 | 20 |
| Débit moyen des liens | Dijkstra_delay | -18.1 | 18 |
| Débit moyen des liens | Dijkstra_loss | -10.3 | 33 |
| Débit moyen des liens | Dijkstra_bw | -37.0 | 18 |
| Débit moyen des liens | Dijkstra_comp | +8.5 | 30 |
| Débit moyen des liens | DRSIR one-hot* | -6.1 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 14 % plus bas ; nous : DRSIR ×102 plus haut (42.539 ms contre 0.417 ms, **sens contraire** à l'article).

## Réaction à un changement de topologie (section V-E-4)

Moyennes sur les pannes (sens « panne »). Figure : `fig_reaction.png`.

| Topologie | Algorithme | n | t_chad | t_proc | t_lear | t_inst | Total | Bout en bout | Article (t_chad + t_lear + t_inst = total) |
|---|---|---|---|---|---|---|---|---|---|
| ba48 | DRSIR | 5 | 0.101 | 1.988 | 0.932 | 2.637 | 5.743 | 5.866 | 1.0 + 7.2 + 1.6 = 9.8 s |
| ba48 | RSIR | 5 | 0.031 | 1.924 | 0.791 | 1.300 | 4.087 | 4.185 | 1.0 + 4.7 + 1.6 = 7.3 s |
| geant23 | DRSIR | 5 | 0.035 | 0.811 | 1.274 | 0.734 | 2.923 | 2.992 | 1.0 + 5.3 + 1.6 = 7.9 s |
| geant23 | RSIR | 5 | 0.039 | 0.875 | 0.512 | 0.618 | 2.086 | 2.160 | 1.0 + 2.8 + 1.6 = 5.4 s |

## Ressources des agents (Fig. 6, 48 nœuds)

Figure : `fig6_resources.png`. CPU en % d'un cœur (l'article donne 29 % et 32 % de CPU, 279 et 287 Mo de « mémoire de stockage » et environ 2,5 % de RAM, sur une autre machine).

| Algorithme | CPU moyen (%) | CPU max (%) | RSS moyen (Mo) | RAM (%) |
|---|---|---|---|---|
| DRSIR | 36.3 | 101.0 | 330 | 1.05 |
| RSIR | 32.0 | 101.0 | 81 | 0.26 |

## Différences de protocole à garder en tête

- Machine, versions et échelle du trafic différentes de l'article (voir `docs/ecarts.md`).
- Durée de mesure par matrice : 10 cycles de 10 s (l'article : 28 cycles pour 23 nœuds, 38 pour 48).
- Perte mesurée par les compteurs des règles (Mininet) : la formule de l'article sur les compteurs de ports ne voit pas les pertes en file (écart M5).
- « DRSIR one-hot* » est notre amélioration (encodage de l'état), absente de l'article.
