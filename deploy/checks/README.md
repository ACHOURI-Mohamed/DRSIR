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
