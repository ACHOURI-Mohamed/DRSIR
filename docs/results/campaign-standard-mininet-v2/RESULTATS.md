# Résultats de la campagne `standard` (backend : **MININET**)

Généré automatiquement à partir des fichiers bruts `units/*.json` par `drsir.experiments.campaign_report`. Tableaux : `results.csv`, `reactions.csv`, `resources.csv`.

Métriques mesurées comme dans l'article (vue du contrôleur, moyennes sur les liens et sur les cycles mesurés). Colonne `e2e_*` : vérité terrain de bout en bout (récepteurs udpgen sur Mininet, modèle sur le simulateur).

## Barabási-Albert 48 nœuds (Fig. 5)

Matrices : TM-00, TM-05, TM-09, TM-11, TM-16, TM-20. Échelle `traffic.scale` = 0.1 (capacités et trafic multipliés ensemble). Trafic offert : 96.7 à 143.4 Mbit/s. Figure : `fig_ba48.png`.

Colonne « Routes changées » : nombre moyen de paires (sur 2256) dont le chemin change à chaque cycle.

### Les quatre métriques de l'article (vue du contrôleur)

Moyennes sur les liens orientés et sur les cycles mesurés, comme dans l'article : stretch = nombre de sauts du chemin choisi / nombre de sauts du plus court chemin (Dijkstra en sauts), moyenne sur les paires ; délai = délai moyen **des liens** (LLDP et écho, file d'attente comprise) ; perte = perte moyenne des liens ; débit = débit moyen **des liens** (octets transmis par port).

| Algorithme | Stretch | Délai moyen des liens (ms) | Perte moyenne des liens | Débit moyen des liens (Mbit/s) | t_lear (s) | Routes changées |
|---|---|---|---|---|---|---|
| DRSIR | 1.454 | 7.516 | 0.0094 | 2.372 | 1.773 | 1978 |
| DRSIR one-hot* | 1.335 | 1.860 | 0.0077 | 2.295 | 7.920 | 1680 |
| RSIR | 1.535 | 9.651 | 0.0285 | 2.481 | 1.484 | 2127 |
| Dijkstra_delay | 1.312 | 13.745 | 0.0192 | 2.117 | 0.009 | 1160 |
| Dijkstra_loss | 1.423 | 15.607 | 0.0526 | 2.104 | 0.010 | 2015 |
| Dijkstra_bw | 1.001 | 0.363 | 0.0068 | 1.802 | 0.007 | 509 |
| Dijkstra_comp | 1.846 | 29.240 | 0.0694 | 2.062 | 0.010 | 2175 |
| DRSIR one-hot + chaud* | 1.352 | 0.546 | 0.0060 | 2.346 | 7.747 | 916 |

### Bout en bout (récepteurs)

