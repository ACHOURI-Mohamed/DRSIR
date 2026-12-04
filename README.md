# DRSIR : routage SDN par apprentissage par renforcement profond

DRSIR est une méthode de routage pour les réseaux définis par logiciel (SDN) : un agent DQN choisit, pour chaque
paire de commutateurs, un chemin parmi k candidats à partir de l'état mesuré des liens.
Ce dépôt en contient une implémentation complète, émulée sur Mininet avec un contrôleur Ryu, un tableau de bord
web, et la reproduction de l'évaluation de l'article (Casas-Velasco et al., IEEE TNSM, 2021).

## Contexte

- Module : Réseaux haut débit, 4e année Réseaux informatiques et Télécommunications (RT4).
- Établissement : INSAT (Institut National des Sciences Appliquées et de Technologie), Université de Carthage.
- Enseignant : M. Kamel Karoui.
- Équipe : Meryem Karoui, Mariem Ouertani, Tesnime Jamali, Eya Bargouth, Mohamed Achouri, Youssef Belabed,
  Lina Mahfoudhi.
- Année universitaire 2026-2027.

Le point de départ est notre rapport de conception
([`docs/livrables/rapport_conception.pdf`](docs/livrables/rapport_conception.pdf)). Le rapport de réalisation
et la présentation sont dans [`docs/livrables/`](docs/livrables/).

## Architecture

Cinq modules, comme dans l'article et dans notre rapport :

| Module | Rôle | Code |
|---|---|---|
| Topology | réseau émulé (Mininet, Open vSwitch) ou simulé, génération du trafic | `drsir/topology/` |
| Monitoring | découverte des liens, statistiques des ports et des règles, délais (LLDP, écho), pannes | `drsir/monitoring/` |
| Processing | métriques des liens et des k = 20 chemins de chaque paire | `drsir/processing/` |
| Routing | agent DQN (Algorithme 1 de l'article) et algorithmes de comparaison | `drsir/routing/`, `drsir/baselines/` |
| Installation | installation des règles OpenFlow, sans boucle ni trou noir | `drsir/installation/` |

Trois dépôts de données, écrits de façon atomique dans `runs/<exécution>/repos/` : *Network Data* (mesures
brutes), *Path-state* (métriques des liens et des chemins) et *Routing Paths* (chemins choisis).

Quatre processus :

```
 root                          sans privilèges                  sans privilèges
┌──────────────────────┐ OF1.3 ┌────────────────────────┐       ┌──────────────────────────┐
│ Plan de données      │◄─────►│ Contrôleur Ryu         │       │ Processus de connaissance│
│ Mininet + OVS        │       │ Monitoring             │       │ Processing + Routing     │
│ trafic, API locale   │       │ Installation           │       │ (agent DQN, RSIR,        │
└──────────▲───────────┘       └───────────┬────────────┘       │  Dijkstra)               │
           │ actions autorisées            │                    └────────────┬─────────────┘
┌──────────┴───────────┐                   │      dépôts de données         │
│ Tableau de bord      │◄──────────────────┴──── network_data, path_state, ◄┘
│ 127.0.0.1:8050       │                         routing_paths
└──────────────────────┘
```

Un backend simulé (modèle fluide, sans droits root) peut remplacer le plan de données et le contrôleur ; le reste
du code est le même. Détails : [`docs/architecture.md`](docs/architecture.md) et
[`docs/sim_model.md`](docs/sim_model.md).

## Résultats principaux

Campagne standard v2 sur Mininet (émulation, pas simulation) : 6 matrices de trafic par topologie réparties sur
la journée, 10 cycles mesurés de 10 s. La perte et le délai de bout en bout sont mesurés aux récepteurs ; les
routes changées sont le nombre moyen de paires dont le chemin change à chaque cycle. L'astérisque marque notre
amélioration, hors article.

| Algorithme | GÉANT 23 nœuds : perte e2e | délai e2e (ms) | routes changées (sur 506) | BA 48 nœuds : perte e2e | délai e2e (ms) | routes changées (sur 2 256) |
|---|---|---|---|---|---|---|
| DRSIR | 1,28 % | 41,3 | 383 | 1,34 % | 90,0 | 1 978 |
| DRSIR one-hot* | 0,02 % | 2,0 | 347 | 0,68 % | 30,7 | 1 680 |
| DRSIR one-hot + démarrage à chaud* | 0,01 % | 1,8 | 285 | 0,19 % | 14,0 | 916 |
| RSIR | 0,10 % | 5,5 | 452 | 5,59 % | 179,5 | 2 127 |
| Dijkstra_delay | 0,28 % | 12,4 | 154 | 8,81 % | 248,2 | 1 160 |
| Dijkstra_loss | 3,41 % | 41,1 | 347 | 11,87 % | 351,5 | 2 015 |
| Dijkstra_bw | 0,00 % | 0,2 | 160 | 0,00 % | 0,3 | 509 |
| Dijkstra_comp | 0,30 % | 9,5 | 413 | 31,25 % | 619,2 | 2 175 |

Temps de réaction à une panne de lien sur Mininet (moyennes de 5 pannes et 5 rétablissements, en secondes) :

| Topologie | Agent | Détection | k chemins | Apprentissage | Installation | Total | Article |
|---|---|---|---|---|---|---|---|
| GÉANT | DRSIR | 0,02 | 0,55 | 0,63 | 0,39 | 1,61 | 7,9 |
| GÉANT | RSIR | 0,02 | 0,44 | 0,22 | 0,32 | 1,06 | 5,4 |
| BA-48 | DRSIR | 0,03 | 2,01 | 0,91 | 2,64 | 5,68 | 9,8 |
| BA-48 | RSIR | 0,04 | 1,94 | 0,79 | 1,36 | 4,18 | 7,3 |

Ce qu'il faut retenir :
- Avec un seul neurone d'entrée (l'indice de la paire), l'agent de l'article choisit presque le même indice de
  chemin pour toutes les paires. Un codage one-hot de l'état corrige l'essentiel de ce défaut.
