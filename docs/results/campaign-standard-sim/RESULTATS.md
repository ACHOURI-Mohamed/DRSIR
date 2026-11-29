# Résultats de la campagne `standard` (backend : **SIMULÉ**)

> **Résultats simulés** (modèle fluide, `docs/sim_model.md`). Ils ne remplacent pas l'émulation Mininet et ne doivent pas être mélangés avec elle.

Généré automatiquement à partir des fichiers bruts `units/*.json` par `drsir.experiments.campaign_report`. Tableaux : `results.csv`, `reactions.csv`.

Métriques mesurées comme dans l'article (vue du contrôleur, moyennes sur les liens et sur les cycles mesurés). Colonne `e2e_*` : vérité terrain de bout en bout (récepteurs udpgen sur Mininet, modèle sur le simulateur).

## Barabási-Albert 48 nœuds (Fig. 5)

Matrices : TM-00, TM-05, TM-09, TM-11, TM-16, TM-20. Échelle `traffic.scale` = 0.1 (capacités et trafic multipliés ensemble). Figure : `fig_ba48.png`.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1.180 | 370.741 | 0.0960 | 8.297 | 0.4880 | 1455.45 | 0.860 |
| DRSIR one-hot* | 1.167 | 400.786 | 0.0944 | 8.751 | 0.4375 | 1500.72 | 6.285 |
| RSIR | 1.553 | 361.123 | 0.1291 | 7.540 | 0.7711 | 2254.69 | 0.792 |
| Dijkstra_delay | 1.983 | 315.454 | 0.1234 | 6.681 | 0.8604 | 1778.85 | 0.004 |
| Dijkstra_loss | 1.331 | 331.894 | 0.1186 | 7.081 | 0.7055 | 1792.28 | 0.005 |
| Dijkstra_bw | 1.399 | 348.949 | 0.1238 | 7.115 | 0.7294 | 1926.13 | 0.004 |
| Dijkstra_comp | 1.997 | 317.741 | 0.1239 | 6.688 | 0.8559 | 1802.80 | 0.004 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | +24.0 | 9 |
| Stretch moyen | Dijkstra_delay | +40.5 | 23 |
| Stretch moyen | Dijkstra_loss | +11.4 | 7 |
| Stretch moyen | Dijkstra_bw | +15.6 | -1 (< 1 %) |
| Stretch moyen | Dijkstra_comp | +40.9 | 17 |
| Stretch moyen | DRSIR one-hot* | -1.1 | — |
| Délai moyen des liens | RSIR | -2.7 | 24 |
| Délai moyen des liens | Dijkstra_delay | -17.5 | 57 |
| Délai moyen des liens | Dijkstra_loss | -11.7 | 36 |
| Délai moyen des liens | Dijkstra_bw | -6.2 | 33 |
| Délai moyen des liens | Dijkstra_comp | -16.7 | 54 |
| Délai moyen des liens | DRSIR one-hot* | +7.5 | — |
| Taux de perte moyen | RSIR | +25.6 | 10 |
| Taux de perte moyen | Dijkstra_delay | +22.2 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_loss | +19.0 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_bw | +22.5 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_comp | +22.5 | 36 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | -1.8 | — |
| Débit moyen des liens | RSIR | -10.0 | au plus 13 |
| Débit moyen des liens | Dijkstra_delay | -24.2 | au plus 36 |
| Débit moyen des liens | Dijkstra_loss | -17.2 | au plus 34 |
| Débit moyen des liens | Dijkstra_bw | -16.6 | au plus 25 |
| Débit moyen des liens | Dijkstra_comp | -24.1 | au plus 40 |
| Débit moyen des liens | DRSIR one-hot* | +5.2 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 24 % plus bas ; nous : -2.7 (370.741 ms contre 361.123 ms, **sens contraire** à l'article).

## GÉANT 23 nœuds (Fig. 4)

Matrices : TM-00, TM-05, TM-08, TM-11, TM-15, TM-21. Échelle `traffic.scale` = 1.0 (capacités et trafic multipliés ensemble). Figure : `fig_geant23.png`.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1.860 | 127.526 | 0.0062 | 4.143 | 0.0280 | 193.31 | 0.532 |
| DRSIR one-hot* | 1.802 | 40.880 | 0.0014 | 4.054 | 0.0042 | 55.57 | 3.985 |
| RSIR | 1.736 | 3.764 | 0.0000 | 4.115 | 0.0001 | 4.89 | 0.230 |
| Dijkstra_delay | 1.712 | 52.418 | 0.0031 | 4.118 | 0.0377 | 92.55 | 0.001 |
| Dijkstra_loss | 1.001 | 2.090 | 0.0000 | 2.509 | 0.0000 | 2.42 | 0.001 |
| Dijkstra_bw | 1.070 | 2.011 | 0.0000 | 2.588 | 0.0001 | 2.65 | 0.001 |
| Dijkstra_comp | 1.029 | 3.692 | 0.0001 | 2.573 | 0.0001 | 4.64 | 0.001 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | -7.1 | jusqu'à 8 |
| Stretch moyen | Dijkstra_delay | -8.6 | 5 |
| Stretch moyen | Dijkstra_loss | -85.8 | 10 |
| Stretch moyen | Dijkstra_bw | -73.8 | -6 |
| Stretch moyen | Dijkstra_comp | -80.7 | 5 |
| Stretch moyen | DRSIR one-hot* | -3.2 | — |
| Délai moyen des liens | RSIR | DRSIR ×34 plus haut | 14 |
| Délai moyen des liens | Dijkstra_delay | -143.3 | 43 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×61 plus haut | 59 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×63 plus haut | 25 |
| Délai moyen des liens | Dijkstra_comp | DRSIR ×35 plus haut | 15 |
| Délai moyen des liens | DRSIR one-hot* | -212.0 | — |
| Taux de perte moyen | RSIR | DRSIR ×147 plus haut | 17 |
| Taux de perte moyen | Dijkstra_delay | -100.5 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_loss | DRSIR ×14003 plus haut | 51 (groupe) |
| Taux de perte moyen | Dijkstra_bw | DRSIR ×169 plus haut | 51 (groupe) |
| Taux de perte moyen | Dijkstra_comp | DRSIR ×113 plus haut | 51 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | DRSIR ×4 plus haut | — |
| Débit moyen des liens | RSIR | -0.7 | 20 |
| Débit moyen des liens | Dijkstra_delay | -0.6 | 18 |
| Débit moyen des liens | Dijkstra_loss | -65.1 | 33 |
| Débit moyen des liens | Dijkstra_bw | -60.1 | 18 |
| Débit moyen des liens | Dijkstra_comp | -61.0 | 30 |
| Débit moyen des liens | DRSIR one-hot* | -2.2 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 14 % plus bas ; nous : DRSIR ×34 plus haut (127.526 ms contre 3.764 ms, **sens contraire** à l'article).

## Réaction à un changement de topologie (section V-E-4)

Moyennes sur les pannes (sens « panne »). Figure : `fig_reaction.png`. Temps **modélisés** sur le simulateur (t_chad fixé à 1 s).

| Topologie | Algorithme | n | t_chad | t_proc | t_lear | t_inst | Total | Bout en bout | Article (t_chad + t_lear + t_inst = total) |
|---|---|---|---|---|---|---|---|---|---|
| ba48 | DRSIR | 5 | 1.000 | 1.959 | 0.868 | 0.002 | 3.829 | — | 1.0 + 7.2 + 1.6 = 9.8 s |
| ba48 | RSIR | 5 | 1.000 | 1.935 | 0.768 | 0.001 | 3.704 | — | 1.0 + 4.7 + 1.6 = 7.3 s |
| geant23 | DRSIR | 5 | 1.000 | 0.512 | 0.510 | 0.000 | 2.023 | — | 1.0 + 5.3 + 1.6 = 7.9 s |
| geant23 | RSIR | 5 | 1.000 | 0.405 | 0.213 | 0.000 | 1.618 | — | 1.0 + 2.8 + 1.6 = 5.4 s |

## Différences de protocole à garder en tête

- Machine, versions et échelle du trafic différentes de l'article (voir `docs/ecarts.md`).
- Durée de mesure par matrice : 10 cycles de 10 s (l'article : 28 cycles pour 23 nœuds, 38 pour 48).
- Perte mesurée par les compteurs des règles (Mininet) : la formule de l'article sur les compteurs de ports ne voit pas les pertes en file (écart M5).
- « DRSIR one-hot* » est notre amélioration (encodage de l'état), absente de l'article.
