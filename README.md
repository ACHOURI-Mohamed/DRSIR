# DRSIR : routage intelligent SDN par apprentissage par renforcement profond

Implémentation complète de **DRSIR** (*Deep Reinforcement Learning and Software-Defined Networking Intelligent
Routing*, Casas-Velasco, Caicedo Rendon et da Fonseca, IEEE TNSM, DOI 10.1109/TNSM.2021.3132491), réalisée à
partir de notre rapport de conception (`TP_Rx_Haut_Débit.pdf`).

Projet INSAT, RT4, module « Réseaux haut débit » (enseignant : M. Karoui Kamel).

Contenu :
- les cinq modules (Topology, Monitoring, Processing, Routing, Installation) et les trois dépôts de données ;
- l'agent DQN (Algorithme 1) et les six algorithmes de comparaison (RSIR et quatre variantes de Dijkstra, plus
  Dijkstra en nombre de sauts comme référence du stretch) ;
- deux backends : **Mininet** (émulation réelle, source des résultats) et **sim** (simulateur fluide, sans
  droits root, pour le développement, les tests et le secours en démonstration) ;
- un tableau de bord web local, et la reproduction de l'évaluation de l'article (Fig. 2, 4, 5, 6 et temps de
  réaction).

Tout écart par rapport à l'article ou au rapport est listé dans [`docs/ecarts.md`](docs/ecarts.md).
La correspondance entre les sections du rapport et le code est dans [`docs/correspondance.md`](docs/correspondance.md).

## 1. Installation

Testé sur Kali Linux 2026.1 (noyau 6.18), Ryzen 5 5600H, 30 Go de RAM. Il faut `git`, `curl` et
[`uv`](https://docs.astral.sh/uv/).

```bash
git clone <ce dépôt> DRSIR && cd DRSIR

# 1. Paquets système : Mininet, Open vSwitch (root, une seule fois)
sudo bash scripts/install_system.sh

# 2. Environnements Python (sans root) :
#    .venv-ryu  Python 3.9 + Ryu 4.34 (contrôleur)
#    .venv      Python 3.12 + PyTorch CPU, FastAPI... (agent, simulateur, tableau de bord, tests)
bash scripts/install_user.sh

# 3. Données tierces (Internet nécessaire une fois) : topologies et matrices de trafic converties dans data/
make data

# 4. Vérification (sans root)
make test
```

**Pourquoi root ?** Mininet crée des espaces de noms réseau, des paires veth, des files `tc` et des ponts
Open vSwitch. Ces opérations sont regroupées dans un seul processus, le *démon du plan de données*
(`scripts/dataplane.sh`). Il n'écoute que sur 127.0.0.1:8051 et n'accepte qu'une liste fixe d'actions :
- démarrer ou arrêter une topologie ;
- mettre un lien en panne ou le rétablir ;
- démarrer ou arrêter du trafic ;
- lancer ping ou dump-flows.

Chaque requête doit porter un jeton lisible par l'utilisateur seul. Le reste (contrôleur Ryu, agent, tableau
de bord) tourne sans privilèges.

## 2. Utilisation

```bash
# Terminal 1 : plan de données (laisser ouvert ; Ctrl-C l'arrête et nettoie Mininet)
sudo bash scripts/dataplane.sh

# Terminal 2 : toute la pile (contrôleur Ryu + processus de connaissance + trafic + tableau de bord)
make start BACKEND=mininet TOPO=geant23 ALGO=drsir TM=TM-11
# puis ouvrir http://127.0.0.1:8050
make stop
```

| Commande | Effet |
|---|---|
| `make demo` | Mininet, GÉANT 23 nœuds, heure de pointe (TM-11), DRSIR, tableau de bord |
| `make demo-sim` | la même chose sur le simulateur (aucun droit root) |
| `make start BACKEND=sim\|mininet TOPO=debug8\|geant23\|ba48 ALGO=... TM=TM-HH` | pile complète au choix |
| `make stop` / `make status` | arrêt / état des processus |
| `make campaign PROFILE=quick\|standard\|full BACKEND=sim\|mininet` | campagne d'évaluation (reprend là où elle s'est arrêtée) |
| `uv run python -m drsir.experiments.sweep --topology geant23` | balayage des hyperparamètres (Fig. 2) |
| `uv run python -m drsir.experiments.validate_mininet` | validation des mesures sur Mininet (debug8) |
| `uv run python -m drsir.experiments.closed_loop --backend mininet --failures 3` | boucle fermée et pannes |
| `uv run python -m drsir.experiments.investigate traffic\|dqn\|simcheck\|churn\|bias\|reaction\|mininet-ab\|e2e-check` | diagnostics (`docs/results/investigation`, `docs/ecarts.md` sections 8 et 9) |
| `uv run python -m drsir.experiments.load_sweep run --jobs 6` | balayage de charge 0,5× à 2× à l'heure de pointe, **simulateur** (`docs/results/load-sweep-sim`) |

