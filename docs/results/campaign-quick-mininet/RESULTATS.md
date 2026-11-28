# Résultats de la campagne `quick` (backend : **MININET**)

Généré automatiquement à partir des fichiers bruts `units/*.json` par `drsir.experiments.campaign_report`. Tableaux : `results.csv`, `reactions.csv`, `resources.csv`.

Métriques mesurées comme dans l'article (vue du contrôleur, moyennes sur les liens et sur les cycles mesurés). Colonne `e2e_*` : vérité terrain de bout en bout (récepteurs udpgen sur Mininet, modèle sur le simulateur).

## Barabási-Albert 48 nœuds (Fig. 5)

Matrices : TM-03, TM-10. Échelle `traffic.scale` = 0.1 (capacités et trafic multipliés ensemble). Figure : `fig_ba48.png`.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1.236 | 199.621 | 0.0986 | 5.368 | 0.4305 | 1036.40 | 0.978 |
| DRSIR one-hot* | 1.130 | 217.638 | 0.1023 | 5.839 | 0.4463 | 1294.45 | 7.879 |
| RSIR | 1.517 | 101.664 | 0.1384 | 5.657 | 0.6002 | 1587.49 | 0.854 |
| Dijkstra_delay | 1.226 | 113.221 | 0.1178 | 4.939 | 0.5406 | 1221.03 | 0.004 |
| Dijkstra_loss | 1.430 | 18.595 | 0.1174 | 4.541 | 0.5823 | 1193.12 | 0.004 |
| Dijkstra_bw | 1.302 | 76.214 | 0.1057 | 5.393 | 0.4743 | 1167.66 | 0.004 |
| Dijkstra_comp | 1.675 | 24.712 | 0.1260 | 4.744 | 0.5800 | 1209.13 | 0.004 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | +18.5 | 9 |
| Stretch moyen | Dijkstra_delay | -0.8 | 23 |
| Stretch moyen | Dijkstra_loss | +13.6 | 7 |
| Stretch moyen | Dijkstra_bw | +5.1 | -1 (< 1 %) |
| Stretch moyen | Dijkstra_comp | +26.2 | 17 |
| Stretch moyen | DRSIR one-hot* | -9.4 | — |
| Délai moyen des liens | RSIR | -96.4 | 24 |
| Délai moyen des liens | Dijkstra_delay | -76.3 | 57 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×11 plus haut | 36 |
| Délai moyen des liens | Dijkstra_bw | -161.9 | 33 |
| Délai moyen des liens | Dijkstra_comp | DRSIR ×8 plus haut | 54 |
| Délai moyen des liens | DRSIR one-hot* | +8.3 | — |
| Taux de perte moyen | RSIR | +28.8 | 10 |
| Taux de perte moyen | Dijkstra_delay | +16.3 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_loss | +16.0 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_bw | +6.7 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_comp | +21.8 | 36 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | +3.6 | — |
| Débit moyen des liens | RSIR | +5.1 | au plus 13 |
| Débit moyen des liens | Dijkstra_delay | -8.7 | au plus 36 |
| Débit moyen des liens | Dijkstra_loss | -18.2 | au plus 34 |
| Débit moyen des liens | Dijkstra_bw | +0.5 | au plus 25 |
| Débit moyen des liens | Dijkstra_comp | -13.2 | au plus 40 |
| Débit moyen des liens | DRSIR one-hot* | +8.1 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 24 % plus bas ; nous : -96.4 (199.621 ms contre 101.664 ms, **sens contraire** à l'article).

## GÉANT 23 nœuds (Fig. 4)

Matrices : TM-01, TM-11. Échelle `traffic.scale` = 1.0 (capacités et trafic multipliés ensemble). Figure : `fig_geant23.png`.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1.666 | 51.871 | 0.0119 | 3.266 | 0.0076 | 32.43 | 0.604 |
| DRSIR one-hot* | 1.314 | 0.026 | 0.0613 | 2.961 | 0.0000 | 0.07 | 4.163 |
| RSIR | 1.722 | 0.022 | 0.0084 | 3.953 | 0.0000 | 0.14 | 0.233 |
| Dijkstra_delay | 1.097 | 16.436 | 0.0056 | 2.757 | 0.0023 | 16.83 | 0.001 |
| Dijkstra_loss | 1.316 | 0.032 | 0.0020 | 2.742 | 0.0014 | 14.17 | 0.001 |
| Dijkstra_bw | 1.059 | 0.012 | 0.0045 | 2.549 | 0.0000 | 0.09 | 0.001 |
| Dijkstra_comp | 1.626 | 0.029 | 0.0059 | 3.484 | 0.0000 | 0.11 | 0.001 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | +3.2 | jusqu'à 8 |
| Stretch moyen | Dijkstra_delay | -51.9 | 5 |
| Stretch moyen | Dijkstra_loss | -26.6 | 10 |
| Stretch moyen | Dijkstra_bw | -57.3 | -6 |
| Stretch moyen | Dijkstra_comp | -2.5 | 5 |
| Stretch moyen | DRSIR one-hot* | -26.8 | — |
| Délai moyen des liens | RSIR | DRSIR ×2324 plus haut | 14 |
| Délai moyen des liens | Dijkstra_delay | -215.6 | 43 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×1623 plus haut | 59 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×4300 plus haut | 25 |
| Délai moyen des liens | Dijkstra_comp | DRSIR ×1805 plus haut | 15 |
| Délai moyen des liens | DRSIR one-hot* | DRSIR ×2003 plus haut | — |
| Taux de perte moyen | RSIR | -41.7 | 17 |
| Taux de perte moyen | Dijkstra_delay | -112.3 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_loss | DRSIR ×6 plus haut | 51 (groupe) |
| Taux de perte moyen | Dijkstra_bw | -163.2 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_comp | -103.9 | 51 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | +80.5 | — |
| Débit moyen des liens | RSIR | +17.4 | 20 |
| Débit moyen des liens | Dijkstra_delay | -18.5 | 18 |
| Débit moyen des liens | Dijkstra_loss | -19.1 | 33 |
| Débit moyen des liens | Dijkstra_bw | -28.1 | 18 |
| Débit moyen des liens | Dijkstra_comp | +6.3 | 30 |
| Débit moyen des liens | DRSIR one-hot* | -10.3 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 14 % plus bas ; nous : DRSIR ×2324 plus haut (51.871 ms contre 0.022 ms, **sens contraire** à l'article).

## Réaction à un changement de topologie (section V-E-4)

Moyennes sur les pannes (sens « panne »). Figure : `fig_reaction.png`.

| Topologie | Algorithme | n | t_chad | t_proc | t_lear | t_inst | Total | Bout en bout | Article (t_chad + t_lear + t_inst = total) |
|---|---|---|---|---|---|---|---|---|---|
| ba48 | DRSIR | 2 | 0.033 | 2.102 | 0.961 | 1.612 | 4.771 | 4.824 | 1.0 + 7.2 + 1.6 = 9.8 s |
| ba48 | RSIR | 2 | 0.034 | 2.015 | 0.818 | 1.198 | 4.117 | 4.217 | 1.0 + 4.7 + 1.6 = 7.3 s |
| geant23 | DRSIR | 2 | 0.019 | 0.490 | 0.548 | 0.288 | 1.388 | 1.421 | 1.0 + 5.3 + 1.6 = 7.9 s |
| geant23 | RSIR | 2 | 0.019 | 0.436 | 0.225 | 0.292 | 1.003 | 1.051 | 1.0 + 2.8 + 1.6 = 5.4 s |

## Ressources des agents (Fig. 6, 48 nœuds)

Figure : `fig6_resources.png`. CPU en % d'un cœur (l'article donne 29 % et 32 % de CPU, 279 et 287 Mo de « mémoire de stockage » et environ 2,5 % de RAM, sur une autre machine).

| Algorithme | CPU moyen (%) | CPU max (%) | RSS moyen (Mo) | RAM (%) |
|---|---|---|---|---|
| DRSIR | 20.4 | 101.0 | 236 | 0.75 |
| RSIR | 17.2 | 100.0 | 57 | 0.18 |

## Différences de protocole à garder en tête

- Machine, versions et échelle du trafic différentes de l'article (voir `docs/ecarts.md`).
- Durée de mesure par matrice : 3 cycles de 10 s (l'article : 28 cycles pour 23 nœuds, 38 pour 48).
- Perte mesurée par les compteurs des règles (Mininet) : la formule de l'article sur les compteurs de ports ne voit pas les pertes en file (écart M5).
- « DRSIR one-hot* » est notre amélioration (encodage de l'état), absente de l'article.