- À ce niveau de charge, Dijkstra pondéré par la bande disponible (Dijkstra_bw) est le meilleur sur les deux
  topologies.
- Les réactions sont plus rapides que dans l'article, surtout parce que la panne est détectée par un message
  OpenFlow immédiat.

Toutes les métriques de l'article (stretch, délai, perte, débit des liens), les figures et les autres campagnes
sont dans [`docs/results/`](docs/results/) ; la synthèse de cette campagne est
[`docs/results/campaign-standard-mininet-v2/RESULTATS.md`](docs/results/campaign-standard-mininet-v2/RESULTATS.md).
L'analyse complète est dans le rapport de réalisation
([`docs/livrables/rapport/DRSIR_rapport_realisation.pdf`](docs/livrables/rapport/DRSIR_rapport_realisation.pdf)).

## Prérequis

- **Émulation Mininet** : Linux avec `apt` (installation native testée sur Kali Linux 2026.1, noyau 6.18 ; image
  Docker sur Ubuntu 24.04), droits root pour l'installation et pour le plan de données. Conseillé : 4 cœurs et
  8 Go de RAM (mesures faites sur 12 fils et 30 Go). Il faut `git`, `curl`, `make` et
  [`uv`](https://docs.astral.sh/uv/).
- **Windows et macOS** : Docker Desktop. Le mode simulé y fonctionne ; l'émulation Mininet demande un noyau
  Linux (une machine virtuelle Linux sous Windows).
- Internet une fois, pour télécharger les données tierces.

## Installation native (Linux)

```bash
git clone https://github.com/ACHOURI-Mohamed/DRSIR.git && cd DRSIR

# uv, s'il n'est pas installé (gestionnaire d'environnements Python), puis recharger le PATH
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"

# 1. Mininet et Open vSwitch (root, une seule fois)
sudo bash scripts/install_system.sh

# 2. Environnements Python, sans root : .venv-ryu (Python 3.9, Ryu) et .venv (Python 3.12, PyTorch CPU)
make install-user

# 3. Données tierces : topologies et matrices de trafic, converties dans data/
make data

# 4. Vérification (sans root)
make test
```

Seul le démon du plan de données tourne en root : Mininet crée des espaces de noms réseau, des paires veth, des
files `tc` et des ponts Open vSwitch. Le démon n'écoute que sur 127.0.0.1 et n'accepte qu'une liste fixe
d'actions, authentifiées par un jeton.

## Installation avec Docker (Windows, macOS, Linux)

```bash
bash scripts/docker-demo.sh sim                                   # Linux, macOS
powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 sim   # Windows
```

Puis ouvrir http://127.0.0.1:8050. Les images se construisent localement et ne doivent pas être publiées (elles
contiennent les données tierces converties). Modes disponibles selon la machine, installation sans Internet et
dépannage : [`DEPLOIEMENT.md`](DEPLOIEMENT.md).

