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

### Avec Docker (Windows, macOS, autre machine Linux)

Pour lancer la démonstration ailleurs, sans installation : voir [`DEPLOIEMENT.md`](DEPLOIEMENT.md). Le mode
simulé tourne partout (`scripts\docker-demo.ps1 sim` sous Windows, `bash scripts/docker-demo.sh sim` sous
Linux et macOS) ; l'émulation Mininet complète demande un hôte Linux. Les images incluent nos résultats
(onglet « Résultats ») mais ne relancent aucune campagne. Elles se construisent localement et ne doivent pas
être publiées.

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
| `make demo-ba48` | Mininet, Barabási-Albert 48 nœuds, heure de pointe (TM-10), DRSIR : **scénario de démonstration** |
| `make demo-ba48-sim` | la même chose sur le simulateur (secours) |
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

Sur la topologie à 48 nœuds, avec une panne de lien et le panneau « Réaction ». (`make demo` lance la même
chose sur GÉANT 23 nœuds, plus lisible pour montrer les chemins.)

**Avant la séance :**
1. Lancer `sudo bash scripts/dataplane.sh` (terminal 1), puis `make demo-ba48` (terminal 2).
2. Ouvrir http://127.0.0.1:8050 en plein écran.
3. Attendre trois ou quatre cycles (40 s) : le premier cycle part de l'amorçage en nombre de sauts.

| Temps | Action | Ce qu'il faut montrer |
|---|---|---|
| 0:00 | En-tête et tuiles | Badge **MININET**, topologie BA 48 nœuds (92 liens de 10 Mbit/s, échelle 0,1), trafic TM-10 (≈ 145 Mbit/s, 1 568 flux, l'heure de pointe du calibrage). Le cycle avance toutes les 10 s (t_mon). Les tuiles affichent délai, perte, débit, stretch, t_lear et t_inst. |
| 0:45 | Cliquer un lien foncé | Utilisation, bande disponible, délai et perte, dans chaque sens : c'est la sortie du Processing Module. |
| 1:15 | Cliquer le nœud 1, puis le nœud 40 | Chemin installé (orange), plus court chemin (pointillés), et les k = 20 candidats avec leurs métriques, leur coût R et leur valeur Q. |
| 1:45 | Panneau « Agent » | Coût par épisode de l'entraînement du cycle : 50 épisodes de 30 pas, ε jusqu'à 0,05, en ≈ 1 s. |
| 2:15 | **Juste après le passage d'un cycle** (compteur de l'en-tête), cliquer le lien 1-3 (très chargé : le nœud 1 est le plus connecté), puis « Mettre le lien en panne » | Le lien passe en pointillés rouges, le journal affiche la détection (message OpenFlow PortStatus). |
| 2:30 | Panneau « Réaction » | Barre mesurée : détection (≈ 0,05 s), recalcul des k chemins (≈ 2 s pour 2 256 paires), apprentissage (≈ 1 s), lecture des compteurs avant installation (t_snap ≈ 0,5 s), installation des règles (≈ 0,4 à 2 s selon le nombre de paires reroutées). Total ≈ 4 à 6 s, contre 9,8 s dans l'article (barre du dessous). Le temps « bout en bout » (commande → dernière règle) est proche du total si la panne tombe entre deux cycles ; si elle tombe pendant un cycle, il faut ajouter la fin de ce cycle (jusqu'à ≈ 4 s sur 48 nœuds, vu le 29 novembre : 4,3 s de réaction, 8,2 s de bout en bout). |
| 3:15 | « Rétablir le lien » | Nouvelle réaction (sens rétablissement : la détection attend le retour de la sonde LLDP dans les deux sens). |
| 3:45 | Menu « Algorithme » : RSIR, puis Dijkstra_bw | Repère violet sur les courbes au changement ; le stretch et le délai évoluent. |
| 4:30 | Onglet « Résultats » | Campagne Mininet v2 : comparaison des algorithmes au fil de la journée (disposition des Fig. 4 et 5), avec un sélecteur de topologie et de métrique, y compris la variante one-hot + démarrage à chaud. |

