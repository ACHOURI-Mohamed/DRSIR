# Déploiement avec Docker

Ce document explique comment faire tourner DRSIR sur une autre machine que celle des mesures, y compris sous
Windows, avec Docker. Il ne change rien au projet : aucune campagne n'est relancée et aucun résultat n'est
modifié. L'installation native (README, section 1) reste la référence ; c'est elle qui a produit tous les
résultats.

## 1. Deux modes

| Mode | Image | Ce qu'il fait | Où |
|---|---|---|---|
| **Simulé** (`sim`) | `drsir-app` (~1,3 Go) | Simulateur fluide + processus de connaissance (agent DQN) + tableau de bord, avec les résultats de nos campagnes dans l'onglet « Résultats » | Partout : Linux, Windows, macOS |
| **Émulation complète** (`mininet`) | `drsir-mininet` (~1,6 Go) | Mininet + Open vSwitch + contrôleur Ryu + agent + tableau de bord : la même pile que nos mesures | Hôte **Linux** seulement |

Mininet a besoin d'un noyau Linux (espaces de noms réseau, paires veth, `tc`, Open vSwitch). Il ne tourne pas
nativement sous Windows. Docker Desktop (Windows, macOS) exécute les conteneurs dans une machine virtuelle
Linux dont le noyau ne fournit en général pas le module `openvswitch`.

### Quel mode sur quelle machine

| Machine | Mode simulé | Émulation Mininet | Testé |
|---|---|---|---|
| Linux natif (sans Docker) | `make demo-sim` | `make demo` (README) | Oui : machine des mesures |
| Linux + Docker | `scripts/docker-demo.sh sim` | `scripts/docker-demo.sh mininet` | Oui (Kali, noyau 6.18, Docker 27.5, Compose 2.24) |
| Windows + Docker Desktop (WSL2) | `scripts\docker-demo.ps1 sim` | Non conseillé : module `openvswitch` en général absent ; repli `OVS_DATAPATH=user` non testé sous WSL2 | **À tester sous Windows** (pas de machine Windows) : script vérifié compatible PowerShell 5.1 par analyse statique et exécuté sous PowerShell 7 sur Linux ; voir section 3.1 |
| Windows + VM Linux (VirtualBox/VMware, Ubuntu 24.04) | Oui, dans la VM | Oui, dans la VM : profil `mininet` ou installation native | Non testé, mais c'est le cas Linux |
| macOS + Docker Desktop | `scripts/docker-demo.sh sim` | Non (même limite que Windows) | **Non testé** ; image multi-architecture, PyTorch CPU existe pour arm64 |

## 2. Ce qui est inclus, ce qui ne l'est pas

Inclus :
- le code du projet, tel qu'au tag `v1.0-resultats`, plus l'empaquetage (`docker/`, `docker-compose.yml`) et
  quelques points d'entrée (`docs/ecarts.md`, section 10) ;
- **nos résultats** : `deploy/results/` contient les fichiers `results.csv`, `campaign.json` et `reactions.csv`
  de chaque campagne (copies identiques de `runs/campaign-*`, faites par `scripts/export_results.sh`). L'onglet
  « Résultats » du tableau de bord les affiche. Les rapports et figures sont dans `docs/results/` ;