Fenêtre : toute la durée du trafic (préchauffage compris). Offert = somme des débits de la matrice ; émis = ce que les émetteurs udpgen ont réellement produit (démarrage 0,5 s après les récepteurs, léger retard de l'émetteur quand la machine est chargée) ; reçu = paquets reçus × 1470 octets / durée. Paquets émis = paquets dus par le seau à jetons de l'émetteur (compteurs `sent_h*.json`) ; un flux qui ne reçoit rien compte pour 100 % de perte. Les unités sans compteurs d'émission (campagne v2, avant leur ajout) ont des valeurs **estimées**, marquées ≈ : max_seq + 1 pour un flux reçu, débit × durée pour un flux sans réception. « Perte e2e (séquences, v2) » est l'ancienne colonne (trous de séquence entre le premier et le dernier paquet reçu ; un flux sans réception y est absent). Flux sans réception : flux ayant émis au moins un paquet sans en recevoir aucun (les flux dont le débit ne remplit jamais un paquet de 1470 octets ne sont pas comptés).

| Algorithme | Offert (Mbit/s) | Émis (Mbit/s) | Reçu (Mbit/s) | Paquets émis | Paquets reçus | Flux sans réception | Perte e2e (émis) | Perte e2e (séquences, v2) | Délai e2e par paquet (ms) | Délai e2e moyen des flux (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| DRSIR | 121.3 | ≈ 119.6 | 117.9 | ≈ 6 905 548 | 6 803 946 | ≈ 0 | ≈ 0.0134 | 0.0134 | 89.98 | 88.62 |
| DRSIR one-hot* | 121.3 | ≈ 120.1 | 119.1 | ≈ 8 315 599 | 8 245 584 | ≈ 0 | ≈ 0.0068 | 0.0068 | 30.65 | 30.25 |
| RSIR | 121.3 | ≈ 119.6 | 112.5 | ≈ 6 947 048 | 6 534 323 | ≈ 0 | ≈ 0.0559 | 0.0559 | 179.46 | 169.51 |
| Dijkstra_delay | 121.3 | ≈ 119.6 | 108.4 | ≈ 6 825 869 | 6 178 310 | ≈ 0 | ≈ 0.0881 | 0.0881 | 248.19 | 246.59 |
| Dijkstra_loss | 121.3 | ≈ 119.7 | 105.2 | ≈ 6 885 420 | 6 052 650 | ≈ 0 | ≈ 0.1187 | 0.1187 | 351.52 | 357.23 |
| Dijkstra_bw | 121.3 | ≈ 119.7 | 119.7 | ≈ 6 739 636 | 6 739 636 | ≈ 0 | ≈ 0.0000 | 0.0000 | 0.25 | 0.22 |
| Dijkstra_comp | 121.3 | ≈ 118.8 | 81.2 | ≈ 6 925 767 | 4 728 900 | ≈ 1 | ≈ 0.3125 | 0.3125 | 619.17 | 654.58 |
| DRSIR one-hot + chaud* | 121.3 | 118.9 | 118.7 | 8 101 783 | 8 084 905 | 0 | 0.0019 | 0.0019 | 13.99 | 13.81 |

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
| Stretch moyen | DRSIR one-hot + chaud* | -7.5 | — |
| Délai moyen des liens | RSIR | +22.1 | 24 |
| Délai moyen des liens | Dijkstra_delay | +45.3 | 57 |
| Délai moyen des liens | Dijkstra_loss | +51.8 | 36 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×21 plus haut | 33 |
| Délai moyen des liens | Dijkstra_comp | +74.3 | 54 |
| Délai moyen des liens | DRSIR one-hot* | DRSIR ×4 plus haut | — |
| Délai moyen des liens | DRSIR one-hot + chaud* | DRSIR ×14 plus haut | — |
| Taux de perte moyen | RSIR | +67.1 | 10 |
| Taux de perte moyen | Dijkstra_delay | +50.9 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_loss | +82.1 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_bw | -39.3 | 36 (groupe) |
| Taux de perte moyen | Dijkstra_comp | +86.4 | 36 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | -21.5 | — |
| Taux de perte moyen | DRSIR one-hot + chaud* | -56.2 | — |
| Débit moyen des liens | RSIR | +4.4 | au plus 13 |
| Débit moyen des liens | Dijkstra_delay | -12.0 | au plus 36 |
| Débit moyen des liens | Dijkstra_loss | -12.7 | au plus 34 |
| Débit moyen des liens | Dijkstra_bw | -31.6 | au plus 25 |
| Débit moyen des liens | Dijkstra_comp | -15.0 | au plus 40 |
| Débit moyen des liens | DRSIR one-hot* | -3.3 | — |
| Débit moyen des liens | DRSIR one-hot + chaud* | -1.1 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 24 % plus bas ; nous : +22.1 % (7.516 ms contre 9.651 ms, même sens que l'article).

## GÉANT 23 nœuds (Fig. 4)

Matrices : TM-00, TM-05, TM-08, TM-11, TM-15, TM-21. Échelle `traffic.scale` = 1.0 (capacités et trafic multipliés ensemble). Trafic offert : 71.6 à 126.9 Mbit/s. Figure : `fig_geant23.png`.

Colonne « Routes changées » : nombre moyen de paires (sur 506) dont le chemin change à chaque cycle.

### Les quatre métriques de l'article (vue du contrôleur)

Moyennes sur les liens orientés et sur les cycles mesurés, comme dans l'article : stretch = nombre de sauts du chemin choisi / nombre de sauts du plus court chemin (Dijkstra en sauts), moyenne sur les paires ; délai = délai moyen **des liens** (LLDP et écho, file d'attente comprise) ; perte = perte moyenne des liens ; débit = débit moyen **des liens** (octets transmis par port).

| Algorithme | Stretch | Délai moyen des liens (ms) | Perte moyenne des liens | Débit moyen des liens (Mbit/s) | t_lear (s) | Routes changées |
|---|---|---|---|---|---|---|
| DRSIR | 1.573 | 42.539 | 0.0081 | 4.796 | 0.833 | 383 |
| DRSIR one-hot* | 1.414 | 1.404 | 0.0048 | 4.520 | 5.866 | 347 |
| RSIR | 1.767 | 0.417 | 0.0077 | 5.660 | 0.372 | 452 |
| Dijkstra_delay | 1.192 | 7.366 | 0.0102 | 4.061 | 0.002 | 154 |
| Dijkstra_loss | 1.385 | 1.786 | 0.0124 | 4.349 | 0.001 | 347 |
| Dijkstra_bw | 1.068 | 0.051 | 0.0041 | 3.500 | 0.001 | 160 |
| Dijkstra_comp | 1.626 | 0.565 | 0.0098 | 5.239 | 0.002 | 413 |
| DRSIR one-hot + chaud* | 1.832 | 0.900 | 0.0056 | 5.686 | 6.890 | 285 |

### Bout en bout (récepteurs)

Fenêtre : toute la durée du trafic (préchauffage compris). Offert = somme des débits de la matrice ; émis = ce que les émetteurs udpgen ont réellement produit (démarrage 0,5 s après les récepteurs, léger retard de l'émetteur quand la machine est chargée) ; reçu = paquets reçus × 1470 octets / durée. Paquets émis = paquets dus par le seau à jetons de l'émetteur (compteurs `sent_h*.json`) ; un flux qui ne reçoit rien compte pour 100 % de perte. Les unités sans compteurs d'émission (campagne v2, avant leur ajout) ont des valeurs **estimées**, marquées ≈ : max_seq + 1 pour un flux reçu, débit × durée pour un flux sans réception. « Perte e2e (séquences, v2) » est l'ancienne colonne (trous de séquence entre le premier et le dernier paquet reçu ; un flux sans réception y est absent). Flux sans réception : flux ayant émis au moins un paquet sans en recevoir aucun (les flux dont le débit ne remplit jamais un paquet de 1470 octets ne sont pas comptés).

| Algorithme | Offert (Mbit/s) | Émis (Mbit/s) | Reçu (Mbit/s) | Paquets émis | Paquets reçus | Flux sans réception | Perte e2e (émis) | Perte e2e (séquences, v2) | Délai e2e par paquet (ms) | Délai e2e moyen des flux (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| DRSIR | 100.6 | ≈ 99.5 | 98.3 | ≈ 5 669 834 | 5 600 433 | ≈ 0 | ≈ 0.0128 | 0.0128 | 41.35 | 97.26 |
| DRSIR one-hot* | 100.6 | ≈ 99.6 | 99.6 | ≈ 5 940 546 | 5 939 488 | ≈ 0 | ≈ 0.0002 | 0.0002 | 1.99 | 1.79 |
| RSIR | 100.6 | ≈ 99.5 | 99.3 | ≈ 5 647 318 | 5 640 649 | ≈ 1 | ≈ 0.0010 | 0.0010 | 5.53 | 3.55 |
| Dijkstra_delay | 100.6 | ≈ 99.6 | 99.3 | ≈ 5 693 811 | 5 674 413 | ≈ 1 | ≈ 0.0028 | 0.0028 | 12.36 | 34.20 |
| Dijkstra_loss | 100.6 | ≈ 99.6 | 96.5 | ≈ 5 806 172 | 5 623 802 | ≈ 3 | ≈ 0.0341 | 0.0341 | 41.07 | 61.22 |
| Dijkstra_bw | 100.6 | ≈ 99.5 | 99.5 | ≈ 5 679 186 | 5 679 185 | ≈ 1 | ≈ 0.0000 | 0.0000 | 0.16 | 0.25 |
| Dijkstra_comp | 100.6 | ≈ 99.6 | 99.3 | ≈ 5 719 002 | 5 698 468 | ≈ 0 | ≈ 0.0030 | 0.0030 | 9.53 | 5.74 |
| DRSIR one-hot + chaud* | 100.6 | 98.6 | 98.6 | 5 989 128 | 5 988 610 | 0 | 0.0001 | 0.0001 | 1.80 | 4.44 |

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
| Stretch moyen | DRSIR one-hot + chaud* | +14.1 | — |
| Délai moyen des liens | RSIR | DRSIR ×102 plus haut | 14 |
| Délai moyen des liens | Dijkstra_delay | DRSIR ×6 plus haut | 43 |
| Délai moyen des liens | Dijkstra_loss | DRSIR ×24 plus haut | 59 |
| Délai moyen des liens | Dijkstra_bw | DRSIR ×832 plus haut | 25 |
| Délai moyen des liens | Dijkstra_comp | DRSIR ×75 plus haut | 15 |
| Délai moyen des liens | DRSIR one-hot* | DRSIR ×30 plus haut | — |
| Délai moyen des liens | DRSIR one-hot + chaud* | DRSIR ×47 plus haut | — |
| Taux de perte moyen | RSIR | -6.1 | 17 |
| Taux de perte moyen | Dijkstra_delay | +20.5 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_loss | +34.2 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_bw | -97.3 | 51 (groupe) |
| Taux de perte moyen | Dijkstra_comp | +16.7 | 51 (groupe) |
| Taux de perte moyen | DRSIR one-hot* | -67.7 | — |
| Taux de perte moyen | DRSIR one-hot + chaud* | -44.3 | — |
| Débit moyen des liens | RSIR | +15.3 | 20 |
| Débit moyen des liens | Dijkstra_delay | -18.1 | 18 |
| Débit moyen des liens | Dijkstra_loss | -10.3 | 33 |
| Débit moyen des liens | Dijkstra_bw | -37.0 | 18 |
| Débit moyen des liens | Dijkstra_comp | +8.5 | 30 |
| Débit moyen des liens | DRSIR one-hot* | -6.1 | — |
| Débit moyen des liens | DRSIR one-hot + chaud* | +15.7 | — |

**Point clé (délai DRSIR vs RSIR)** : article, DRSIR 14 % plus bas ; nous : DRSIR ×102 plus haut (42.539 ms contre 0.417 ms, **sens contraire** à l'article).

## Réaction à un changement de topologie (section V-E-4)

Moyennes sur les pannes (sens « panne »). Figure : `fig_reaction.png`.

t_proc = calcul des k chemins (Processing Module). t_inst = installation complète, **lecture des compteurs (t_snap) comprise** ; t_inst − t_snap = envoi des règles et barrières. Total = t_chad + t_proc + t_lear + t_inst + délai de lecture du document de routes (quelques ms). Délais d'attente du snapshot : nombre de réactions où au moins un commutateur n'a pas répondu en 0,5 s.

| Topologie | Algorithme | n | t_chad | t_proc (k chemins) | t_lear | t_snap | t_inst − t_snap | t_inst | Total | Bout en bout | Snapshot hors délai | Article (t_chad + t_lear + t_inst = total) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| ba48 | DRSIR | 5 | 0.029 | 2.010 | 0.911 | 0.626 | 2.009 | 2.635 | 5.681 | 5.791 | 0 / 5 | 1.0 + 7.2 + 1.6 = 9.8 s |
| ba48 | RSIR | 5 | 0.039 | 1.943 | 0.786 | 0.536 | 0.823 | 1.359 | 4.178 | 4.294 | 0 / 5 | 1.0 + 4.7 + 1.6 = 7.3 s |
| geant23 | DRSIR | 5 | 0.020 | 0.553 | 0.634 | 0.119 | 0.269 | 0.388 | 1.608 | 1.657 | 0 / 5 | 1.0 + 5.3 + 1.6 = 7.9 s |
| geant23 | RSIR | 5 | 0.018 | 0.437 | 0.220 | 0.111 | 0.204 | 0.316 | 1.062 | 1.099 | 0 / 5 | 1.0 + 2.8 + 1.6 = 5.4 s |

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