Points à défendre (détails dans `docs/ecarts.md`, sections 6, 8 et 9) :
- **Limite de la conception de l'article.** Avec un seul neurone d'entrée, le DQN choisit presque le même indice
  de chemin pour toutes les paires. Le panneau « paire » le montre : le chemin installé n'est pas celui de coût
  minimal.
- **Notre amélioration.** L'encodage one-hot (`drsir_onehot`), surtout avec démarrage à chaud
  (`drsir_onehot_warm`), réduit fortement ce défaut et les changements de routes.
- **Mesure de la perte.** Sur Mininet, la perte doit être mesurée avec les compteurs des règles : la formule des
  compteurs de ports lit 0 % sur un lien qui perd 51 %. C'est prouvé par la validation. La vérité terrain de bout
  en bout compte tous les paquets émis : un flux qui ne reçoit rien compte pour 100 % de perte.

**En secours** (problème Mininet le jour J) : `make stop`, puis `make demo-ba48-sim` (ou `make demo-sim`). Le badge passe à **SIMULÉ** et
un bandeau rappelle que les valeurs sont simulées.

## 4. Résultats

### 4.1 Synthèse

**Campagne standard v2 sur Mininet** (`docs/results/campaign-standard-mininet-v2`, émulation réelle) : 6 matrices
par topologie réparties sur la journée, 10 cycles mesurés de 10 s, graine 1. Les quatre premières colonnes sont
les métriques de l'article, vues du contrôleur (moyennes sur les liens et les cycles) ; perte et délai e2e sont
mesurés aux récepteurs (perte = 1 − reçus / émis). * = amélioration proposée, hors article.

GÉANT 23 nœuds :

| Algorithme | Stretch | Délai moyen des liens (ms) | Perte moyenne des liens | Débit moyen des liens (Mbit/s) | Perte e2e | Délai e2e (ms) | Routes changées (sur 506) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1,57 | 42,54 | 0,81 % | 4,80 | 1,28 % | 41,3 | 383 |
| DRSIR one-hot* | 1,41 | 1,40 | 0,48 % | 4,52 | 0,02 % | 2,0 | 347 |
| DRSIR one-hot + démarrage à chaud* | 1,83 | 0,90 | 0,56 % | 5,69 | 0,01 % | 1,8 | 285 |
| RSIR | 1,77 | 0,42 | 0,77 % | 5,66 | 0,10 % | 5,5 | 452 |
| Dijkstra_delay | 1,19 | 7,37 | 1,02 % | 4,06 | 0,28 % | 12,4 | 154 |
| Dijkstra_loss | 1,39 | 1,79 | 1,24 % | 4,35 | 3,41 % | 41,1 | 347 |
| Dijkstra_bw | 1,07 | 0,05 | 0,41 % | 3,50 | 0,00 % | 0,2 | 160 |
| Dijkstra_comp | 1,63 | 0,57 | 0,98 % | 5,24 | 0,30 % | 9,5 | 413 |

Barabási-Albert 48 nœuds :

| Algorithme | Stretch | Délai moyen des liens (ms) | Perte moyenne des liens | Débit moyen des liens (Mbit/s) | Perte e2e | Délai e2e (ms) | Routes changées (sur 2 256) |
|---|---|---|---|---|---|---|---|
| DRSIR | 1,45 | 7,52 | 0,94 % | 2,37 | 1,34 % | 90,0 | 1 978 |
| DRSIR one-hot* | 1,33 | 1,86 | 0,77 % | 2,30 | 0,68 % | 30,7 | 1 680 |
| DRSIR one-hot + démarrage à chaud* | 1,35 | 0,55 | 0,60 % | 2,35 | 0,19 % | 14,0 | 916 |
| RSIR | 1,54 | 9,65 | 2,85 % | 2,48 | 5,59 % | 179,5 | 2 127 |
| Dijkstra_delay | 1,31 | 13,75 | 1,92 % | 2,12 | 8,81 % | 248,2 | 1 160 |
| Dijkstra_loss | 1,42 | 15,61 | 5,26 % | 2,10 | 11,87 % | 351,5 | 2 015 |
| Dijkstra_bw | 1,00 | 0,36 | 0,68 % | 1,80 | 0,00 % | 0,3 | 509 |
| Dijkstra_comp | 1,85 | 29,24 | 6,94 % | 2,06 | 31,25 % | 619,2 | 2 175 |