- la **démonstration en direct** (topologie, trafic, pannes de liens, changement d'algorithme).

Non inclus, volontairement :
- **Aucune campagne n'est relancée.** Les chiffres affichés dans « Résultats » sont ceux de nos campagnes sur la
  machine de mesure.
- **Pas de fichier de poids à chercher.** DRSIR n'a pas de modèle enregistré : par construction (Algorithme 1),
  l'agent est réentraîné en ligne à chaque cycle de 10 s, en moins d'une seconde (DRSIR) ou quelques secondes
  (variante one-hot). Cet entraînement fait partie de la démonstration.
- **Aucune donnée tierce dans git.** Les dépôts des auteurs et les matrices TOTEM n'ont pas de licence de
  redistribution. Ils sont téléchargés **au moment de la construction de l'image** (`scripts/fetch_data.sh`) ;
  seul le résultat converti (`data/`, ~1 Mo) reste dans l'image, `third_party/` en est retiré. Il faut donc
  Internet lors de la première construction.
- **Les images se construisent localement et ne doivent pas être publiées** sur un registre public (Docker Hub,
  GHCR...), puisqu'elles contiennent ces données converties.

## 3. Windows pas à pas (mode simulé)

1. Installer **Docker Desktop** pour Windows avec le **backend WSL2** (choix par défaut à l'installation).
   Si Windows le demande, activer WSL2 : PowerShell en administrateur, `wsl --install`, puis redémarrer.
   Lancer Docker Desktop et attendre « Engine running ».
2. Récupérer le projet, au choix :
   - **dépôt GitHub privé** (accès donné par l'équipe) : `git clone https://github.com/ACHOURI-Mohamed/DRSIR.git DRSIR` ;
   - **archive des images** (sans Internet ni construction) : voir section 4.1, puis lancer le script avec
     `-NoBuild` à l'étape 3.
3. Ouvrir PowerShell dans le dossier du projet et taper :

   ```powershell
   cd DRSIR
   powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 sim
   ```

   La première fois, la construction télécharge environ 1,5 Go et prend quelques minutes (voir section 7).
4. Ouvrir l'adresse affichée : **http://127.0.0.1:8050**. Le badge indique **SIMULÉ**.
5. Pour arrêter : `powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 stop`.
   Pour voir les journaux : `... scripts\docker-demo.ps1 logs`.

Sans le script : `docker compose --profile sim up --build`, puis `docker compose --profile sim down`.

Pour changer de topologie, d'algorithme ou d'heure : copier `.env.example` en `.env` et modifier `TOPO`,
`ALGO`, `TM` (par exemple `TOPO=ba48` et `TM=TM-10` pour le scénario BA-48), puis relancer le script.

### 3.1 Script Windows à tester, et comment signaler un problème

`scripts\docker-demo.ps1` n'a pas encore été exécuté sous Windows. Il a été écrit pour Windows PowerShell 5.1
(celui livré avec Windows 10 et 11) : pas de syntaxe propre à PowerShell 7 (`&&`, `||`, `??`, opérateur
ternaire), fichier en UTF-8 avec BOM pour que les accents s'affichent. Ces points ont été vérifiés par analyse
statique (PSScriptAnalyzer, règles de compatibilité pour PowerShell 5.1 : aucune alerte), et le script a été
exécuté sous PowerShell 7 sur Linux (construction, démarrage, `-NoBuild`, arrêt).

En cas de problème, ouvrir une *issue* sur le dépôt GitHub (ou écrire à l'équipe) avec :
- la commande tapée et toute sa sortie (copier le texte, pas une capture d'écran) ;
- `$PSVersionTable.PSVersion`, `docker version` et `wsl --status` ;
- les journaux : `powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 logs` (Ctrl-C pour quitter).

### Émulation Mininet depuis Windows

Recommandé : une **VM Linux** (VirtualBox ou VMware, Ubuntu 24.04, 4 vCPU, 8 Go de RAM, 30 Go de disque). Dans la
VM, soit Docker + `bash scripts/docker-demo.sh mininet`, soit l'installation native du README. C'est un hôte
Linux normal : le module `openvswitch` y est disponible.

Docker Desktop seul : le profil `mininet` s'arrête au démarrage avec un message clair si le module
`openvswitch` manque. Le repli `OVS_DATAPATH=user` (section 5) peut alors être essayé, **sans garantie** : il
n'a pas été testé sous WSL2, et il faut aussi que le noyau de Docker Desktop fournisse `sch_htb` et `sch_netem`
(mise en forme des liens).

## 4. Linux et macOS

```bash
git clone https://github.com/ACHOURI-Mohamed/DRSIR.git DRSIR && cd DRSIR     # dépôt GitHub privé ; ou l'archive des images, section 4.1
bash scripts/docker-demo.sh sim          # ou : make docker-sim
# http://127.0.0.1:8050
bash scripts/docker-demo.sh stop         # ou : make docker-stop
```

Émulation complète (Linux seulement) :

```bash
bash scripts/docker-demo.sh mininet      # ou : make docker-mininet ; badge MININET
make docker-mininet TOPO=ba48 TM=TM-10   # scénario BA-48
```

Le conteneur `drsir-mininet` est **privilégié** (Mininet crée des espaces de noms, des veth, des files `tc` et des
ponts OVS) et monte `/lib/modules` en lecture seule. Il garde **son propre espace de noms réseau** : l'Open
vSwitch éventuellement installé sur l'hôte n'est pas touché, et seul le port 8050 est publié, sur `127.0.0.1`.
Il démarre ses propres `ovsdb-server` et `ovs-vswitchd`, fait `mn -c`, lance le démon du plan de données puis la
pile. À l'arrêt (`stop` ou `docker compose down`), il arrête la pile, Mininet, refait `mn -c` et arrête OVS.

### 4.1 Installation sans Internet : archive des images

Sur une machine qui a construit les images (`make docker-build`) :

```bash
bash scripts/docker-export.sh            # -> dist/drsir-images-AAAAMMJJ.tar.gz (+ .sha256), ~840 Mo
```

**Cette archive contient les données converties des dépôts des auteurs et des matrices TOTEM, sans licence de
redistribution : partage privé uniquement** (clé USB, dossier partagé de l'équipe), jamais sur un site public,
un registre Docker ou une *release* GitHub. Elle n'est pas versionnée (`dist/` est ignoré par git).

Sur la machine cible (Docker installé, sans Internet), avec une copie du dossier du projet pour
`docker-compose.yml` et les scripts :

```bash
# Linux / macOS
sha256sum -c drsir-images-AAAAMMJJ.tar.gz.sha256
docker load -i drsir-images-AAAAMMJJ.tar.gz       # drsir-app:local et drsir-mininet:local
bash scripts/docker-demo.sh sim --no-build
```

```powershell
# Windows PowerShell
Get-FileHash drsir-images-AAAAMMJJ.tar.gz -Algorithm SHA256   # comparer avec le fichier .sha256
docker load -i drsir-images-AAAAMMJJ.tar.gz
powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 sim -NoBuild
```

Sans le dossier du projet, l'image simulée se lance seule :
`docker run --rm -p 127.0.0.1:8050:8050 drsir-app:local` (variables `-e TOPO=... -e ALGO=... -e TM=...`).

Vérifié le 4 décembre 2026 : export en 1 min 46 s (838 Mo), suppression des images, `docker load` en 14 s,
démarrage `-NoBuild` et `--no-build` sans construction ni téléchargement.

### Parité avec l'installation native

Ne lancez pas le profil `mininet` pendant qu'une pile native (`scripts/dataplane.sh`, `make demo`) tourne sur la
même machine : voir la section Dépannage (`mn -c` de l'hôte tue le contrôleur du conteneur).

- Mêmes versions de Ryu et de ses dépendances que la machine de mesure (`docker/ryu-constraints.txt`). Open
  vSwitch du conteneur : 3.3.9 (Ubuntu 24.04), contre 4.0.0 sur la machine de mesure ; le chemin de données est
  dans les deux cas le module noyau de l'hôte.
- En natif, Mininet relève des limites globales du noyau (`net.core.wmem_max` et `rmem_max` à 16 Mo,
  `netdev_max_backlog` à 5000). Depuis un conteneur il ne le peut pas ; le point d'entrée affiche alors un
  avertissement. Pour une parité complète sous forte charge, lancer une fois sur l'hôte (root, perdu au
  redémarrage) : `sudo bash scripts/docker-host-tuning.sh`.

## 5. Repli en espace utilisateur (`OVS_DATAPATH=user`)

Pour un hôte sans module `openvswitch` : Open vSwitch fonctionne alors en espace utilisateur
(`datapath_type=netdev`, commutateurs Mininet `datapath=user`). Activation : `OVS_DATAPATH=user` dans `.env`.

Ce qui a été vérifié (Linux, debug8, script `docker/datapath_check.py`) :
- les 6 contrôles de validation de la phase 4 (`validate_mininet` : routes, topologie découverte, délais,
  débit, perte, règles) passent, comme avec le module noyau ;
- 24 flux UDP sur les 12 liens de debug8 : débit reçu à ±0,04 % de la capacité configurée, perte nulle à 0,8× la
  capacité, perte attendue à 1,5× ;
- il a fallu désactiver le calcul déporté de la somme de contrôle sur les hôtes (`ethtool -K hX-eth0 tx off`,
  fait automatiquement dans ce mode), sans quoi aucun paquet UDP n'arrivait.

Sur GÉANT, TM-11, Dijkstra (sauts), 10 cycles dans chaque mode (même routage, déterministe) :

| | Module noyau | Espace utilisateur |
|---|---|---|
| Débit moyen des liens (Mbit/s) | 4,16 à 4,18 | 4,16 à 4,18 |
| Perte moyenne des liens | 0,00 à 0,66 % | 0,03 à 0,66 % |
| **Délai moyen des liens mesuré** | **0,00 à 0,03 ms** | **0,49 à 0,96 ms** |
| CPU du conteneur | ~56 % | ~140 % |

Le débit et la perte suivent ; le **délai mesuré ne suit pas** : les sondes LLDP et écho traversent la
commutation en espace utilisateur, qui ajoute une fraction de milliseconde. Comme le délai entre dans la
récompense de DRSIR, l'agent peut se comporter autrement qu'en mode noyau.

Ce qui n'a pas été vérifié dans ce mode : WSL2 / Docker Desktop, BA-48, les algorithmes à apprentissage (BA-48 avec DRSIR a été vérifié avec le chemin de données du noyau, section 7).
**Aucun de nos résultats ne vient de ce mode** ; des mesures faites ainsi ne doivent pas être présentées comme
les nôtres.

## 6. Paramètres

Fichier `.env` (copie de `.env.example`) ou variables d'environnement :

| Variable | Valeurs | Défaut |
|---|---|---|
| `TOPO` | `geant23`, `ba48`, `debug8` (debug8 n'a pas de matrice de trafic) | `geant23` |
| `ALGO` | `drsir`, `drsir_onehot`, `rsir`, `dijkstra_hops`, `dijkstra_delay`, `dijkstra_loss`, `dijkstra_bw`, `dijkstra_comp` | `drsir` |
| `TM` | `TM-00` à `TM-23` | `TM-11` (heure de pointe GÉANT) |
| `DASHBOARD_PORT` | port de l'hôte, toujours lié à `127.0.0.1` | `8050` |
| `OVS_DATAPATH` | `kernel`, `user` (profil `mininet` seulement) | `kernel` |

Valider le plan de données Mininet dans le conteneur :
`docker compose run --rm drsir-mininet /app/.venv/bin/python -m drsir.experiments.validate_mininet`.

## 7. Vérifications faites (4 décembre 2026, machine de mesure)

| Vérification | Résultat |
|---|---|
| Taille des images | `drsir-app` 1,3 Go ; `drsir-mininet` 1,64 Go |
| Construction sans cache (les deux images en parallèle, téléchargements compris) | 5 min 04 s pour les deux images en parallèle (machine de mesure, 12 cœurs, bonne connexion) ; `drsir-app` seule : 2 min 24 s |
| Démarrage jusqu'au tableau de bord prêt | simulé ~8 s ; Mininet GÉANT ~18 s (réseau monté en 10,8 s) ; Mininet BA-48 ~35 s (réseau monté en 26,5 s, trafic TM-10 lancé à 30 s) |
| Mémoire en fonctionnement | GÉANT, TM-11, DRSIR : simulé ~350 Mo, Mininet ~700 Mo. BA-48, TM-10, DRSIR, Mininet : 1,11 à 1,15 Gio ; processeur 320 % en moyenne, 694 % au plus pendant les réactions (12 fils) |
| Arrêt propre (`stop`, code de sortie 0) | simulé < 7 s ; Mininet GÉANT ~14 s, BA-48 ~20 s ; sans reste sur l'hôte (interfaces, ponts et chemins de données OVS identiques avant/après) |
| Données `data/` de l'image | identiques octet par octet à celles de la machine de mesure (33 fichiers) |
| Onglet « Résultats » | 6 campagnes, même ordre ; valeurs identiques à `RESULTATS.md`, ligne « DRSIR one-hot + chaud* » comprise |
| Réaction à une panne, GÉANT, DRSIR, conteneur Mininet (5 pannes + 5 rétablissements, mêmes liens que la campagne) | **1,64 s** en moyenne (t_chad 0,02 ; t_proc 0,46 ; t_lear 0,60 ; t_snap 0,12 ; t_inst 0,52), contre 1,61 s en natif (`docs/ecarts.md` 9.3) |
| Réaction à une panne, BA-48, DRSIR, TM-10, conteneur Mininet (3 pannes + 3 rétablissements du lien 1-3) | **5,29 s** en moyenne (de 4,83 à 6,43 s ; t_chad 0,03 ; t_proc 2,05 ; t_lear 0,97 ; t_snap 0,48 en panne / 0,35 en rétablissement ; t_inst 2,18 ; 2 222 paires modifiées en moyenne ; `snapshot_ok` vrai pour les 6), contre 5,68 s en natif (`docs/ecarts.md` 9.3, liens de la campagne). L'écart vient surtout de t_inst (2,18 contre 2,64 s) et reste dans la dispersion d'une réaction à l'autre ; les liens testés ne sont pas les mêmes. |
| Captures d'écran | tableau de bord simulé et Mininet, onglet « Résultats » (navigateur sans tête) |

## 8. Dépannage

| Problème | Solution |
|---|---|
| **Port 8050 déjà pris** | Mettre `DASHBOARD_PORT=8060` dans `.env` et relancer. Trouver qui l'occupe : `ss -ltnp \| grep 8050` (Linux), `netstat -ano \| findstr :8050` (Windows). Un `make demo` natif en cours l'occupe aussi. |
| **WSL2 non activé** / Docker Desktop ne démarre pas | PowerShell administrateur : `wsl --install`, redémarrer ; vérifier la virtualisation dans le BIOS (VT-x/AMD-V) ; Docker Desktop, Settings, General : « Use the WSL 2 based engine ». |
| **Erreurs de fins de ligne CRLF** (`$'\r': command not found`, `bash\r: No such file or directory`) | Les scripts doivent garder des fins de ligne LF ; `.gitattributes` l'impose lors d'un `git clone`. Si le dossier a été copié ou édité sous Windows : `git add --renormalize . && git checkout -- .`, ou reconvertir les fichiers `*.sh` et `docker/*` en LF (VS Code : « CRLF » en bas à droite, puis « LF »). |
| **Le script PowerShell est bloqué** (« execution of scripts is disabled ») | Le lancer avec `powershell -ExecutionPolicy Bypass -File scripts\docker-demo.ps1 sim`. |
| **Module `openvswitch` manquant** (profil `mininet`) | Linux : `sudo modprobe openvswitch` (Ubuntu : paquet `linux-modules-extra-$(uname -r)` si besoin). Docker Desktop : utiliser une VM Linux, ou essayer `OVS_DATAPATH=user` (section 5). |
| **Le conteneur Mininet s'arrête seul** (« process controller exited ») alors que l'installation native est aussi présente sur la machine | Ne pas faire tourner l'installation native et le conteneur Mininet en même temps. Sur l'hôte, `mn -c` (lancé aussi par `scripts/dataplane.sh` à son démarrage et à son arrêt) tue par leur nom tous les processus `ryu-manager` et les shells des nœuds Mininet de la machine, **y compris ceux du conteneur** (même noyau). Le conteneur arrête alors la pile ; s'il reste bloqué, `docker compose --profile mininet down`. L'inverse n'arrive pas : le `mn -c` du conteneur ne voit que ses propres processus. Constaté le 4 décembre 2026. |
| **Restes de Mininet** (`mn -c`) | Le conteneur fait `mn -c` au démarrage et à l'arrêt ; son espace de noms réseau disparaît avec lui, même après `docker kill`. Sur l'hôte natif seulement : `sudo mn -c`. |
| **La construction échoue au téléchargement des données** | Il faut Internet (GitHub et le serveur TOTEM). Relancer ; la construction reprend aux couches déjà faites. |
| **Le tableau de bord n'est pas prêt** | `scripts/docker-demo.sh logs` (ou `.ps1 logs`) ; l'état de santé du conteneur vient de `/api/state`. |