## Lancer la démonstration

```bash
# Terminal 1 : plan de données (laisser ouvert ; Ctrl-C l'arrête et nettoie Mininet)
sudo bash scripts/dataplane.sh

# Terminal 2 : contrôleur, processus de connaissance, trafic et tableau de bord
make demo            # GÉANT 23 nœuds, heure de pointe (TM-11), DRSIR
# ouvrir http://127.0.0.1:8050
make stop
```

| Commande | Effet |
|---|---|
| `make demo` | Mininet, GÉANT, TM-11, DRSIR |
| `make demo-ba48` | Mininet, Barabási-Albert 48 nœuds, TM-10, DRSIR |
| `make demo-sim`, `make demo-ba48-sim` | la même chose sur le simulateur, sans root |
| `make start BACKEND=sim\|mininet TOPO=debug8\|geant23\|ba48 ALGO=... TM=TM-HH` | combinaison au choix |
| `make stop`, `make status` | arrêt, état des processus |

Algorithmes : `drsir`, `drsir_onehot`, `rsir`, `dijkstra_hops`, `dijkstra_delay`, `dijkstra_loss`,
`dijkstra_bw`, `dijkstra_comp`. Tous les paramètres sont dans `config/default.yaml` et se surchargent avec
`--set section.clé=valeur`.

Le tableau de bord montre la topologie avec l'utilisation des liens, les mesures de chaque lien, les k chemins
d'une paire avec leur coût et leur valeur Q, l'entraînement de l'agent à chaque cycle, les courbes de délai, de
perte et de débit, et le détail du temps de réaction après une panne. On peut y mettre un lien en panne, changer
d'algorithme ou de matrice de trafic. L'onglet « Résultats » affiche les campagnes. Le scénario de démonstration
pas à pas est dans [`docs/livrables/README_DEMO.md`](docs/livrables/README_DEMO.md).

## Tests et reproduction des campagnes

```bash
make test                                              # 77 tests, sans root, environ 15 s
make campaign PROFILE=quick BACKEND=sim                # campagne courte sur le simulateur
make campaign PROFILE=standard BACKEND=mininet         # campagne standard sur Mininet (plan de données lancé)
uv run python -m drsir.experiments.campaign run --profile full --backend sim --jobs 6 --yes
```

Durées mesurées sur la machine de mesure :

| Campagne | Backend | Unités | Durée |
|---|---|---|---|
| quick | Mininet | 32 | 33 min |
| standard | Mininet | 88 | 3 h 32 |
| standard | simulateur | 88 | 24 min |
| full | simulateur (`--jobs 6`) | 244 | 1 h 17 |
| full | Mininet | 244 | non lancée (environ 21 h estimées) |

Une campagne reprend là où elle s'est arrêtée. Ses résultats vont dans `runs/campaign-<profil>-<backend>/`
(`RESULTATS.md`, tableaux CSV, figures). Ne rien lancer d'autre pendant une campagne Mininet : la charge de la
machine fausse les temps de réaction.

Autres expériences :

| Commande | Contenu |
|---|---|
| `uv run python -m drsir.experiments.sweep --topology geant23` | balayage des hyperparamètres (Fig. 2) |
| `uv run python -m drsir.experiments.validate_mininet` | validation des mesures sur Mininet (debug8) |
| `uv run python -m drsir.experiments.closed_loop --backend mininet --topology geant23 --algorithm drsir --tm TM-11 --cycles 6 --failures 3` | boucle fermée et pannes |
| `uv run python -m drsir.experiments.load_sweep run --jobs 6` | balayage de charge, simulateur |
| `uv run python -m drsir.experiments.investigate traffic\|dqn\|simcheck\|churn\|bias\|reaction\|mininet-ab` | diagnostics |

## Organisation du code

