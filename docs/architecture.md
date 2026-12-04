# Architecture et audit des sources

Ce document reprend ce qui reste utile du plan initial du projet (phase 0, 28 novembre 2026) : l'architecture
retenue, les choix techniques et ce que l'audit des sources a révélé. Les décisions prises ensuite, et tous les
écarts par rapport à l'article ou à notre rapport de conception, sont dans [`ecarts.md`](ecarts.md).

## 1. Architecture

Quatre processus, qui ne communiquent que par des fichiers (les trois dépôts de données) et par deux API locales.

```
 root, python3 système            sans privilèges, .venv-ryu (3.9)     sans privilèges, .venv (3.12)
┌─────────────────────────┐ OF1.3 ┌──────────────────────────────┐   ┌──────────────────────────────┐
│ Plan de données         │◄─────►│ Contrôleur ryu-manager       │   │ Processus de connaissance    │
│  Mininet + Open vSwitch │ :6653 │  Monitoring (découverte,     │   │  PathStateProcessor          │
│  générateur de trafic   │       │   statistiques, sondes LLDP, │   │  RoutingModule (DQNAgent...) │
│  API 127.0.0.1:8051     │       │   écho, détection de pannes) │   │  RSIR, Dijkstra              │
│  + jeton                │       │  Installation (règles,       │   └──────────────┬───────────────┘
└──────────▲──────────────┘       │   barrières)                 │                  │
           │ actions autorisées   └──────────────┬───────────────┘                  │
┌──────────┴──────────────┐                      │       runs/<exécution>/repos/ (écriture atomique)
│ Tableau de bord         │◄─────────────────────┴─── network_data, path_state, routing_paths
│ FastAPI + SSE           │                           + timeseries.sqlite
│ 127.0.0.1:8050          │
└─────────────────────────┘
```

- **Trois dépôts de données** (fichiers JSON écrits de façon atomique, numérotés par `seq`) :
  - *Network Data* : écrit par le module Monitoring (application Ryu, ou le simulateur) ;
  - *Path-state* : écrit par `PathStateProcessor` ;
  - *Routing Paths* : écrit par le processus de connaissance, lu par le module Installation.
- Le processus de connaissance ne tourne jamais dans Ryu (eventlet) : il a son propre environnement Python.
- Le backend **sim** remplace le plan de données **et** les deux applications Ryu. Il écrit le même dépôt
  Network Data et lit le même dépôt Routing Paths ; tout le reste est le même code.
- Seul le démon du plan de données tourne en root. Il n'écoute que sur 127.0.0.1 et n'accepte qu'une liste fixe
  d'actions, authentifiées par un jeton (`runs/.dataplane/token`, lisible par l'utilisateur seul). À l'arrêt, il
  arrête Mininet et nettoie les ponts OVS.
- Convention de ports, identique sur les deux backends : le commutateur *i* a le dpid *i* et l'hôte h*i*
  (10.0.0.*i*) sur le port 1 ; les voisins prennent les ports 2, 3... par identifiant croissant.

## 2. Choix techniques

- **PyTorch (roue CPU)** au lieu de TensorFlow 2.2, qui n'existe pas pour les Python actuels. Initialisation de
  Glorot uniforme, biais nuls, optimiseur Adam, comme chez les auteurs.
- **Découverte et délai sans modifier Ryu** : nos propres trames LLDP, avec un TLV d'horodatage, envoyées par
  packet-out sur chaque port. Une même sonde donne le lien et son temps de traversée ; le RTT d'écho est mesuré
  pour chaque commutateur à chaque cycle (minimum de trois mesures).
- **Détection des changements** : événements OpenFlow PortStatus (immédiats), plus un relevé périodique des
  ports toutes les secondes (`t_chad`).
- **Installation** : une règle par paire (`eth_type=IPv4, ipv4_src, ipv4_dst`). Pour une paire dont le chemin
  change, le nouveau chemin est écrit de la sortie vers l'entrée, avec une barrière par commutateur, puis les
  anciennes règles sont supprimées : ni boucle ni trou noir pendant la transition. Routes de démarrage : plus
  courts chemins en nombre de sauts.
- **ARP statique**, commutateurs en `fail-mode=secure`, OpenFlow 1.3 seulement, jamais d'inondation.
- **Trafic** : `udpgen` (par défaut), un émetteur et un récepteur par hôte, en Python standard. Les paquets
  portent un numéro de séquence et un horodatage : les récepteurs donnent la perte et le délai de bout en bout,
  vérité terrain indépendante des mesures du contrôleur. `iperf3` reste disponible, comme chez les auteurs.
- **Mise à l'échelle** : un facteur multiplie à la fois les capacités et le trafic (0,1 pour BA-48, limite de
  l'ordinateur portable) ; il est enregistré avec chaque exécution.