Lecture : sur BA-48, DRSIR a un délai moyen des liens 22 % plus bas que RSIR (article : 24 %) ; sur GÉANT,
c'est l'inverse de l'article, parce que l'agent à une seule entrée choisit presque le même indice de chemin pour
toutes les paires. Dijkstra_bw est le meilleur sur les deux topologies à ce niveau de charge.

**Balayage de charge — SIMULÉ** (`docs/results/load-sweep-sim`, modèle fluide, pas Mininet) : matrice de l'heure
de pointe de 0,5× à 2× le niveau de calibrage, 3 graines pour les algorithmes à apprentissage.

![Perte de bout en bout selon la charge, SIMULÉ](docs/results/load-sweep-sim/fig_e2e_loss.png)

Dans le simulateur, sur BA-48, dès que la charge atteint le niveau de calibrage, DRSIR one-hot + démarrage à chaud
perd le moins (0,02 % à 1×, 8,4 % à 2×) et DRSIR fait toujours mieux que RSIR ; sur GÉANT, Dijkstra_bw reste le
meilleur. **Confirmation sur Mininet du point BA-48, 1,5×** (`docs/results/load-sweep-mininet`, 1 graine) :
one-hot + démarrage à chaud 2,2 % de perte (1,9 % simulé) et RSIR 17,7 % (30,2 % simulé) se comportent comme
dans le simulateur, mais **pas les Dijkstra réactifs à la charge** : Dijkstra_bw perd 0,8 % sur Mininet contre
16,9 % simulé, et devient le meilleur ; Dijkstra_loss 21,8 % contre 6,2 %. Le simulateur exagère les
oscillations de Dijkstra_bw : son classement des Dijkstra n'est pas fiable. La campagne complète simulée
(`docs/results/campaign-full-sim`, **SIMULÉ**, toutes les heures) est à lire avec la même réserve.

**Temps de réaction sur Mininet** (machine au repos, 5 pannes par cas, moyennes en secondes ; `docs/ecarts.md`
section 9.3). t_inst comprend t_snap, la lecture des compteurs des règles juste avant l'installation.

| Topologie | Agent | Détection t_chad | k chemins t_proc | Apprentissage t_lear | t_snap | t_inst | Total | Article |
|---|---|---|---|---|---|---|---|---|
| GÉANT | DRSIR | 0,020 | 0,553 | 0,634 | 0,119 | 0,388 | 1,61 | 7,9 |
| GÉANT | RSIR | 0,018 | 0,437 | 0,220 | 0,111 | 0,316 | 1,06 | 5,4 |
| BA-48 | DRSIR | 0,029 | 2,010 | 0,911 | 0,626 | 2,635 | 5,68 | 9,8 |
| BA-48 | RSIR | 0,039 | 1,943 | 0,786 | 0,536 | 1,359 | 4,18 | 7,3 |

La détection passe par le message OpenFlow PortStatus (l'article suppose une scrutation à 1 s). Toutes les
différences avec l'article et avec notre rapport sont dans `docs/ecarts.md`.

### 4.2 Où trouver les données

- `docs/results/fig2-*` : balayage des hyperparamètres (Fig. 2).
- `docs/results/phase4_validation` : validation des mesures Mininet.
- `docs/results/phase5_closed_loop` : boucle fermée et temps de réaction.
- `docs/results/campaign-*` : campagnes, avec figures et page de synthèse `RESULTATS.md`. La campagne v1
  (`campaign-standard-mininet`) utilise l'ancien agent, le calibrage du trafic des auteurs et l'ancienne
  attribution de la perte ; la v2 (`campaign-standard-mininet-v2`) les valeurs par défaut actuelles, plus la
  variante one-hot + démarrage à chaud et les temps de réaction remesurés sur machine au repos (section 9).
- `docs/results/campaign-full-sim` : campagne complète, **simulée** (toutes les heures, durées des auteurs).
- `docs/results/load-sweep-sim` : balayage de charge, **simulé** ; `docs/results/load-sweep-mininet` : un point
  du balayage (BA-48, TM-10, 1,5×) confirmé sur Mininet.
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
