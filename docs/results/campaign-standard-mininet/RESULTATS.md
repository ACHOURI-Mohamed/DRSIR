# Résultats de la campagne `standard` (backend : **MININET**)

Généré automatiquement à partir des fichiers bruts `units/*.json` par `drsir.experiments.campaign_report`. Tableaux : `results.csv`, `reactions.csv`, `resources.csv`.

Métriques mesurées comme dans l'article (vue du contrôleur, moyennes sur les liens et sur les cycles mesurés). Colonne `e2e_*` : vérité terrain de bout en bout (récepteurs udpgen sur Mininet, modèle sur le simulateur).

## Barabási-Albert 48 nœuds (Fig. 5)

Matrices : TM-00, TM-05, TM-09, TM-11, TM-16, TM-20. Échelle `traffic.scale` = 0.1 (capacités et trafic multipliés ensemble). Figure : `fig_ba48.png`.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1.167 | 267.501 | 0.0973 | 6.383 | 0.4755 | 1217.28 | 0.929 |
| DRSIR one-hot* | 1.139 | 313.043 | 0.0981 | 7.147 | 0.4297 | 1361.29 | 7.460 |
| RSIR | 1.569 | 33.255 | 0.1668 | 5.570 | 0.6787 | 1890.26 | 0.822 |
| Dijkstra_delay | 1.236 | 129.897 | 0.1234 | 5.571 | 0.5718 | 1358.47 | 0.006 |
| Dijkstra_loss | 1.461 | 11.610 | 0.1524 | 4.778 | 0.6776 | 1586.78 | 0.004 |
| Dijkstra_bw | 1.333 | 32.414 | 0.1423 | 5.416 | 0.6028 | 1516.05 | 0.004 |
| Dijkstra_comp | 1.602 | 13.403 | 0.1578 | 4.738 | 0.6948 | 1592.74 | 0.006 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | +25.6 | 9 |
| Stretch moyen | Dijkstra_delay | +5.6 | 23 |
| Stretch moyen | Dijkstra_loss | +20.1 | 7 |
| Stretch moyen | Dijkstra_bw | +12.5 | -1 (< 1 %) |
| Stretch moyen | Dijkstra_comp | +27.1 | 17 |
| Stretch moyen | DRSIR one-hot* | -2.5 | — |
| Délai moyen des liens | RSIR | DRSIR ×8 plus haut | 24 |
| Délai moyen des liens | Dijkstra_delay | -105.9 | 57 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×23 plus haut | 36 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×8 plus haut | 33 |
| Délai moyen des liens | Dijkstra_comp | DRSIR ×20 plus haut | 54 |
| Délai moyen des liens | DRSIR one-hot* | +14.5 | — |
| Taux de perte moyen | RSIR | +41.7 | 10 |
| Taux de perte moyen | Dijkstra_delay | +21.2 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_loss | +36.2 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_bw | +31.6 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_comp | +38.3 | 36 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | +0.8 | — |
| Débit moyen des liens | RSIR | -14.6 | au plus 13 |
| Débit moyen des liens | Dijkstra_delay | -14.6 | au plus 36 |
| Débit moyen des liens | Dijkstra_loss | -33.6 | au plus 34 |
| Débit moyen des liens | Dijkstra_bw | -17.8 | au plus 25 |
| Débit moyen des liens | Dijkstra_comp | -34.7 | au plus 40 |
| Débit moyen des liens | DRSIR one-hot* | +10.7 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 24 % plus bas ; nous : DRSIR ×8 plus haut (267.501 ms contre 33.255 ms, **sens contraire** à l'article).

## GÉANT 23 nœuds (Fig. 4)

Matrices : TM-00, TM-05, TM-08, TM-11, TM-15, TM-21. Échelle `traffic.scale` = 1.0 (capacités et trafic multipliés ensemble). Figure : `fig_geant23.png`.

| Algorithme | Stretch | Délai (ms) | Perte | Débit (Mbit/s) | Perte e2e | Délai e2e (ms) | t_lear (s) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1.314 | 9.104 | 0.0079 | 3.219 | 0.0045 | 11.65 | 0.554 |
| DRSIR one-hot* | 1.383 | 0.066 | 0.0536 | 3.384 | 0.0001 | 0.47 | 4.074 |
| RSIR | 1.728 | 0.024 | 0.0109 | 4.351 | 0.0000 | 0.17 | 0.224 |
| Dijkstra_delay | 1.114 | 2.333 | 0.0033 | 2.894 | 0.0003 | 2.56 | 0.001 |
| Dijkstra_loss | 1.359 | 0.728 | 0.0099 | 3.314 | 0.0207 | 26.04 | 0.001 |
| Dijkstra_bw | 1.067 | 0.024 | 0.0042 | 2.682 | 0.0000 | 0.10 | 0.001 |
| Dijkstra_comp | 1.747 | 0.023 | 0.0078 | 4.367 | 0.0000 | 0.18 | 0.001 |

### Comparaison avec l'article : écart moyen « DRSIR plus bas que X de … % »

Valeur positive = DRSIR plus bas (meilleur pour délai, perte et stretch ; l'article présente aussi un débit plus bas comme le signe de chemins moins chargés).

| Métrique | Comparé à | Nous (%) | Article (%) |
|---|---|---|---|
| Stretch moyen | RSIR | +24.0 | jusqu'à 8 |
| Stretch moyen | Dijkstra_delay | -18.0 | 5 |
| Stretch moyen | Dijkstra_loss | +3.3 | 10 |
| Stretch moyen | Dijkstra_bw | -23.2 | -6 |
| Stretch moyen | Dijkstra_comp | +24.8 | 5 |
| Stretch moyen | DRSIR one-hot* | +5.0 | — |
| Délai moyen des liens | RSIR | DRSIR ×387 plus haut | 14 |
| Délai moyen des liens | Dijkstra_delay | -290.3 | 43 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×13 plus haut | 59 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×382 plus haut | 25 |
| Délai moyen des liens | Dijkstra_comp | DRSIR ×388 plus haut | 15 |
| Délai moyen des liens | DRSIR one-hot* | DRSIR ×138 plus haut | — |
| Taux de perte moyen | RSIR | +27.3 | 17 |
| Taux de perte moyen | Dijkstra_delay | -143.5 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_loss | +20.2 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_bw | -90.7 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_comp | -1.7 | 51 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | +85.2 | — |
| Débit moyen des liens | RSIR | +26.0 | 20 |
| Débit moyen des liens | Dijkstra_delay | -11.2 | 18 |
| Débit moyen des liens | Dijkstra_loss | +2.9 | 33 |
| Débit moyen des liens | Dijkstra_bw | -20.0 | 18 |
| Débit moyen des liens | Dijkstra_comp | +26.3 | 30 |
| Débit moyen des liens | DRSIR one-hot* | +4.9 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 14 % plus bas ; nous : DRSIR ×387 plus haut (9.104 ms contre 0.024 ms, **sens contraire** à l'article).

## Réaction à un changement de topologie (section V-E-4)

Moyennes sur les pannes (sens « panne »). Figure : `fig_reaction.png`.

| Topologie | Algorithme | n | t_chad | t_proc | t_lear | t_inst | Total | Bout en bout | Article (t_chad + t_lear + t_inst = total) |
|---|---|---|---|---|---|---|---|---|---|
| ba48 | DRSIR | 5 | 0.033 | 2.125 | 0.998 | 0.892 | 4.087 | 4.198 | 1.0 + 7.2 + 1.6 = 9.8 s |
| ba48 | RSIR | 5 | 0.033 | 1.988 | 0.803 | 0.705 | 3.594 | 3.709 | 1.0 + 4.7 + 1.6 = 7.3 s |
| geant23 | DRSIR | 5 | 0.019 | 0.477 | 0.555 | 0.166 | 1.264 | 1.317 | 1.0 + 5.3 + 1.6 = 7.9 s |
| geant23 | RSIR | 5 | 0.019 | 0.425 | 0.222 | 0.201 | 0.941 | 0.995 | 1.0 + 2.8 + 1.6 = 5.4 s |

## Ressources des agents (Fig. 6, 48 nœuds)

Figure : `fig6_resources.png`. CPU en % d'un cœur (l'article donne 29 % et 32 % de CPU, 279 et 287 Mo de « mémoire de stockage » et environ 2,5 % de RAM, sur une autre machine).

| Algorithme | CPU moyen (%) | CPU max (%) | RSS moyen (Mo) | RAM (%) |
|---|---|---|---|---|
| DRSIR | 27.1 | 101.0 | 330 | 1.05 |
| RSIR | 24.5 | 100.0 | 81 | 0.26 |

## Différences de protocole à garder en tête

- Machine, versions et échelle du trafic différentes de l'article (voir `docs/ecarts.md`).
- Durée de mesure par matrice : 10 cycles de 10 s (l'article : 28 cycles pour 23 nœuds, 38 pour 48).
- Perte mesurée par les compteurs des règles (Mininet) : la formule de l'article sur les compteurs de ports ne voit pas les pertes en file (écart M5).
- « DRSIR one-hot* » est notre amélioration (encodage de l'état), absente de l'article.
