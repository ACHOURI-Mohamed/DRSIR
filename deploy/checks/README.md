# Vérifications du déploiement Docker (diagnostic, hors résultats du projet)

Mesures faites le 4 décembre 2026 sur la machine de mesure (Linux 6.18, 12 cœurs), conteneur `drsir-mininet`
dans son propre espace de noms réseau. Elles ne valident que l'empaquetage : aucun résultat de `docs/results/`
n'en provient.

| Fichier | Commande |
|---|---|
| `datapath-debug8-kernel.json`, `datapath-debug8-user.json` | `docker/datapath_check.py` : 24 flux UDP (les 12 liens de debug8, deux sens) à 0,8× et 1,5× la capacité |
| `validate-debug8-kernel.json`, `validate-debug8-user.json` | `python -m drsir.experiments.validate_mininet` (6 contrôles de la phase 4, inchangés) |

`kernel` : chemin de données OVS du noyau de l'hôte (celui de tous nos résultats).
`user` : `OVS_DATAPATH=user`, OVS en espace utilisateur (`datapath_type=netdev`), repli pour les hôtes sans
module `openvswitch` (Docker Desktop / WSL2). Voir DEPLOIEMENT.md.
| `reaction-geant23-drsir-docker-kernel.json` | 5 pannes + 5 rétablissements (liens de la campagne), GÉANT, DRSIR, TM-11, mode noyau |
| `dashboard-sim-*.png`, `dashboard-mininet-live.png` | captures du tableau de bord (Playwright, Chromium sans tête) |

Comparaison GÉANT, TM-11, Dijkstra (sauts), 10 cycles, noyau / utilisateur : débit moyen des liens identique
(4,16 à 4,18 Mbit/s), perte comparable, délai moyen des liens mesuré 0,00 à 0,03 ms / 0,49 à 0,96 ms, CPU 56 % /
140 % (journaux du processus de connaissance, non conservés).