## 3. Audit des sources

Sources lues : notre rapport de conception, l'article (14 pages), les dépôts des auteurs aux commits `27a5118`
(DRSIR) et `e0d1db7` (RSIR).

1. **Aucune licence** dans les dépôts des auteurs : tous droits réservés. Aucun de leurs fichiers n'est versionné ;
   `scripts/fetch_data.sh` les télécharge dans `third_party/` et convertit ce qui est nécessaire dans `data/`
   (non versionnés).
2. **La topologie à 23 nœuds est GÉANT (jeu TOTEM)** : la liste de 37 liens des auteurs correspond exactement,
   mêmes identifiants. Capacités : 19 × 100 Mbit/s, 14 × 25 Mbit/s, 4 × 1,55 Mbit/s (le « 1 % » de l'article
   est une coquille pour 11 %).
3. **Les matrices de trafic de GÉANT ne sont dans aucun des deux dépôts.** Elles ont été retrouvées dans le jeu
   public TOTEM : journée du 2 janvier 2005, heure de l'article *h* = heure du jeu (*h* + 12) mod 24 ; les totaux
   coïncident avec ceux de l'article (voir `ecarts.md`, section 1).
4. **La topologie à 48 nœuds a 92 liens, pas 60** : le graphe des auteurs est un Barabási-Albert (48, m = 2), qui a
   toujours 92 arêtes. Nous utilisons leur graphe.
5. **Matrices BA-48** : 14 matrices générées par TMGen, 1 568 flux chacune, 6 à 8,5 Gbit/s au total sur des liens
   de 100 Mbit/s. Les auteurs lancent un serveur iperf3 par flux (environ 3 100 processus).
6. **Code DQN des auteurs comparé à l'article** :
   - règle ε standard (exploration avec la probabilité ε), malgré le texte de l'équation 8 ; plancher 0,05 ; ε reste
     à 1 jusqu'au pas 400, puis décroît ;
   - taux d'apprentissage 0,01 (Adam), mémoire de 100 000 transitions, perte quadratique moyenne ;
   - en fonctionnement : 40 épisodes (23 nœuds) ou 50 (48 nœuds) de 30 pas, nouvel agent à chaque cycle ;
   - l'état est l'indice brut de la paire, en un seul nombre ; l'état suivant suit un parcours fixe des indices,
     indépendant de l'action ;
   - récompense `1 + n(1/bwa) + n(d) + n(l)`, normalisation Min-Max par paire sur ses k chemins, vers [0, 100] ;
   - **défaut** : la mise à jour du réseau cible modifie une liste que le modèle ne lit pas ; le réseau cible
     garde donc son initialisation aléatoire. Nous synchronisons correctement, et gardons ce comportement en
     option.
7. **RSIR des auteurs (tabulaire)** : α = 0,98 en fonctionnement, γ = 0,1, table Q initialisée au hasard,
   ε = 0,8 utilisé comme probabilité d'**exploiter**, 800 épisodes (23 nœuds) ou 2 500 (48 nœuds). **Défaut** :
   la cible utilise `np.argmin` (un indice) au lieu de `np.min` ; corrigé.
8. **Mesures des auteurs comparées à l'article** : bande utilisée = (Δtx + Δrx)/p par port ; perte cumulée
   depuis le démarrage, pas sur l'intervalle. Nous appliquons les formules par intervalle du rapport, et
   documentons la différence.
9. **Aucun script de topologie Mininet** dans les dépôts : délai de propagation, taille des files et capacité
   des liens d'hôte ne sont précisés nulle part (choix dans `ecarts.md`).

## 4. Risques identifiés au départ, et ce qu'ils sont devenus

- **Pertes invisibles aux compteurs de ports sur Mininet** (les files `tc` jettent avant le compteur tx de la
  veth) : confirmé en phase 4. La perte est calculée à partir des compteurs des règles de chaque paire
  (`loss_formula: auto`), validée contre les récepteurs.
- **Ryu sur Python 3.9** : isolé dans `.venv-ryu` avec des versions figées ; aucune modification de Ryu.
- **Débit de l'ordinateur portable** : facteur d'échelle et générateur `udpgen` ; le générateur est exact jusqu'à
  1,7 Gbit/s sur la machine de mesure.

## 5. Machine de mesure

Kali Linux 2026.1 (noyau 6.18), Ryzen 5 5600H (6 cœurs, 12 fils), 30 Go de RAM ; Mininet 2.3.0, Open vSwitch
4.0.0, Ryu 4.34 (Python 3.9), PyTorch CPU (Python 3.12). Aucun GPU utilisé : les réseaux de neurones sont petits
(une couche cachée de 50 neurones).
