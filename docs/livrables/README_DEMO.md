# DRSIR — Script de la vidéo de démonstration

Ce document sert de fil conducteur pour enregistrer la vidéo de démonstration du projet DRSIR. Il va du lancement de la solution, dans un terminal vide, jusqu'à la présentation complète du tableau de bord. Chaque scène indique **ce qu'il faut taper**, **ce qui doit apparaître à l'écran**, **où cliquer** et **quoi dire**.

- **Durée visée** : 10 à 12 minutes pour le parcours principal (scènes 1 à 12), plus 3 minutes si vous ajoutez les scènes optionnelles 13 et 14.
- **Topologie principale** : GÉANT, 23 nœuds, à l'heure de pointe (matrice TM-11). Elle est assez petite pour que les chemins restent lisibles à l'écran.
- **Topologie secondaire** (optionnelle) : Barabási-Albert, 48 nœuds, pour montrer une réaction plus lourde.

---

## Sommaire

1. [Préparation avant d'enregistrer](#1-préparation-avant-denregistrer)
2. [Plan de la vidéo](#2-plan-de-la-vidéo)
3. [Les scènes, pas à pas](#3-les-scènes-pas-à-pas)
4. [Variante : DRSIR one-hot avec démarrage à chaud](#4-variante--drsir-one-hot-avec-démarrage-à-chaud)
5. [Si quelque chose se passe mal pendant l'enregistrement](#5-si-quelque-chose-se-passe-mal-pendant-lenregistrement)
6. [Aide-mémoire](#6-aide-mémoire)

---

## 1. Préparation avant d'enregistrer

### 1.1 Une seule fois (déjà fait si le projet tourne sur la machine)

```bash
cd ~/Desktop/DRSIR
sudo bash scripts/install_system.sh   # Mininet + Open vSwitch
bash scripts/install_user.sh          # environnements Python (.venv-ryu et .venv)
make data                             # topologies et matrices de trafic dans data/
make test                             # doit finir sans échec
```

### 1.2 Juste avant d'enregistrer

**Machine**

- Fermez le navigateur (sauf l'onglet du tableau de bord), l'IDE, les VM, Docker et Ollama. Les temps de réaction affichés dépendent de la charge de la machine : sur une machine occupée, ils peuvent doubler.
- Désactivez les notifications du bureau.
- Repartez d'un état propre :

```bash
cd ~/Desktop/DRSIR
make stop          # arrête une pile éventuellement restée active
sudo mn -c         # nettoie un reste de Mininet
make status        # doit afficher : no stack running
```

**Écran et enregistrement**

- Résolution 1920 × 1080. Le navigateur en plein écran (F11) avec un zoom de 90 à 100 %.
- Deux terminaux côte à côte, police agrandie (16 pt ou plus) pour qu'elle reste lisible en vidéo.
- Dans OBS (ou l'outil de votre choix) : une scène « Terminaux » et une scène « Navigateur », pour basculer proprement.
- Le micro testé. Gardez ce document ouvert sur un second écran ou imprimé.

---

## 2. Plan de la vidéo

| # | Scène | Durée | Ce que l'on montre |
|---|---|---|---|
| 1 | Introduction | 0:30 | Le projet, l'objectif, l'architecture en une phrase |
| 2 | Lancement du plan de données | 0:45 | Mininet et Open vSwitch, le démon root et son API locale |
| 3 | Lancement de la pile complète | 1:00 | Contrôleur Ryu, processus de connaissance, trafic, tableau de bord |
| 4 | Premier regard sur le tableau de bord | 1:00 | En-tête, badge MININET, les 8 indicateurs, le cycle de 10 s |
| 5 | Le graphe et un lien | 0:45 | Couleurs de charge, capacités, mesures d'un lien dans les deux sens |
| 6 | Une paire source-destination | 1:15 | Chemin installé, plus court chemin, les 20 candidats, coût R et valeur Q |
| 7 | L'agent DQN | 0:45 | Courbe de coût par épisode, ε, perte, durée d'entraînement |
| 8 | Les courbes temporelles | 0:30 | Délai, perte, débit au fil des cycles, repères verticaux |
| 9 | Panne et rétablissement d'un lien | 1:45 | Détection, reroutage, panneau « Réaction » comparé à l'article |
| 10 | Changement d'algorithme | 1:30 | DRSIR one-hot, RSIR, Dijkstra_bw, effet sur le stretch et le délai |
| 11 | Changement d'heure de trafic | 0:45 | Arrêt et démarrage du trafic, heure creuse contre heure de pointe |
| 12 | Onglet « Résultats » et clôture | 1:30 | Comparaison des 8 algorithmes sur les campagnes, arrêt propre |
| 13 | *(optionnel)* BA-48 | 2:00 | Réaction sur 48 nœuds et 2 256 paires |
| 14 | *(optionnel)* Mode secours simulé | 0:45 | Badge SIMULÉ, bandeau d'avertissement, sans droits root |

---

## 3. Les scènes, pas à pas

### Scène 1 — Introduction (0:30)

**À l'écran** : la page de garde du rapport, ou la première diapositive de la présentation.

**À dire** :
> « Nous présentons notre implémentation de DRSIR, un routage intelligent pour les réseaux SDN. Toutes les dix secondes, un contrôleur mesure l'état du réseau, et un agent d'apprentissage par renforcement profond choisit, pour chaque paire de commutateurs, un chemin parmi les vingt plus courts. Nous allons lancer la solution complète, puis parcourir le tableau de bord. »

---

### Scène 2 — Lancement du plan de données (0:45)

**Terminal 1** :

```bash
cd ~/Desktop/DRSIR
sudo bash scripts/dataplane.sh
```

**Ce qui doit apparaître** :

```
[dataplane] listening on 127.0.0.1:8051 (pid ...); token in runs/.dataplane/token
```

Laissez ce terminal ouvert pendant toute la vidéo.

**À dire** :
> « Le plan de données est le seul composant qui a besoin des droits administrateur. Il crée le réseau émulé avec Mininet et Open vSwitch, impose la capacité de chaque lien et génère le trafic UDP. Il n'écoute qu'en local, sur le port 8051, et n'accepte qu'une liste fixe d'actions, protégée par un jeton : démarrer une topologie, couper ou rétablir un lien, lancer du trafic. »

---

### Scène 3 — Lancement de la pile complète (1:00)

**Terminal 2** :

```bash
cd ~/Desktop/DRSIR
make demo
```

`make demo` lance, dans l'ordre : le contrôleur Ryu, la topologie GÉANT dans Mininet, le processus de connaissance (Processing + Routing), le trafic de 11 h (TM-11) et le tableau de bord.

**Ce qui doit apparaître** (après quelques secondes) :

```
mininet geant23 up in ... s
traffic TM-11 started
dashboard: http://127.0.0.1:8050
stack started: {"controller": ..., "knowledge": ..., "dashboard": ...}
run dir: .../runs/...-mininet-geant23-drsir
```

Puis, pour montrer les processus :

```bash
make status
```

**À dire** :
> « Une seule commande démarre les quatre processus de l'architecture. Le contrôleur Ryu, en OpenFlow 1.3, porte le module de surveillance et le module d'installation. Le processus de connaissance calcule les métriques de chemin et fait tourner l'agent DQN ; il est séparé du contrôleur pour que l'entraînement ne le bloque jamais. Chaque exécution enregistre ses dépôts de données et ses journaux dans son propre dossier. »

> **Astuce** : attendez environ 40 secondes, soit 3 à 4 cycles, avant de passer au navigateur. Le premier cycle part des routes de démarrage en nombre de sauts.

---

### Scène 4 — Premier regard sur le tableau de bord (1:00)

**Navigateur** : ouvrez **http://127.0.0.1:8050** en plein écran (F11). L'onglet **Vue en direct** est actif.

**Montrez, de gauche à droite dans l'en-tête** :

- **Badge vert « MININET (émulation) »** : les valeurs sont mesurées sur le réseau émulé, pas simulées.
- **Topologie** : GÉANT 23 nœuds.
- **Algorithme** : DRSIR.
- **Trafic** : l'heure 11:00 est présélectionnée, et le texte à droite indique `en cours : TM-11 (… Mbit/s, … flux)`.

**Montrez ensuite les 8 indicateurs** :

| Tuile | Signification |
|---|---|
| Délai moyen des liens | en ms, moyenne sur tous les liens orientés |
| Taux de perte moyen | en %, vue du contrôleur |
| Débit moyen des liens | en Mbit/s |
| Stretch moyen | longueur des chemins divisée par celle du plus court chemin ; 1 = chemins les plus courts |
| Algorithme actif | avec le déclencheur du dernier calcul : « périodique » ou « topologie » |
| Cycle | numéro du cycle et compte à rebours « prochain dans … s » |
| t_lear / t_inst | temps d'apprentissage et d'installation du dernier cycle |
| Chemins modifiés | nombre de paires dont la route a changé au dernier cycle |

**À dire** :
> « En haut, l'état de l'exécution. Ces huit indicateurs sont recalculés à chaque cycle de dix secondes : on voit le compteur avancer. Les quatre premiers sont les métriques de l'article. Le temps d'apprentissage est d'environ 0,6 seconde sur GÉANT, bien en dessous des dix secondes du cycle. »

---

### Scène 5 — Le graphe et un lien (0:45)

**Montrez la légende sous le graphe** : la couleur et l'épaisseur des liens suivent leur utilisation (de 0 à 100 %), avec des symboles pour un lien en panne, le chemin installé et le plus court chemin. La case **capacités** affiche ou masque la capacité de chaque lien.

**Cliquez sur un lien foncé** (très chargé), par exemple un lien du cœur à 100 Mbit/s comme 1–16 ou 10–16.

**Le panneau « Détails » affiche** :

- la capacité, l'état (`actif`) et l'utilisation ;
- un tableau pour **chaque sens** : bande disponible, débit, délai et perte ;
- le bouton rouge **« Mettre le lien en panne »** (ne cliquez pas encore).

**À dire** :
> « Ces valeurs sont la sortie du module de traitement : le débit vient des compteurs OpenFlow relevés toutes les dix secondes, le délai de nos sondes LLDP corrigées par les échos OpenFlow, et la perte des compteurs des règles de flux. »

---

### Scène 6 — Une paire source-destination (1:15)

**Cliquez sur le nœud 18**, puis sur le **nœud 8**. Ce sont deux nœuds éloignés, à 5 sauts l'un de l'autre.

- Le panneau indique d'abord « Source 18 », puis affiche **Paire 18 → 8**.
- Dans le graphe, la source est entourée d'un trait plein, la destination d'un trait pointillé.
- **En orange épais** : le chemin installé par DRSIR.
- **En noir pointillé** : le plus court chemin en nombre de sauts.
- Le tableau liste les **20 chemins candidats** avec leur nombre de sauts, bande disponible, délai, perte, **coût R** et **valeur Q**. La ligne du chemin choisi est mise en évidence.

> **Notez le chemin installé** : il servira à la scène 9.

**À dire** :
> « Pour chaque paire, l'agent a le choix entre vingt chemins. Le coût R est la récompense à minimiser, qui combine bande disponible, délai et perte. Q est la valeur que l'agent a apprise pour chaque chemin, et il installe celui de plus petit Q. Avec le codage d'origine de l'article, un seul neurone d'entrée, l'agent donne souvent le même indice de chemin à toutes les paires, si bien que le chemin installé n'est pas toujours celui de coût minimal. C'est le défaut que notre variante one-hot corrige. »

**Astuce** : cliquez dans le vide du graphe pour effacer la sélection.

---

### Scène 7 — L'agent DQN (0:45)

**Panneau « Agent »**, en bas à gauche :

- la courbe du **coût par épisode** pendant l'entraînement du dernier cycle (40 épisodes de 30 pas sur GÉANT) ;
- **Épisodes**, **ε final** (proche de 0,05), **Perte (MSE) finale** et **Durée d'entraînement**.

**À dire** :
> « À chaque cycle, l'agent est entraîné selon l'algorithme 1 de l'article : deux réseaux, Online et Target, une mémoire de rejeu et une exploration ε-gloutonne qui part de 1. Le coût baisse au fil des épisodes, et l'entraînement prend moins d'une seconde. »

---

### Scène 8 — Les courbes temporelles (0:30)

**Les trois graphes du milieu** : délai moyen, taux de perte moyen et débit moyen, un point par cycle.

Montrez la légende des **repères verticaux**, qui apparaîtront dans les scènes suivantes :

| Couleur | Événement |
|---|---|
| Rouge | panne de lien |
| Vert | rétablissement |
| Violet | changement d'algorithme |
| Gris pointillé | trafic démarré ou arrêté |

---

### Scène 9 — Panne et rétablissement d'un lien (1:45)

C'est le moment fort de la démo.

1. **Attendez qu'un cycle vienne de passer** : la tuile « Cycle » vient d'augmenter et affiche « prochain dans 9 s » environ. Si la panne tombe pendant un cycle, le contrôleur termine d'abord ce cycle, et le temps total affiché sera plus long (voir l'encadré plus bas).
2. **Cliquez sur un lien du chemin installé** de la paire 18 → 8, noté à la scène 6.
3. Cliquez sur **« Mettre le lien en panne »**. Un message « Lien mis en panne » apparaît en bas de l'écran.

**Ce qui se passe à l'écran** :

- Le lien devient **rouge pointillé avec une croix ✕**, et son état passe à `EN PANNE`.
- Le **journal des événements** affiche la détection, venue du message OpenFlow PortStatus, puis le recalcul et l'installation des routes.
- La tuile « Algorithme actif » indique `déclencheur : topologie`.
- Un **repère rouge** apparaît sur les trois courbes.
- Le panneau **« Réaction à une panne »** affiche deux barres :
  - **Mesuré** : détection (≈ 0,02 s), recalcul des k chemins (≈ 0,5 s), apprentissage (≈ 0,6 s), lecture des compteurs (≈ 0,1 s) et installation des règles. Total ≈ **1,6 s** ;
  - **Article** : 7,9 s pour la même topologie.
  - En dessous : le temps de bout en bout (de la commande à la dernière règle installée) et le **nombre de paires reroutées**.

4. **Resélectionnez la paire 18 → 8** : le nouveau chemin orange contourne le lien coupé.
5. Recliquez sur le lien, puis sur **« Rétablir le lien »** (bouton bleu). Un repère vert apparaît. Le rétablissement est un peu plus lent à détecter, car il attend le retour de la sonde LLDP dans les deux sens.

**À dire** :
> « Le commutateur signale la panne immédiatement par un message OpenFlow. Le contrôleur recalcule les vingt chemins candidats de chaque paire, l'agent réapprend, et seules les règles des paires concernées sont réinstallées. Nous mesurons environ une seconde et demie sur GÉANT, contre 7,9 secondes dans l'article, qui suppose une détection par scrutation toutes les secondes. »

> **Si le total affiché est inhabituellement long** : la panne est tombée pendant un cycle périodique, et le processus de connaissance a terminé ce cycle avant de réagir. La barre « Mesuré » reste juste. C'est le temps de bout en bout qui inclut la fin du cycle en cours. Vous pouvez l'expliquer à voix haute ou refaire la prise.

---

### Scène 10 — Changement d'algorithme (1:30)

Dans l'en-tête, menu **Algorithme**. Le changement prend effet **au prochain cycle** : un message le rappelle et un repère violet apparaît sur les courbes.

| Algorithme du menu | Ce qu'il faut montrer |
|---|---|
| **DRSIR one-hot\*** | Notre amélioration : une entrée par paire, 200 épisodes par cycle. La tuile t_lear passe à environ 4 s. Sur la paire 18 → 8, le chemin installé correspond plus souvent au coût R minimal. Le délai moyen baisse. |
| **RSIR** | Le prédécesseur tabulaire (Q-learning). Le coût R et la valeur Q restent affichés dans le tableau des candidats. |
| **Dijkstra_bw** | Plus court chemin pondéré par 1 / bande disponible. Le stretch tombe près de 1, et le délai et la perte sont très bas. C'est la référence la plus forte sur notre banc. Le coût R et la valeur Q ne s'affichent plus, car il n'y a pas d'apprentissage. |
| *Autres choix* | Dijkstra (sauts), Dijkstra_delay, Dijkstra_loss et Dijkstra_comp sont aussi disponibles. |

Après chaque changement, attendez un ou deux cycles, puis montrez les tuiles et les courbes. Revenez à **DRSIR** à la fin de la scène.

**À dire** :
> « Les huit algorithmes de notre évaluation tournent sur le même réseau et le même trafic, et on peut passer de l'un à l'autre en direct. Le repère violet marque le changement. On voit ici l'effet du codage one-hot sur le délai, et la performance de Dijkstra pondéré par la bande disponible, qui reste notre référence la plus difficile à battre. »

> La variante **one-hot + démarrage à chaud** n'est pas dans ce menu. Pour la montrer en direct, voir la [section 4](#4-variante--drsir-one-hot-avec-démarrage-à-chaud). Ses résultats sont de toute façon visibles dans l'onglet « Résultats » (scène 12).

---

### Scène 11 — Changement d'heure de trafic (0:45)

1. Cliquez sur **Arrêter** : le texte devient `aucun trafic`, un repère gris apparaît, et le débit et le délai chutent au cycle suivant.
2. Dans le menu **Trafic**, choisissez une **heure creuse** (par exemple `03:00`), puis cliquez sur **Démarrer**.
3. Revenez ensuite à **11:00** (heure de pointe) et cliquez sur **Démarrer**.

**À dire** :
> « Les matrices de trafic sont les vraies matrices GÉANT, une par heure de la journée, mises à l'échelle avec la même règle pour les deux topologies : à l'heure de pointe, le lien le plus chargé en routage par plus court chemin est à 100 % de sa capacité. »

---

### Scène 12 — Onglet « Résultats » et clôture (1:30)

1. Cliquez sur l'onglet **Résultats**, en haut à droite.
2. **Campagne** : choisissez `standard · MININET` (la campagne v2 sur Mininet).
3. **Topologie** : `GÉANT 23 nœuds (Fig. 4)`, puis `BA 48 nœuds (Fig. 5)`.
4. **Métrique** : faites défiler stretch, délai, perte, débit, puis **perte de bout en bout (vérité terrain)**.
5. Montrez le **tableau des moyennes** à droite, avec les 8 algorithmes dont **DRSIR one-hot + chaud\***.
6. Choisissez ensuite une campagne `full · SIMULÉ` : le badge passe en **SIMULÉ**.

**À dire** :
> « Cet onglet reprend la disposition des figures 4 et 5 de l'article. Sur 48 nœuds, DRSIR réduit le délai moyen des liens de 22 % par rapport à RSIR, l'article annonçait 24 %, et notre variante one-hot avec démarrage à chaud ramène la perte de bout en bout à 0,19 %. Sur GÉANT, en revanche, l'agent d'origine fait moins bien que l'article, à cause du codage à un seul neurone. Les résultats simulés sont toujours étiquetés comme tels et jamais mélangés aux mesures Mininet. »

**Arrêt propre**, à filmer pour finir :

```bash
make stop                 # terminal 2 : « stack stopped »
# terminal 1 : Ctrl+C     → « [dataplane] stopped », Mininet est nettoyé
make status               # « no stack running »
```

**Conclusion à dire** :
> « Une commande démarre la solution, une commande l'arrête, et chaque mesure est enregistrée et reproductible. Merci de votre attention. »

---

### Scène 13 — *(optionnelle)* BA-48 : 48 nœuds, 2 256 paires (2:00)

Si le temps le permet, enchaînez juste avant la scène 12, avec le démon du terminal 1 toujours actif :

```bash
make stop
make demo-ba48            # Barabási-Albert 48 nœuds, heure de pointe TM-10
```

1. Attendez 40 secondes, puis rechargez le navigateur (F5). Le badge et la topologie changent.
2. Montrez le **nœud 1**, le plus connecté (degré 20), et ses liens très chargés.
3. **Juste après le passage d'un cycle**, cliquez sur le lien **1–3**, puis **« Mettre le lien en panne »**.
4. Panneau **Réaction** : total ≈ **4 à 6 s** contre **9,8 s** dans l'article. Le recalcul des 20 chemins des 2 256 paires prend environ 2 s, et l'installation de 0,4 à 2 s selon le nombre de paires reroutées.
5. Rétablissez le lien.

**À dire** :
> « Sur 48 nœuds, la réaction est dominée par le recalcul des chemins candidats et par l'installation des règles : un agent réentraîné de zéro reroute presque toutes les paires. Elle reste sous les 9,8 secondes annoncées par l'article. »

---

### Scène 14 — *(optionnelle)* Mode secours simulé (0:45)

Il sert si Mininet pose problème le jour de la présentation. Il ne demande aucun droit root.

```bash
make stop
make demo-sim             # ou : make demo-ba48-sim
```

Montrez le **badge orange « SIMULÉ »** et le **bandeau** sous l'en-tête : « Backend simulé : toutes les valeurs affichées sont simulées (modèle fluide), pas des mesures Mininet. » Le tableau de bord, les commandes et les panneaux fonctionnent exactement de la même façon.

**À dire** :
> « Nous avons aussi écrit un simulateur qui produit exactement les mêmes dépôts de données. Il nous a servi au développement et aux tests automatiques, et il est toujours clairement signalé comme simulé. »

---

## 4. Variante : DRSIR one-hot avec démarrage à chaud

Cette variante n'apparaît pas dans le menu **Algorithme** du tableau de bord. Pour la lancer en direct, à la place de `make demo` :

```bash
uv run python -m drsir.launcher start --backend mininet --topology geant23 \
    --algorithm drsir_onehot --tm TM-11 --dashboard --set dqn.warm_start=true
```

Pour BA-48, remplacez `geant23` par `ba48` et `TM-11` par `TM-10`. Le tableau de bord affiche alors « DRSIR one-hot\* ». Précisez à voix haute que le démarrage à chaud est activé : les poids du réseau sont conservés d'un cycle à l'autre. Le signe visible est la tuile **Chemins modifiés**, qui baisse nettement par rapport au one-hot sans démarrage à chaud, surtout sur BA-48.

---

## 5. Si quelque chose se passe mal pendant l'enregistrement

| Symptôme | Que faire |
|---|---|
| `data-plane daemon not started? (no token ...)` | Le terminal 1 n'est pas lancé ou a été fermé : `sudo bash scripts/dataplane.sh`. |
| `a stack is already running` | `make stop`, puis relancez. |
| `port 6653 already in use` | Un contrôleur est resté actif : `make stop`, sinon `pkill -f ryu-manager`. |
| Le tableau de bord affiche « AUCUNE EXÉCUTION » | Aucune pile n'est lancée : `make demo`, puis F5. |
| Les tuiles restent à « – » | Attendez un ou deux cycles de 10 s ; le premier cycle part des routes de démarrage. |
| Le graphe ne se met pas à jour après un changement de topologie | Rechargez la page (F5). |
| Temps de réaction très supérieurs à ceux de ce document | La machine est chargée (navigateur, IDE, VM) : fermez ce qui tourne et refaites la scène. |
| Total de réaction anormalement long, alors que la barre « Mesuré » est normale | La panne est tombée pendant un cycle : déclenchez-la juste après le passage du compteur « Cycle ». |
| Reste de Mininet après un plantage | `sudo mn -c`. Le démon le fait aussi au démarrage et à l'arrêt. |
| Mininet refuse de démarrer le jour J | Mode secours : `make demo-sim` (scène 14). |

---

## 6. Aide-mémoire

### Commandes

| Commande | Effet |
|---|---|
| `sudo bash scripts/dataplane.sh` | Plan de données root (terminal 1, à laisser ouvert) |
| `make demo` | GÉANT 23 nœuds, TM-11, DRSIR, tableau de bord, sur Mininet |
| `make demo-ba48` | BA 48 nœuds, TM-10, DRSIR, tableau de bord, sur Mininet |
| `make demo-sim` / `make demo-ba48-sim` | Les mêmes démos sur le simulateur, sans root |
| `make start BACKEND=mininet TOPO=geant23 ALGO=rsir TM=TM-05` | Pile au choix |
| `make status` | État des processus |
| `make stop` | Arrêt de la pile |
| http://127.0.0.1:8050 | Tableau de bord |

### Fonctionnalités du tableau de bord

| Zone | Fonctionnalité |
|---|---|
| En-tête | Badge MININET / SIMULÉ, topologie, menu des 8 algorithmes, choix de l'heure de trafic, boutons Démarrer / Arrêter, état du trafic, onglets |
| Indicateurs | Délai, perte, débit, stretch, algorithme et déclencheur, cycle et compte à rebours, t_lear / t_inst, chemins modifiés |
| Graphe | Charge des liens en couleur et en épaisseur, capacités affichables, lien en panne (✕ rouge), clic sur un lien ou sur deux nœuds |
| Détails d'un lien | Capacité, état, utilisation, mesures dans les deux sens, bouton de panne ou de rétablissement |
| Détails d'une paire | Chemin installé (orange), plus court chemin (pointillé), 20 candidats avec coût R et valeur Q |
| Courbes | Délai, perte et débit par cycle, repères de panne, rétablissement, algorithme et trafic |
| Agent | Coût par épisode, nombre d'épisodes, ε final, perte MSE, durée d'entraînement |
| Réaction | Détection, k chemins, apprentissage, lecture des compteurs, installation, comparés à l'article ; temps de bout en bout et paires reroutées |
| Journal | Événements horodatés (pannes, cycles, installations, trafic) |
| Onglet Résultats | Choix de la campagne, de la topologie et de la métrique, courbes heure par heure, tableau des moyennes, badge MININET / SIMULÉ |

### Valeurs de référence à citer

| Mesure | Notre banc (Mininet) | Article |
|---|---|---|
| Réaction à une panne, GÉANT | ≈ 1,6 s | 7,9 s |
| Réaction à une panne, BA-48 | ≈ 4 à 6 s | 9,8 s |
| Délai des liens, DRSIR contre RSIR, BA-48 | 22 % plus bas | 24 % plus bas |
| Perte de bout en bout, BA-48 | DRSIR 1,34 % ; one-hot + chaud 0,19 % ; RSIR 5,59 % | — |
| Apprentissage par cycle | ≈ 0,6 s (DRSIR, GÉANT) ; ≈ 4 s (one-hot) | 5,3 s |

---

*Projet DRSIR — INSAT, RT4, module Réseaux haut débit (Mr. Karoui Kamel), année universitaire 2026/2027. Équipe : Meryem Karoui, Mariem Ouertani, Tesnime Jamali, Eya Bargouth, Mohamed Achouri, Youssef Belabed, Lina Mahfoudhi.*