```
drsir/
  topology/      réseau : conventions (model.py), Mininet, démon root, trafic (udpgen.py), simulateur
  monitoring/    application Ryu de mesure (ryu_monitor.py)
  processing/    PathStateProcessor (path_state.py)
  routing/       QNetwork, ReplayMemory, ExplorationPolicy, Environment, DQNAgent, RoutingModule
  baselines/     Dijkstra (5 variantes) et RSIR
  installation/  application Ryu d'installation des règles (ryu_install.py)
  knowledge/     processus de connaissance (hors de Ryu)
  repositories/  dépôts de données atomiques, série temporelle SQLite
  dashboard/     tableau de bord (FastAPI, HTML/JS, bibliothèques locales)
  experiments/   balayage Fig. 2, validation, boucle fermée, campagnes, diagnostics
  launcher.py    démarrage et arrêt de la pile
config/          paramètres (default.yaml), profils de campagne, topologie de test debug8
scripts/         installation, données, plan de données, Docker
docker/          images Docker (simulateur, Mininet)
deploy/results/  copie des résultats de campagne pour le tableau de bord sous Docker
tests/           tests sans root
docs/            architecture, écarts, correspondance rapport-code, résultats, livrables
```

## Écarts avec l'article

Plusieurs points ne sont pas précisés dans l'article ; nous les avons fixés en lisant le code des auteurs, et
chaque choix reste configurable. Les principaux écarts : la topologie à 48 nœuds a 92 liens (celle des auteurs)
et non 60 ; les matrices GÉANT viennent du jeu public TOTEM ; le trafic est calibré par une règle commune aux
deux topologies ; deux défauts du code des auteurs sont corrigés (réseau cible jamais mis à jour, cible de RSIR) ;
sur Mininet, la perte se mesure avec les compteurs des règles, car les compteurs de ports ne voient pas les pertes
dans les files. La liste complète, justifiée et chiffrée, est dans [`docs/ecarts.md`](docs/ecarts.md), et
[`docs/correspondance.md`](docs/correspondance.md) relie chaque section de notre rapport au code.

## Outils utilisés

- Émulation : Mininet 2.3, Open vSwitch, `tc` (HTB, netem).
- Contrôleur SDN : Ryu 4.34 (OpenFlow 1.3), Python 3.9.
- Apprentissage : PyTorch (CPU), NumPy ; graphes et k plus courts chemins : NetworkX.
- Tableau de bord : FastAPI, Uvicorn, Cytoscape.js, uPlot ; figures : Matplotlib, pandas.
- Environnements et dépendances : uv ; tests : pytest ; déploiement : Docker, Docker Compose.
- Un assistant de programmation par IA (Claude Code, d'Anthropic) a été utilisé pendant le développement, pour
  écrire du code, des tests et de la documentation ; les choix de conception et la validation des résultats
  relèvent de l'équipe.

## Références, crédits et licence

- D. M. Casas-Velasco, O. M. Caicedo Rendon, N. L. S. da Fonseca, « DRSIR: A Deep Reinforcement Learning Approach
  for Routing in Software-Defined Networking », IEEE Transactions on Network and Service Management, 2021,
  DOI 10.1109/TNSM.2021.3132491.
- Code des auteurs : github.com/danielaCasasv/DRSIR-DRL-routing-approach-for-SDN et
  github.com/danielaCasasv/RSIR-Reinforcement-Learning-and-SDN-Intelligent-Routing.
- Matrices GÉANT : S. Uhlig, B. Quoitin, S. Balon, J. Lepropre, « Providing public intradomain traffic matrices to
  the research community », ACM SIGCOMM CCR 36(1), 2006 (projet TOTEM).
- Bibliothèques JavaScript incluses (licence MIT) : Cytoscape.js 3.30.2, uPlot 1.6.31.

**Données tierces.** Les dépôts des auteurs n'ont pas de licence et les matrices TOTEM ne sont pas
redistribuées ici. Rien n'en est versionné : `scripts/fetch_data.sh` (`make data`) les télécharge dans
`third_party/` et convertit ce qui est utile dans `data/`, deux dossiers ignorés par git. Le code de ce dépôt a
été écrit indépendamment.

**Notre code.** Le code, la documentation et les résultats de ce dépôt sont l'œuvre de l'équipe. Aucune licence
n'est encore choisie : tous droits réservés.