Algorithmes : `drsir`, `drsir_onehot` (notre amélioration), `drsir_onehot_warm` (one-hot + démarrage à chaud,
variante de campagne), `rsir`, `dijkstra_hops`, `dijkstra_delay`,
`dijkstra_loss`, `dijkstra_bw`, `dijkstra_comp`. Tous les paramètres sont dans `config/default.yaml`.
On peut les surcharger avec `--set section.clé=valeur`.

Chaque exécution écrit dans `runs/<date>-<backend>-<topologie>-<algorithme>/` :
- `config.resolved.json` : la configuration complète ;
- `repos/` : les trois dépôts (`network_data.json`, `path_state.json`, `routing_paths.json`), les événements,
  les réactions et la série temporelle `timeseries.sqlite` ;
- `logs/` : les journaux des processus.

## 3. Scénario de démonstration (environ 5 minutes)

**Avant la séance :**
1. Lancer `sudo bash scripts/dataplane.sh` (terminal 1), puis `make demo` (terminal 2).
2. Ouvrir http://127.0.0.1:8050 en plein écran.
3. Attendre deux ou trois cycles (30 s).

| Temps | Action | Ce qu'il faut montrer |
|---|---|---|
| 0:00 | En-tête et tuiles | Badge **MININET**, topologie GÉANT (23 nœuds, 37 liens), trafic TM-11 (≈ 127 Mbit/s, 459 flux). Le cycle avance toutes les 10 s (t_mon). Les tuiles affichent délai, perte, débit, stretch, t_lear et t_inst. |
| 0:45 | Cliquer un lien foncé (souvent un lien à 1,55 Mbit/s) | Utilisation, bande disponible, délai et perte, dans chaque sens : c'est la sortie du Processing Module. |
| 1:30 | Cliquer le nœud 1, puis le nœud 14 | Chemin installé (orange), plus court chemin (pointillés), et les k = 20 candidats avec leurs métriques, leur coût R et leur valeur Q. |
| 2:15 | Panneau « Agent » | Coût par épisode de l'entraînement du cycle : 40 épisodes de 30 pas, ε jusqu'à 0,05, en ≈ 0,6 s. |
| 2:45 | Cliquer un lien chargé, puis « Mettre le lien en panne » | Le lien passe en pointillés rouges. Le panneau « Réaction » mesure détection + apprentissage + installation (≈ 1,2 s de bout en bout, contre 7,9 s dans l'article). Le journal affiche les événements. Puis « Rétablir le lien ». |
| 3:45 | Menu « Algorithme » : RSIR, puis Dijkstra_bw | Repère violet sur les courbes au changement ; le stretch et le délai évoluent. |
| 4:30 | Onglet « Résultats » | Campagne Mininet : comparaison des 7 algorithmes au fil de la journée (disposition des Fig. 4 et 5), avec un sélecteur de topologie et de métrique. |

Points à défendre (détails dans `docs/ecarts.md`, section 6) :
- **Limite de la conception de l'article.** Avec un seul neurone d'entrée, le DQN choisit presque le même indice
  de chemin pour toutes les paires. Le panneau « paire » le montre : le chemin installé n'est pas celui de coût
  minimal.
- **Notre amélioration.** L'encodage one-hot (`drsir_onehot`) réduit fortement ce défaut.
- **Mesure de la perte.** Sur Mininet, la perte doit être mesurée avec les compteurs des règles : la formule des
  compteurs de ports lit 0 % sur un lien qui perd 51 %. C'est prouvé par la validation.

**En secours** (problème Mininet le jour J) : `make stop`, puis `make demo-sim`. Le badge passe à **SIMULÉ** et
un bandeau rappelle que les valeurs sont simulées.

## 4. Résultats

- `docs/results/fig2-*` : balayage des hyperparamètres (Fig. 2).
- `docs/results/phase4_validation` : validation des mesures Mininet.
- `docs/results/phase5_closed_loop` : boucle fermée et temps de réaction.
- `docs/results/campaign-*` : campagnes, avec figures et page de synthèse `RESULTATS.md`. La campagne v1
  (`campaign-standard-mininet`) utilise l'ancien agent, le calibrage du trafic des auteurs et l'ancienne
  attribution de la perte ; la v2 (`campaign-standard-mininet-v2`) les valeurs par défaut actuelles, plus la
  variante one-hot + démarrage à chaud et les temps de réaction remesurés sur machine au repos (section 9).
- `docs/results/campaign-full-sim` : campagne complète, **simulée** (toutes les heures, durées des auteurs).
- `docs/results/load-sweep-sim` : balayage de charge, **simulé**.
- `docs/results/investigation` : diagnostics de l'agent, du calibrage du trafic, des changements de routes, du
  biais de la perte et des temps de réaction (conclusions : `docs/ecarts.md`, section 8).

Toutes les figures sont régénérées à partir des données brutes enregistrées :
```bash
uv run python -m drsir.experiments.campaign report runs/campaign-<profil>-<backend>
uv run python -m drsir.experiments.sweep --replot runs/sweep-...
```

## 5. Organisation du code

```
drsir/
  topology/      model.py (conventions), mininet_net.py, dataplane_daemon.py (root), udpgen.py,
                 sim.py + sim_backend.py + sim_daemon.py (simulateur), traffic.py
  monitoring/    ryu_monitor.py (Ryu : découverte LLDP, statistiques, changements), netdata.py
  processing/    path_state.py (PathStateProcessor)
  routing/       components.py (QNetwork, ReplayMemory, ExplorationPolicy), environment.py (Environment),
                 agent.py (DQNAgent), routing_module.py (RoutingModule, Algorithme 1)
  installation/  ryu_install.py (Ryu : installation proactive)
  baselines/     dijkstra.py, rsir.py
  knowledge/     service.py, daemon.py (processus de connaissance, hors de Ryu)
  repositories/  store.py (dépôts JSON/CSV atomiques, série temporelle SQLite)
  dashboard/     app.py (FastAPI) + static/ (HTML/JS, bibliothèques locales)
  experiments/   sweep.py (Fig. 2), validate_mininet.py, closed_loop.py, campaign.py, campaign_report.py
config/          default.yaml, profiles/, topologies/debug8.yaml
scripts/         install_system.sh, install_user.sh, fetch_data.sh, dataplane.sh
tests/           tests sans root
docs/            PLAN.md, ecarts.md, correspondance.md, sim_model.md, results/
```

## 6. Dépannage

| Symptôme | Solution |
|---|---|
| `data-plane daemon not started? (no token ...)` | Lancer `sudo bash scripts/dataplane.sh` dans un autre terminal. |
| `port 6653 already in use` | Un contrôleur tourne encore : `make stop`, sinon `pkill -f ryu-manager`. |
| Reste de Mininet après un plantage | `sudo mn -c` (le démon le fait aussi à son démarrage et à son arrêt). |
| `ovs-vsctl: unix:/var/run/openvswitch/db.sock` | `sudo systemctl start openvswitch-switch`. |
| `topology 'geant23' not found` | `make data` (télécharge et convertit les données). |
| Tableau de bord « AUCUNE EXÉCUTION » | Aucune pile n'est lancée : `make start ...` ou `make demo`. |
| `SyntaxWarning` dans `ryu/lib/packet/cfm.py` | Sans conséquence (code de Ryu). |
| Machine lente pendant une campagne BA-48 | Réduire `traffic.scale` (par défaut 0,1 pour BA-48 ; il multiplie capacités et trafic). |

## 7. Sources et crédits

- **Article** : D. M. Casas-Velasco, O. M. Caicedo Rendon, N. L. S. da Fonseca, « DRSIR: A Deep Reinforcement
  Learning Approach for Routing in Software-Defined Networking », IEEE TNSM, 2021.
- **Code des auteurs** : github.com/danielaCasasv/DRSIR-DRL-routing-approach-for-SDN et
  github.com/danielaCasasv/RSIR-Reinforcement-Learning-and-SDN-Intelligent-Routing. Ces dépôts n'ont pas de
  licence : ils ne sont pas copiés ici. `scripts/fetch_data.sh` les télécharge dans `third_party/` pour en
  extraire les topologies et les matrices à 48 nœuds. Tout le code de ce dépôt a été écrit indépendamment.
- **Matrices GÉANT** : S. Uhlig, B. Quoitin, S. Balon, J. Lepropre, « Providing public intradomain traffic
  matrices to the research community », ACM CCR 36(1), 2006 (projet TOTEM).
- **Bibliothèques JavaScript embarquées** (licence MIT) : Cytoscape.js 3.30.2, uPlot 1.6.31.
- **Équipe** : Meryem Karoui, Mariem Ouertani, Tasnime Jemmali, Eya Bargouth, Mohamed Achouri, Youssef Belabed.
