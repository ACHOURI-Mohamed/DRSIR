# Résultats de la campagne `quick` (backend : **SIMULÉ**)

> **Résultats simulés** (modèle fluide, `docs/sim_model.md`). Ils ne remplacent pas l'émulation Mininet et ne doivent pas être mélangés avec elle.

Généré automatiquement à partir des fichiers bruts `units/*.json` par `drsir.experiments.campaign_report`. Tableaux : `results.csv`, `reactions.csv`.

Métriques mesurées comme dans l'article (vue du contrôleur, moyennes sur les liens et sur les cycles mesurés). Colonne `e2e_*` : vérité terrain de bout en bout (récepteurs udpgen sur Mininet, modèle sur le simulateur).

## Barabási-Albert 48 nœuds (Fig. 5)

Matrices : TM-03, TM-10. Échelle `traffic.scale` = 0.1 (capacités et trafic multipliés ensemble). Figure : `fig_ba48.png`.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1.131 | 341.592 | 0.0875 | 7.889 | 0.4395 | 1271.75 | 0.889 |
| DRSIR one-hot* | 1.129 | 432.782 | 0.0998 | 9.002 | 0.4475 | 1615.96 | 6.487 |
| RSIR | 1.497 | 382.466 | 0.1273 | 8.033 | 0.7194 | 2125.25 | 0.789 |
| Dijkstra_delay | 1.903 | 323.512 | 0.1242 | 6.908 | 0.8493 | 1803.24 | 0.004 |
| Dijkstra_loss | 1.271 | 313.743 | 0.1161 | 7.271 | 0.6952 | 1589.43 | 0.003 |
| Dijkstra_bw | 1.340 | 358.096 | 0.1272 | 7.351 | 0.7383 | 1873.73 | 0.004 |
| Dijkstra_comp | 1.774 | 327.845 | 0.1266 | 6.923 | 0.8447 | 1832.33 | 0.004 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | +24.4 | 9 |
| Stretch moyen | Dijkstra_delay | +40.6 | 23 |
| Stretch moyen | Dijkstra_loss | +11.0 | 7 |
| Stretch moyen | Dijkstra_bw | +15.6 | -1 (< 1 %) |
| Stretch moyen | Dijkstra_comp | +36.3 | 17 |
| Stretch moyen | DRSIR one-hot* | -0.1 | — |
| Délai moyen des liens | RSIR | +10.7 | 24 |
| Délai moyen des liens | Dijkstra_delay | -5.6 | 57 |
| Délai moyen des liens | Dijkstra_loss | -8.9 | 36 |
| Délai moyen des liens | Dijkstra_bw | +4.6 | 33 |
| Délai moyen des liens | Dijkstra_comp | -4.2 | 54 |
| Délai moyen des liens | DRSIR one-hot* | +21.1 | — |
| Taux de perte moyen | RSIR | +31.3 | 10 |
| Taux de perte moyen | Dijkstra_delay | +29.6 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_loss | +24.7 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_bw | +31.2 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_comp | +30.9 | 36 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | +12.4 | — |
| Débit moyen des liens | RSIR | +1.8 | au plus 13 |
| Débit moyen des liens | Dijkstra_delay | -14.2 | au plus 36 |
| Débit moyen des liens | Dijkstra_loss | -8.5 | au plus 34 |
| Débit moyen des liens | Dijkstra_bw | -7.3 | au plus 25 |
| Débit moyen des liens | Dijkstra_comp | -13.9 | au plus 40 |
| Débit moyen des liens | DRSIR one-hot* | +12.4 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 24 % plus bas ; nous : +10.7 % (341.592 ms contre 382.466 ms, même sens que l'article).

## GÉANT 23 nœuds (Fig. 4)

Matrices : TM-01, TM-11. Échelle `traffic.scale` = 1.0 (capacités et trafic multipliés ensemble). Figure : `fig_geant23.png`.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1.593 | 140.635 | 0.0061 | 3.804 | 0.0198 | 223.20 | 0.568 |
| DRSIR one-hot* | 1.718 | 52.674 | 0.0026 | 3.907 | 0.0083 | 62.40 | 4.081 |
| RSIR | 1.728 | 0.232 | 0.0000 | 4.122 | 0.0000 | 0.34 | 0.234 |
| Dijkstra_delay | 1.784 | 71.283 | 0.0036 | 4.182 | 0.0348 | 186.31 | 0.001 |
| Dijkstra_loss | 1.002 | 17.706 | 0.0000 | 2.408 | 0.0000 | 20.59 | 0.001 |
| Dijkstra_bw | 1.067 | 0.219 | 0.0000 | 2.503 | 0.0000 | 0.20 | 0.001 |
| Dijkstra_comp | 1.016 | 0.211 | 0.0000 | 2.413 | 0.0000 | 0.18 | 0.001 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | +7.8 | jusqu'à 8 |
| Stretch moyen | Dijkstra_delay | +10.7 | 5 |
| Stretch moyen | Dijkstra_loss | -58.9 | 10 |
| Stretch moyen | Dijkstra_bw | -49.3 | -6 |
| Stretch moyen | Dijkstra_comp | -56.8 | 5 |
| Stretch moyen | DRSIR one-hot* | +7.3 | — |
| Délai moyen des liens | RSIR | DRSIR ×605 plus haut | 14 |
| Délai moyen des liens | Dijkstra_delay | -97.3 | 43 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×8 plus haut | 59 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×642 plus haut | 25 |
| Délai moyen des liens | Dijkstra_comp | DRSIR ×666 plus haut | 15 |
| Délai moyen des liens | DRSIR one-hot* | -167.0 | — |
| Taux de perte moyen | RSIR | DRSIR 0.0061, autre 0 | 17 |
| Taux de perte moyen | Dijkstra_delay | -69.3 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_loss | DRSIR ×1387 plus haut | 51 (groupe) |
| Taux de perte moyen | Dijkstra_bw | DRSIR 0.0061, autre 0 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_comp | DRSIR 0.0061, autre 0 | 51 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | -136.8 | — |
| Débit moyen des liens | RSIR | +7.7 | 20 |
| Débit moyen des liens | Dijkstra_delay | +9.0 | 18 |
| Débit moyen des liens | Dijkstra_loss | -58.0 | 33 |
| Débit moyen des liens | Dijkstra_bw | -52.0 | 18 |
| Débit moyen des liens | Dijkstra_comp | -57.6 | 30 |
| Débit moyen des liens | DRSIR one-hot* | +2.6 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 14 % plus bas ; nous : DRSIR ×605 plus haut (140.635 ms contre 0.232 ms, **sens contraire** à l'article).

## Réaction à un changement de topologie (section V-E-4)

Moyennes sur les pannes (sens « panne »). Figure : `fig_reaction.png`. Temps **modélisés** sur le simulateur (t_chad fixé à 1 s).

| Topologie | Algorithme | n | t_chad | t_proc | t_lear | t_inst | Total | Bout en bout | Article (t_chad + t_lear + t_inst = total) |
|---|---|---|---|---|---|---|---|---|---|
| ba48 | DRSIR | 2 | 1.000 | 1.993 | 0.822 | 0.002 | 3.818 | — | 1.0 + 7.2 + 1.6 = 9.8 s |
| ba48 | RSIR | 2 | 1.000 | 1.943 | 0.869 | 0.001 | 3.813 | — | 1.0 + 4.7 + 1.6 = 7.3 s |
| geant23 | DRSIR | 2 | 1.000 | 0.526 | 0.533 | 0.000 | 2.059 | — | 1.0 + 5.3 + 1.6 = 7.9 s |
| geant23 | RSIR | 2 | 1.000 | 0.412 | 0.217 | 0.000 | 1.629 | — | 1.0 + 2.8 + 1.6 = 5.4 s |

## Différences de protocole à garder en tête

- Machine, versions et échelle du trafic différentes de l'article (voir `docs/ecarts.md`).
- Durée de mesure par matrice : 3 cycles de 10 s (l'article : 28 cycles pour 23 nœuds, 38 pour 48).
- Perte mesurée par les compteurs des règles (Mininet) : la formule de l'article sur les compteurs de ports ne voit pas les pertes en file (écart M5).
- « DRSIR one-hot* » est notre amélioration (encodage de l'état), absente de l'article.
