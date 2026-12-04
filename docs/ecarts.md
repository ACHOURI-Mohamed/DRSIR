# Écarts par rapport à l'article et à notre rapport de conception

Ce document liste **tous** les écarts entre notre implémentation, l'article DRSIR
(Casas-Velasco et al., IEEE TNSM, DOI 10.1109/TNSM.2021.3132491), notre rapport de
conception (`livrables/rapport_conception.pdf`) et le code de référence des auteurs
(github.com/danielaCasasv/DRSIR-DRL-routing-approach-for-SDN, commit `27a5118`).
Chaque choix est configurable dans `config/default.yaml` (clé indiquée entre crochets).

Légende : **A** = article, **R** = notre rapport, **C** = code des auteurs.

## 1. Données et topologies

| # | Sujet | A / R | C (constaté) | Notre choix |
|---|---|---|---|---|
| D1 | Liens de la topologie à 48 nœuds | 60 liens à 100 Mbit/s | graphe Barabási-Albert m=2 : **92 liens** (`graph_48Nodes.json`, `topo_48.json`) ; un BA(48, 2) a toujours 92 arêtes | **92 liens** du graphe des auteurs (décision utilisateur Q1) |
| D2 | Répartition des capacités GÉANT | 50 % / 40 % / **1 %** | 19 × 100, 14 × 25, **4 × 1,55** Mbit/s (51 % / 38 % / 11 %) | capacités des auteurs (`bw_r.txt`) ; le « 1 % » de l'article est une coquille |
| D3 | Matrices de trafic GÉANT (23 nœuds) | « 16 matrices publiques GÉANT », sans identification | absentes des deux dépôts | **identifiées exactement** dans le jeu TOTEM (Uhlig et al. 2006) : créneaux pleins du **2005-01-02**, heure article *h* = heure du jeu *(h+12) mod 24* ; écart relatif max des totaux 6,6·10⁻⁶ ; le trafic d'un nœud vers lui-même est retiré (il ne traverse pas le réseau) |
| D4 | Échelle du trafic GÉANT | capacités divisées par 100, échelle du trafic non dite | commentaire `/100 to scale to mininet` dans le script | matrice × 0,01 [`traffic.tm_scale: auto`] |
| D5 | Totaux des matrices à 48 nœuds | axe de la Fig. 5 : 12 348 à 18 522 Mbit/s | scripts iperf3 : 5 647 à 8 471 Mbit/s, rapport constant 2,187 | débits des scripts des auteurs (lus dans le texte des scripts, jamais via `pickle`) |
| D6 | Délai de propagation, taille de file, débit des liens hôtes | non précisés | aucun script de topologie Mininet publié | 0 ms, file Linux par défaut (1000 paquets), liens hôtes non bridés [`sim.queue_pkts`, `delay_ms` par lien] |
| D10 | **Calibrage du trafic (campagne v2)** | non précisé | GÉANT : matrices × 0,01 (« /100 to scale to mininet ») ; 48 nœuds : débits des scripts sans facteur (5,6 à 8,5 Gbit/s sur des liens à 100 Mbit/s) | **une seule règle pour les deux topologies** : facteur de trafic tel qu'à l'heure la plus chargée de la journée, le lien le plus chargé sous routage en nombre de sauts soit à 100 % de sa capacité. GÉANT × 0,01305 (× 1,3 par rapport aux auteurs), BA-48 × 0,1712 (÷ 5,8). Avec les facteurs des auteurs, GÉANT ne dépasse jamais 77 % sur aucun lien, alors que BA-48 a 58 à 90 liens orientés sur 184 au-delà de 100 % (jusqu'à 5,8 ×) : les deux topologies n'étaient pas dans le même régime. Détails en section 8 [`traffic.calibration: peak_hops` ; `authors` = campagne v1] |
| D8 | Échelle du trafic à 48 nœuds | liens à 100 Mbit/s, trafic des matrices (6 à 8,5 Gbit/s) | — | capacités **et** trafic multipliés par 0,1 (liens à 10 Mbit/s, 0,6 à 0,85 Gbit/s) : mesuré, le générateur reste exact jusqu'à 1,7 Gbit/s (99,5 à 100,6 % du trafic demandé) et la perte moyenne des liens ne dépend pas de l'échelle (0,110 à 0,112 entre 0,05 et 0,2). Les rapports d'utilisation sont donc conservés [`traffic.scale: auto`] |
| D9 | Générateur de trafic | iperf3 UDP sans régulation, un serveur par flux | — | `udpgen` : un émetteur et un récepteur par hôte (1 568 flux à 48 nœuds), rafales non régulées toutes les 5 ms ; numéros de séquence et horodatages pour une vérité terrain de bout en bout |
| D7 | Licence | — | aucun fichier de licence dans les dépôts | rien n'est copié dans le dépôt : `scripts/fetch_data.sh` télécharge et convertit dans `data/` (ignoré par git) |

## 2. Agent DQN (Algorithme 1)

| # | Sujet | A / R | C (constaté) | Notre choix |
|---|---|---|---|---|
| Q1 | Sens de la règle ε-greedy | A (Éq. 8) : exploite si x < ε (contradictoire avec ε_max = 1) ; R (Annexe 1) : aléatoire avec probabilité ε | aléatoire avec probabilité ε | règle standard de R |
| Q2 | ε minimal | non donné | 0,05 (23 nœuds), 0,005 (réglage 48 nœuds) | ε = max(0,05 ; ε_max − steps·decr) [`dqn.eps_min`] |
| Q3 | Décroissance de ε | ε = ε_max − steps·decr | ε_max effectif = ε_max + decr·rss : ε reste à 1 jusqu'au pas 400 puis décroît | **depuis la campagne v2 : formule des auteurs** (`DRL_paths_threading.py` : max_explore = 1, anneal 1/400, rss 400) ; la campagne v1 utilisait la formule de R [`dqn.eps_schedule`] |
| Q4 | Codage de l'état | 1 neurone d'entrée | indice brut de la paire (0 à 505 / 0 à 2255) en float32, non normalisé (`state = [np.float32(env.obs_space.index((src,dst)))]`) | **depuis la campagne v2 : indice brut, comme les auteurs** (demande de l'utilisateur après la campagne v1 : « si notre agent ne correspond pas au leur, le corriger ») ; la campagne v1 utilisait l'indice ramené à [0, 1] (ancienne décision Q3) [`dqn.state_encoding: scalar_raw`, `scalar`, `onehot`] |
| Q5 | État suivant | « la paire suivante », non précisé | successeur déterministe en « zig-zag » de l'indice, indépendant de l'action ; épisode = 30 pas ; pas de masque terminal | idem [`dqn.next_state`] |
| Q6 | Récompense | R = β₁/b̂w + β₂d̂ + β₃l̂ | 1 + n(1/bwa) + n(d) + n(l), Min-Max **par paire** sur ses k chemins vers [0, 100], valeur 50 si tous égaux, bwa plancher 0,001 | forme des auteurs (décision Q2) ; forme littérale de R disponible [`reward.form: report`] |
| Q7 | Réseau cible | copié tous les tup pas | **bogue** : `update_target_network()` remplace une liste que le modèle ne lit pas ; le réseau cible garde ses poids initiaux aléatoires | synchronisation correcte (Algorithme 1, ligne 16) ; le bogue est reproductible pour mesure [`dqn.target_sync: false`], effet mesuré en section 8 |
| Q12 | Dernière transition d'un épisode | — | `Agent.step()` mémorise (S, A, R, S′) à l'appel **suivant** et `handle_episode_start()` l'efface : la 30ᵉ transition de chaque épisode n'est jamais mémorisée (29 sur 30) | **depuis la campagne v2 : comme les auteurs** ; v1 mémorisait les 30 [`dqn.store_last_transition`] |
| Q8 | Hyperparamètres non publiés | — | Adam lr = 0,01, mémoire 100 000, perte MSE moyenne sur le mini-lot | idem |
| Q9 | Épisodes en fonctionnement | 200 × 30 pour le réglage seulement | 40 épisodes (23 nœuds), 50 (48 nœuds), nouvel agent à chaque cycle | idem [`dqn.episodes: auto`, `dqn.warm_start`] |
| Q11 | Amélioration proposée (hors article) | — | — | `drsir_onehot` : état codé en one-hot et 200 épisodes par cycle (le balayage de la Fig. 2 montre qu'il faut environ 200 épisodes en one-hot) ; t_lear ≈ 4 s (23 nœuds) et 6,5 s (48 nœuds), toujours inférieur à t_mon |
| Q10 | Cadre logiciel | TensorFlow 2.2 | TensorFlow 2.2 | PyTorch (TF 2.2 n'existe pas pour Python 3.12) ; mêmes initialisation (Glorot uniforme), activation et optimiseur |

## 3. Mesures (Processing Module)

| # | Sujet | A / R | C (constaté) | Notre choix |
|---|---|---|---|---|
| M1 | Perte d'un lien | l = (btx_t1 − brx_t2)/btx_t1, en octets | paquets **cumulés depuis le démarrage** : (tx_pkts − rx_pkts)/tx_pkts | octets émis et reçus **pendant l'intervalle** [t1, t2] (seule lecture cohérente de la formule avec des compteurs cumulés) [`processing.loss_formula`] |
| M2 | Débit utilisé | bwu = (b_t2 − b_t1)/p | (Δtx + Δrx)/p par port, puis min des deux extrémités pour bwa | octets émis par le port amont [`processing.used_bw_direction`] |
| M3 | Unités | — | kbit/s, ms, pourcentages | Mbit/s, ms, ratio dans [0, 1] |
| M5 | **Perte sur Mininet** | btx = octets émis | — | **mesuré et prouvé** (validation Phase 4, `docs/results/phase4_validation`) : Mininet jette les paquets dans la file HTB **avant** le compteur d'émission du port (et OVS `tx_dropped` reste à 0) ; la formule du rapport lit **0,0 %** sur un lien saturé dont la perte réelle est **51,3 %** (mesurée par les récepteurs). btx est donc pris sur les compteurs d'octets des règles de paire qui sortent vers ce port (octets remis au port avant la file, toujours en OpenFlow) : **51,5 %**. Les règles existantes sont modifiées (MODIFY_STRICT) et non réécrites, pour garder leurs compteurs. Sur le simulateur, la formule des ports reste utilisée [`processing.loss_formula: auto`]. **Limite** : quand les routes changent à chaque cycle, une règle qui change de port en cours d'intervalle compte tous ses octets sur le nouveau port, ce qui peut surestimer la perte (ex. : DRSIR one-hot sur GÉANT, 6,1 % de perte par lien contre 0 % mesuré par les récepteurs). La colonne « perte e2e » (vérité terrain des récepteurs) fait foi dans ce cas |
| M6 | Estimation du délai | une sonde LLDP et un echo | — | minimum de 3 echos (mesurés avant les sondes LLDP) et de 3 tournées LLDP espacées : avec une seule mesure en rafale, les echos attendaient derrière les packet-in LLDP et le délai était sous-estimé de 0,2 à 1,7 ms ; après correction, les 24 liens de debug8 sont à ±1 ms des délais configurés [`monitoring.echo_samples`, `monitoring.lldp_rounds`] |
| M7 | **Attribution des octets offerts (campagne v2)** | — | — | les compteurs des règles de paire sont aussi lus **juste avant chaque installation** (`OfferedAccumulator`, `DrsirInstaller.install`) : les octets d'une règle sont attribués au port qu'elle utilisait à ce moment. Corrige la limite de M5 (perte fantôme sur le nouveau port quand une route change en cours d'intervalle) ; coût : une lecture des compteurs des commutateurs concernés, incluse dans t_inst (mesurée : 0,13 s en moyenne sur GÉANT, 0,76 s sur BA-48, voir 8.5 et 9.3 ; une première version de cette ligne disait « quelques ms », c'était faux). Voir section 8 [`monitoring.offered_attribution: snapshot` ; `interval` = campagne v1] |
| M8 | **Paire absente du document de routes (29 nov. 2026, section 9)** | — | — | une paire sans chemin dans le document de routes **garde ses règles** (avant : elles étaient supprimées). Constaté : au démarrage, le processus de connaissance a calculé ses premières routes sur un document Network Data antérieur à la découverte des 23 derniers liens de BA-48 ; 924 paires étaient injoignables dans cette vue, leurs règles d'amorçage ont été supprimées et ces paires ont été en trou noir pendant 3,4 s (1,0 % de perte e2e sur l'exécution). Même règle sur le simulateur. Les pannes des expériences ne déconnectent jamais le graphe : aucune paire n'est injoignable en régime normal |
| M9 | **Perte de bout en bout (29 nov. 2026, section 9)** | — | — | les émetteurs udpgen comptent les paquets dus par flux (`sent_h*.json`), les récepteurs vident la file 1,5 s après l'arrêt avant leur dernier relevé. Perte e2e = 1 − reçus / émis sur **tous** les flux : un flux qui ne reçoit rien compte pour 100 %. L'ancienne formule (trous de séquence entre le premier et le dernier paquet reçu) ignorait un flux sans réception et les pertes en tête de flux : sur un test à trois flux coupés sur six, elle donnait **0 %** au lieu de 50 %. Elle reste affichée (« séquences, v2 ») pour comparer avec v2 |
| M4 | Bornage des mesures | — | bwa plancher 0,001 | perte bornée à [0, 1], bwa > 0,001, délai ≥ 0 ; chaque bornage est compté et publié (`clamps`) |

## 4. Algorithmes de comparaison

| # | Sujet | A / R | C (constaté) | Notre choix |
|---|---|---|---|---|
| B1 | Poids de Dijkstra_bw | « bande passante disponible » | 1/bwa (plancher 0,005) | 1/bwa |
| B2 | Poids de Dijkstra_comp | Éq. 9 : 1/bwa + d + l | n(1/bwa) + n(d) + n(l), Min-Max **sur tous les liens** vers [0, 100] (avec appariement des valeurs par ordre d'insertion de trois dictionnaires) | forme des auteurs, cohérente avec Q6 ; Éq. 9 brute disponible [`baselines.comp_form: equation9`] |
| B3 | Mise à jour Q de RSIR (chemins) | Éq. 1 : R + γ·min Q(s′) | **bogue** : `np.argmin` (un indice) au lieu de `np.min` (une valeur) | formule correcte |
| B4 | Exploration de RSIR | ε-greedy | ε = 0,8 utilisé comme probabilité d'**exploiter** ; α = 0,98 en fonctionnement (0,9 au réglage) ; Q initialisée aléatoirement ; 800 épisodes (23 nœuds), 2 500 (48 nœuds) | idem |
| B5 | Stretch | rapport des longueurs | rapport des **nombres de nœuds** | rapport des **nombres de sauts** |

## 5. Environnement

| # | Sujet | Article | Ici |
|---|---|---|---|
| E1 | Plan de données | Mininet 2.2.2, OVS 2.3.1, Ubuntu 14.04, VM 8 Go | Mininet 2.3.0, OVS 4.0, Kali 2026.1, machine nue |
| E2 | Contrôleur | Ryu, Python 3.5 | Ryu 4.34, Python 3.9 (venv isolé), sans modifier `switches.py` |
| E3 | Simulateur | — | backend `sim` (modèle fluide, voir `docs/sim_model.md`) ; ses résultats sont toujours étiquetés « simulé » et jamais mélangés aux résultats Mininet |

## 6. Constats d'analyse (pas des écarts, mais à connaître pour la soutenance)

Résultats : `docs/results/fig2-*` (balayage de la Fig. 2, backend simulé, instantané GÉANT TM-11
et debug8, 200 épisodes × 30 pas, 10 répétitions). Données brutes : `runs/sweep-fig2-*/sweep_raw.csv`.

1. **La politique optimale se calcule exactement.** Dans le MDP de DRSIR, l'état suivant ne dépend
   pas de l'action (successeur fixe). Le problème est donc un bandit contextuel : la meilleure action
   d'une paire est simplement le chemin de coût immédiat minimal. Cela fournit une référence exacte
   pour juger l'agent (colonne `excess_cost` = surcoût moyen par paire par rapport à l'optimum).
2. **Avec l'encodage de l'article (un seul neurone d'entrée), l'agent choisit le même indice de
   chemin pour presque toutes les paires** (1,0 à 2,4 actions distinctes en moyenne sur 506 états).
   Q(s) est une fonction affine par morceaux de l'indice de la paire : elle ne peut pas représenter un
   choix différent pour chaque paire avec 1 200 à 6 000 pas d'apprentissage. Surcoût : 26 à 34
   (choix aléatoire : 47,6 ; toujours le plus court chemin : 34,7). En boucle fermée, toutes les
   paires changent alors de chemin ensemble d'un cycle à l'autre (oscillation observée sur le simulateur).
3. **L'encodage one-hot (amélioration proposée) divise le surcoût par environ 4,5** (6,5 contre 29,8,
   avec 16 actions distinctes), pour un temps d'apprentissage comparable.
4. **Tendances de la Fig. 2 retrouvées :** le coût baisse puis se stabilise vers l'épisode 60 ; une couche
   cachée est la plus rapide (1,35 s jusqu'à l'épisode 60, contre 1,65 / 1,99 / 2,33 s pour 2 / 3 / 4) ;
   γ = 0,1 est légèrement meilleur ; les autres paramètres ont peu d'effet avec l'encodage scalaire, ce qui
   s'explique par le point 2.
5. **Temps d'apprentissage** : 0,5 à 0,9 s par exécution de l'Algorithme 1 en fonctionnement (40 épisodes,
   GÉANT), contre 5,3 s dans l'article (machine et cadre logiciel différents).
6. **Campagne `standard` v1 sur Mininet** (`docs/results/campaign-standard-mininet` ; agent v1, calibrage des auteurs, attribution v1 de la perte ; voir la section 8 pour la v2), 6 matrices par
   topologie, 7 algorithmes, 10 cycles mesurés, 5 pannes par topologie et par agent, 88 unités sans échec) :
   - *GÉANT-23* : DRSIR (scalaire) a un délai moyen des liens bien plus haut que tous les autres
     (9,1 ms contre 0,02 à 2,3 ms), surtout à l'heure de pointe (45 ms à TM-11, perte e2e 2,7 %) :
     l'indice commun choisi pour toutes les paires fait passer beaucoup de trafic par un lien à
     1,55 Mbit/s. Le sens est **contraire** à l'article (DRSIR 14 % plus bas que RSIR). DRSIR one-hot :
     délai 0,07 ms et perte e2e 0,01 %.
   - *BA-48* (réseau surchargé) : DRSIR et DRSIR one-hot ont la perte la plus basse (vue contrôleur
     0,097 / 0,098 contre 0,12 à 0,17 ; e2e 0,48 / 0,43 contre 0,57 à 0,69), le stretch le plus bas
     et le débit le plus haut, comme dans l'article. Leur délai moyen des liens est en revanche le plus
     haut (268 / 313 ms contre 12 à 130 ms) : ils gardent plus de trafic sur des chemins courts, dont
     les files se remplissent, au lieu de le perdre ailleurs. Ici aussi, le sens est contraire à l'article
     pour le délai.
   - *Perte vue du contrôleur de DRSIR one-hot sur GÉANT* (≈ 5 %) alors que la perte e2e est ≈ 0 :
     c'est la limite M5. Les routes changent à chaque cycle (346 paires sur 506 en moyenne), et les
     compteurs des règles mélangent alors deux chemins. La perte e2e fait foi.
   - *Réactions* (5 pannes) : GÉANT 1,26 s (DRSIR) / 0,94 s (RSIR), BA-48 4,09 s / 3,59 s, contre 7,9 /
     5,4 / 9,8 / 7,3 s dans l'article. Sur BA-48, le recalcul des k chemins (`t_proc` ≈ 2,1 s) domine.
   - *Ressources* (BA-48) : DRSIR 27 % d'un cœur et 330 Mo, RSIR 25 % et 81 Mo (article 29 / 32 % et
     279 / 287 Mo). PyTorch explique l'écart de mémoire.
   - *Même campagne sur le simulateur* (`docs/results/campaign-standard-sim`, **SIMULÉ**, jamais mélangé
     aux chiffres Mininet) : mêmes tendances qualitatives. Sur BA-48, les deux DRSIR ont la perte e2e la
     plus basse (0,49 / 0,44 contre 0,71 à 0,86). Sur GÉANT, DRSIR scalaire a le délai le plus haut
     (128 ms contre 2 à 52 ms), et one-hot le réduit à 41 ms. Les valeurs absolues diffèrent de Mininet, car
     le modèle fluide représente les files d'attente autrement (`docs/sim_model.md`). Le t_chad simulé vaut
     1 s, car le simulateur détecte les changements au cycle de scrutation.
7. **Temps de réaction mesurés sur Mininet** (GÉANT-23, TM-11, DRSIR, 3 pannes + 3 rétablissements,
   `docs/results/phase5_closed_loop`) : t_chad = 0,020 s, t_lear = 0,556 s, t_inst = 0,018 s, réaction
   de bout en bout = 1,21 s (article : 1 s + 5,3 s + 1,6 s = 7,9 s). La détection passe par les messages
   OpenFlow PortStatus (immédiats) ; le t_chad = 1 s de l'article correspond à une période de scrutation
   (la nôtre, à 1 s, sert de filet de sécurité). Le recalcul des k chemins après le changement (≈ 0,5 s
   pour 506 paires) est mesuré à part (`t_proc`) et inclus dans le total.
8. **Oscillation en boucle fermée** : avec l'encodage scalaire, les 506 routes changent presque à chaque
   cycle (stretch qui alterne entre 1,0 et 1,6 à 2,5), conséquence directe du point 2.

## 7. Tableau de bord

Le graphe de topologie est dessiné en SVG. Cytoscape.js ne sert qu'au calcul de la disposition (mode sans
affichage) : son moteur de rendu canvas laissait parfois les nœuds et les étiquettes vides au premier
chargement du navigateur, ce qui n'est pas acceptable en démonstration.

## 8. Investigation après la campagne standard v1 (29 novembre 2026)

Demandée par l'utilisateur après la campagne v1. Commandes : `uv run python -m drsir.experiments.investigate
{traffic, dqn, simcheck, churn, bias, reaction, mininet-ab}`. Toutes les sorties (texte, CSV, JSON, figures)
sont dans `docs/results/investigation/`. Les instantanés Mininet utilisés sont copiés dans
`docs/results/investigation/snapshots/` (path_state.json du dernier cycle de DRSIR, TM-11, campagne v1).
Les valeurs par défaut modifiées sont listées explicitement en 8.5.

### 8.1 DRSIR scalaire : chemins choisis, valeurs Q, conformité au code des auteurs

**Comparaison ligne à ligne** avec le code de fonctionnement des auteurs (`SDNapps_proac/DRL_paths_threading.py`,
`RoutingGeant/DRL/dRSIR/23nodos/agent.py`, `environment_test_23nodes.py`, commit `27a5118`) :

| Élément | Auteurs | Notre v1 | v2 (défaut actuel) |
|---|---|---|---|
| Entrée du neurone | indice brut de la paire en float32, 0 à 505 (GÉANT) / 0 à 2255 (BA-48) : `[np.float32(env.obs_space.index((src,dst)))]` | indice / (n − 1), dans [0, 1] | **indice brut** |
| Épisodes × pas par cycle | 40 × 30 (23 nœuds), 50 × 30 (48 nœuds) ; agent neuf à chaque cycle | idem | idem |
| Pas d'apprentissage (gradient) | pas > rss = 400 : 800 (GÉANT), 1 100 (BA-48), lots de 15 | idem | idem |
| Taux d'apprentissage | Adam, lr = 0,01, β = (0,9 ; 0,999), ε = 1e-8 | idem | idem |
| Normalisation de la récompense | Min-Max **par paire** de 1/bwa, d, l vers [0, 100], tous égaux → 50, plus 1 : R ∈ [1, 301] ; plancher bwa 0,001 (en kbit/s chez les auteurs) | idem (plancher 0,001 Mbit/s, sans effet ici) | idem |
| ε | max_explore = 1 + rss·(1/400) = 2 : ε = 1 jusqu'au pas 400, puis 0,05 au pas 780 | ε = 1 − pas/400 (0,05 au pas 380) | **auteurs** |
| Dernière transition de l'épisode | jamais mémorisée (29 sur 30) | mémorisée | **auteurs** |
| Réseau cible | jamais synchronisé (bogue Q7) | synchronisé tous les 100 pas | synchronisé (bogue mesurable avec `dqn.target_sync: false`) |
| γ, lot, tup, rss, mémoire, couches | 0,1 ; 15 ; 100 ; 400 ; 100 000 ; 1 × 50 ReLU, Glorot | idem | idem |
| Masque d'actions | aucun | masque des actions invalides | idem ; **sans effet** : les 506 et 2 256 paires ont toutes 20 chemins |

**Conclusion : notre agent v1 ne correspondait pas** à celui des auteurs (entrée ramenée à [0, 1], calendrier de
ε, dernière transition). Il est corrigé : l'agent des auteurs est l'agent `drsir` par défaut depuis la v2.

**Histogramme de l'indice choisi et dispersion des valeurs Q** (`dqn_*.png`, `dqn_*.txt` ; 10 graines par
variante ; surcoût = coût moyen du chemin choisi moins le coût minimal de la paire, l'optimum étant exact car
l'état suivant ne dépend pas de l'action) :

| Instantané | Aléatoire | Meilleur indice fixe | v1 (notre) | Auteurs exact | Auteurs + bogue cible | One-hot, 200 épisodes |
|---|---|---|---|---|---|---|
| Mininet GÉANT TM-11 | 61,9 | 35,6 (indice 0) | 35,6 | 42,0 | 48,7 | **7,4** |
| Mininet BA-48 TM-11 | 127,5 | 92,6 (indice 1) | 95,1 | 110,7 | 106,4 | **67,6** |
| Simulé GÉANT TM-11 | 47,3 | 25,8 (indice 1) | 34,8 | 37,7 | 35,0 | **6,6** |

- Tous les agents scalaires **se réduisent à un indice dominant par exécution** : dans chaque exécution, 50 à
  100 % des paires reçoivent le même indice (v1 : 100 % sur les trois instantanés). L'indice dominant change
  d'une graine à l'autre (auteurs, GÉANT Mininet : 4, 0, 9, 0, 0, 0, 1, 2, 0, 0).
- **Dispersion des valeurs Q d'un état à l'autre** (écart-type sur les paires, moyenné sur les actions) :
  8 à 31 (GÉANT) et 17 à 62 (BA-48) pour les agents scalaires, contre 70 à 94 pour le tableau des coûts qu'ils
  devraient apprendre. Le réseau n'arrive pas à représenter un choix propre à chaque paire avec une entrée
  scalaire et 800 à 1 100 pas d'apprentissage.
- Les agents scalaires battent l'indice aléatoire (8 à 10 exécutions sur 10) mais **presque jamais le meilleur
  indice fixe** (0 ou 1 exécution sur 10). L'entrée brute des auteurs ne fait pas mieux que l'entrée [0, 1] :
  le résultat varie davantage d'une graine à l'autre. Le bogue du réseau cible change peu de chose (γ = 0,1).
- Le one-hot bat le meilleur indice fixe dans **10 exécutions sur 10** sur les trois instantanés.

**En boucle fermée sur le simulateur** (`simcheck_peak.txt`, calibrage v2, heure TM-11, 3 cycles de chauffe et
15 mesurés, 3 graines pour les agents, **SIMULÉ**) : perte e2e / délai e2e.

| Stratégie | GÉANT | BA-48 |
|---|---|---|
| DRSIR (auteurs, défaut v2) | 3,76 % / 214 ms | 5,06 % / 269 ms |
| DRSIR v1 | 2,10 % / 127 ms | 4,54 % / 256 ms |
| DRSIR one-hot | 0,88 % / 92 ms | 2,93 % / 142 ms |
| Indice aléatoire | 8,00 % / 386 ms | 7,35 % / 371 ms |
| Meilleur indice fixe | 0,00 % / 0,6 ms (indice 1) | 0,28 % / 72 ms (indice 0) |
| Dijkstra en nombre de sauts | 0,01 % / 7,7 ms | 0,09 % / 33 ms |
| RSIR | 0,11 % / 33 ms | 14,0 % / 747 ms |

DRSIR (toutes variantes) bat l'indice aléatoire mais **pas le meilleur indice fixe**, ni le plus court chemin,
sur les deux topologies. Avec ce calibrage (lien le plus chargé à 100 % sous le plus court chemin à l'heure de
pointe), allonger un chemin coûte presque toujours plus qu'il ne rapporte.

### 8.2 Calibrage du trafic

`traffic_calibration.txt` / `.csv` : pour chaque heure, trafic offert, capacité totale (somme des deux sens),
utilisation moyenne, 90ᵉ centile et maximale des liens orientés **sous routage en nombre de sauts** (chemins BFS
que le contrôleur installe au démarrage), et nombre de liens orientés au-delà de 100 %. Les rapports ne dépendent
pas de `traffic.scale`, qui multiplie capacités et trafic ensemble.

| | Trafic offert (échelle 1) | Util. moyenne | Util. max | Liens > 100 % |
|---|---|---|---|---|
| GÉANT, auteurs (× 0,01) | 50 à 97 Mbit/s (≤ 2,2 % de la capacité) | 4 à 9 % | 31 à 77 % | 0 / 74 |
| GÉANT, règle v2 (× 0,01305) | 66 à 127 Mbit/s | 6 à 11 % | 41 à **100 %** (TM-09) | 0 / 74 (un lien à 100,0 %) |
| BA-48, auteurs (× 1) | 5,6 à 8,5 Gbit/s (31 à 46 % de la capacité) | 81 à 122 % | 389 à 584 % | 58 à 90 / 184 |
| BA-48, règle v2 (× 0,1712) | 0,97 à 1,45 Gbit/s | 14 à 21 % | 67 à **100 %** (TM-10) | 0 / 184 |

**Comment les auteurs mettent les matrices à l'échelle** : il n'y a pas de règle commune. Pour GÉANT, les
capacités sont divisées par 100 et les matrices TOTEM aussi (commentaire « /100 to scale to mininet and it is in
kbps » dans leurs scripts iperf3). Pour 48 nœuds, le même commentaire figure dans le script, mais la division
n'est pas appliquée : les débits des scripts (moyenne 4,4 Mbit/s par flux, 1 568 flux) vont sur des liens à
100 Mbit/s. Leur générateur visait « 75 % of link capacities » (`generate_tms.py`, `mean_traffic = 20000`
kbit/s par paire), ce que le masque de 70 % des paires et le routage multi-sauts ne donnent pas.
Conséquence : GÉANT est peu chargé (aucun lien au-delà de 77 %) alors que BA-48 est saturé partout. Les deux
figures de l'article ne sont donc pas dans le même régime.

**Règle proposée et adoptée en v2** (même règle pour les deux topologies) : un facteur de trafic unique par
topologie, tel qu'à l'heure la plus chargée de la journée, le lien le plus chargé sous routage en nombre de sauts
soit exactement à 100 % de sa capacité (« le réseau est dimensionné pour le plus court chemin à la pointe »).
La cible (1,0) a été fixée **avant** toute mesure en boucle fermée avec ce calibrage ; c'est un paramètre
(`traffic.target_peak_util`), et les conclusions en dépendent : avec une cible plus haute, le plus court chemin
saturerait à la pointe et l'équilibrage de charge aurait plus à gagner. `traffic.scale` reste 0,1 pour BA-48
(liens à 10 Mbit/s, 97 à 145 Mbit/s offerts).

### 8.3 Changements de routes (churn) et biais de la perte vue du contrôleur

**Nouvel indicateur** : « Routes changées » = nombre moyen de paires dont le chemin change à chaque cycle, pour
chaque algorithme (colonne ajoutée à `RESULTATS.md` ; déjà affiché dans le tableau de bord). Campagne v1
(Mininet, moyenne des 6 heures) :

| | DRSIR | one-hot | RSIR | D_delay | D_loss | D_bw | D_comp |
|---|---|---|---|---|---|---|---|
| GÉANT (sur 506) | 320 | 363 | 476 | 131 | 369 | 157 | 453 |
| BA-48 (sur 2 256) | 1 429 | 1 236 | 2 220 | 1 540 | 2 197 | 2 058 | 2 206 |

**Le changement vient-il de la réinitialisation à chaque cycle ?** En partie seulement (`churn_peak.txt`,
`mininet_ab_geant23_TM-11.txt`) :
- *Même instantané, autre graine* (aucune variation du réseau) : l'agent des auteurs choisit un autre chemin pour
  **93 %** des paires en moyenne (v1 : 60 % ; one-hot : 70 %). Avec démarrage à chaud (les poids du cycle
  précédent) : 69 %, 20 % et 51 %. La graine fixe donne 0 % par construction sur un instantané identique (testé).
- *Boucle fermée, simulateur, TM-11* : la graine fixe et le démarrage à chaud ne suppriment pas le changement
  pour DRSIR scalaire (GÉANT : 473 → 374 et 486 ; BA-48 : 2 111 → 1 934 et 2 003). Pour le one-hot, le démarrage
  à chaud le réduit nettement sur BA-48 (2 118 → 878 paires, perte e2e 2,3 % → 0,0 %), moins sur GÉANT
  (442 → 410).
- *Mininet, GÉANT TM-11, 8 cycles mesurés, une exécution par variante (bruité)* : DRSIR auteurs 397 (graine par
  cycle), 430 (graine fixe), 491 (démarrage à chaud) ; one-hot 359 → 342 avec démarrage à chaud.
- Des algorithmes **sans aucun hasard** changent aussi beaucoup de routes : Dijkstra_delay 465 / 506 et
  Dijkstra_bw 176 / 506 sur le simulateur. Les routes déplacent la charge, la charge change les coûts, et les
  coûts changent les routes.

Conclusion : deux causes s'additionnent. (1) Le hasard de l'entraînement, à cause de l'effondrement sur un
indice dominant (point 8.1) : l'indice choisi dépend de la graine et de petites variations des coûts.
(2) La boucle de rétroaction de la charge, commune à tous les algorithmes sensibles à la charge. Fixer la graine
ne suffit pas.

**La récompense utilise-t-elle la perte biaisée ?** Oui. `Environment` lit `loss` dans le Path-state Data
Repository, calculée par `PathStateProcessor` (Éq. 4) à partir des pertes des liens, elles-mêmes calculées
sur Mininet avec les compteurs des règles (`flow_offered`, écart M5). Quantification sur la campagne v1
(`bias_v1.txt`) :
- Sur GÉANT, les récepteurs mesurent une perte de bout en bout quasi nulle pour la plupart des algorithmes
  (≤ 0,03 %), mais la perte moyenne des liens vue du contrôleur va de 0,33 % à **5,4 %** (one-hot). La perte
  du cycle c augmente avec le nombre de routes changées au cycle c − 1 (pente 2,9·10⁻⁵ par paire, r = 0,25 sur
  GÉANT ; r = 0,61 sur BA-48).
- Le biais croît avec la durée entre la lecture des compteurs et l'installation : une règle modifiée compte sur
  son nouveau port tous les octets de l'intervalle, y compris ceux des premières secondes, passés par l'ancien
  port. One-hot (t_lear ≈ 4,3 s) affiche 5,4 % de perte vue du contrôleur pour 0,01 % mesuré par les
  récepteurs ; DRSIR scalaire (t_lear ≈ 0,55 s) 0,8 % pour 0,45 % mesuré.
- **Effet sur la décision** : sur les instantanés GÉANT (où la vraie perte est ≈ 0), retirer le terme de perte
  de la récompense change le chemin optimal de **10 à 44 %** des paires selon l'algorithme qui a produit
  l'instantané (one-hot : 224 / 506). La normalisation Min-Max **par paire** amplifie le phénomène : l'écart de
  perte entre le meilleur et le pire chemin d'une paire (médiane : 0,03 à 0,16 selon l'instantané, 0,60 pour
  one-hot) est étiré sur [0, 100] et pèse autant que la bande passante et le délai.
- **Correction (M7)** : lecture des compteurs juste avant chaque installation. Vérifiée sur Mininet (GÉANT
  TM-11, one-hot, 8 cycles) : perte des liens vue du contrôleur **5,92 % → 0,54 %** (récepteurs : 0,01 % et
  0,06 %), avec un nombre de routes changées comparable (405 et 359). Coût : 73 ms de lecture avant
  l'installation, incluse dans t_inst.

### 8.4 Temps de réaction

`reaction_v1.txt` (campagne v1, Mininet, 5 pannes et 5 rétablissements par cas, moyennes en secondes) :

| Topologie | Agent | Changement | t_chad | t_proc (k chemins) | t_lear | t_inst | Total | Bout en bout |
|---|---|---|---|---|---|---|---|---|
| GÉANT | DRSIR | panne | 0,019 | 0,477 | 0,555 | 0,166 | 1,264 | 1,317 |
| GÉANT | DRSIR | rétablissement | 0,030 | 0,430 | 0,537 | 0,178 | 1,236 | 1,278 |
| GÉANT | RSIR | panne | 0,019 | 0,425 | 0,222 | 0,201 | 0,941 | 0,995 |
| GÉANT | RSIR | rétablissement | 0,029 | 0,441 | 0,224 | 0,165 | 0,913 | 0,962 |
| BA-48 | DRSIR | panne | 0,033 | 2,125 | 0,998 | 0,892 | 4,087 | 4,198 |
| BA-48 | DRSIR | rétablissement | 0,049 | 2,104 | 1,024 | 0,879 | 4,096 | 4,188 |
| BA-48 | RSIR | panne | 0,033 | 1,988 | 0,803 | 0,705 | 3,594 | 3,709 |
| BA-48 | RSIR | rétablissement | 0,051 | 2,038 | 0,806 | 0,652 | 3,622 | 3,732 |

- **Détection** : une panne est signalée par le message OpenFlow **PortStatus** envoyé par OVS dès que
  l'interface tombe (10 pannes sur 10 détectées par cette voie, champ `via: port_status` de `events.jsonl`).
  La scrutation à 1 s (`OFPPortDescStatsRequest`, `_chad_loop`) n'est qu'un filet de sécurité et n'a jamais
  servi. Un rétablissement est signalé quand la sonde LLDP, envoyée dès le PortStatus « up », est revenue
  **dans les deux sens** (d'où un t_chad un peu plus long). L'article donne t_chad = 1 s, qui correspond à une
  période de scrutation.
- **Pas d'entraînement pendant une réaction** : une réaction relance exactement le même calcul qu'un cycle
  périodique, avec un agent neuf. DRSIR : 40 × 30 = 1 200 pas, dont 800 pas de gradient (lots de 15) sur GÉANT ;
  50 × 30 = 1 500 pas, dont 1 100 de gradient sur BA-48. RSIR : 800 × 30 = 24 000 mises à jour tabulaires
  (GÉANT) et 2 500 × 30 = 75 000 (BA-48).
- t_proc (recalcul des 20 plus courts chemins de toutes les paires après le changement, algorithme de Yen) n'est
  pas compté séparément dans l'article. Il domine sur BA-48 (≈ 2,1 s pour 2 256 paires).

### 8.5 Campagne standard v2 sur Mininet

**Valeurs par défaut modifiées entre v1 et v2** (les valeurs v1 restent sélectionnables) :
`dqn.state_encoding: scalar_raw` (v1 : `scalar`), `dqn.eps_schedule: authors` (v1 : `report`),
`dqn.store_last_transition: false` (v1 : `true`), `traffic.calibration: peak_hops` (v1 : `authors`),
`monitoring.offered_attribution: snapshot` (v1 : `interval`). DRSIR one-hot hérite des deux premiers
changements (agent des auteurs, entrée one-hot, 200 épisodes, démarrage à froid). Ajouts sans effet par défaut :
`dqn.seed_mode`, `dqn.target_sync`, stratégies `diag_*`.

Résultats : `docs/results/campaign-standard-mininet-v2` (88 unités sur 88, 3 h 32, le 29 novembre 2026).
Moyennes des 6 heures, **perte et délai e2e** = récepteurs (vérité terrain) :

| | GÉANT perte e2e | GÉANT délai e2e (ms) | GÉANT routes changées | BA-48 perte e2e | BA-48 délai e2e (ms) | BA-48 routes changées |
|---|---|---|---|---|---|---|
| DRSIR | 1,28 % | 41,4 | 383 / 506 | 1,34 % | 90,0 | 1 978 / 2 256 |
| DRSIR one-hot | 0,02 % | 2,0 | 347 | 0,68 % | 30,7 | 1 680 |
| RSIR | 0,10 % | 5,5 | 452 | 5,59 % | 179,5 | 2 127 |
| Dijkstra_delay | 0,28 % | 12,4 | 154 | 8,81 % | 248,2 | 1 160 |
| Dijkstra_loss | 3,41 % | 41,1 | 347 | 11,87 % | 351,5 | 2 015 |
| Dijkstra_bw | 0,00 % | 0,2 | 160 | 0,00 % | 0,3 | 509 |
| Dijkstra_comp | 0,30 % | 9,5 | 413 | 31,25 % | 619,2 | 2 175 |

- **BA-48** : avec un trafic calibré (au lieu d'un réseau saturé partout), DRSIR a un délai moyen des liens
  22 % plus bas que RSIR (article : 24 %) et une perte 67 % plus basse : **même sens que l'article**, ce qui
  n'était pas le cas en v1 pour le délai. Mais Dijkstra_bw (stretch 1,00, perte e2e 0,00 %) fait mieux que
  tous les autres, et DRSIR one-hot fait mieux que DRSIR.
- **GÉANT** : DRSIR reste le plus mauvais en délai (42,5 ms en moyenne des liens contre 0,05 à 7,4 ms),
  **sens contraire** de l'article, pour la raison établie en 8.1 (indice dominant commun à toutes les paires).
- La perte vue du contrôleur est maintenant cohérente avec la perte e2e (GÉANT one-hot : 0,48 % contre 5,36 %
  en v1, pour 0,02 % mesuré), grâce à M7.
- **Temps de réaction plus longs qu'en v1** (GÉANT DRSIR 2,92 s contre 1,26 s ; BA-48 5,74 s contre 4,09 s).
  Deux causes mesurées : (1) la lecture des compteurs avant installation (M7) coûte en moyenne 0,13 s sur GÉANT
  et 0,76 s sur BA-48 (maximum 1,7 s, quelques lectures au-delà du délai de 0,5 s par commutateur), soit environ
  un tiers de t_inst ; (2) la machine était plus chargée pendant la v2 (navigateurs et bureau actifs) : t_proc et
  le t_lear de RSIR, dont le code n'a pas changé, ont augmenté de 60 à 100 % (RSIR GÉANT : 0,22 → 0,37 s ;
  t_proc GÉANT en réaction : 0,44 → 0,88 s). Les temps restent inférieurs à ceux de l'article (7,9 et 9,8 s).
- Ressources (BA-48) : DRSIR 36 % d'un cœur et 330 Mo, RSIR 32 % et 81 Mo (même remarque sur la charge).

## 9. Vérifications après la campagne v2 (29 novembre 2026, après-midi)

Demandes : contrôler Dijkstra_bw et la comptabilité de bout en bout, ajouter DRSIR one-hot + démarrage à chaud,
remesurer les réactions avec t_snap sur une machine au repos, puis un balayage de charge simulé.

### 9.1 Dijkstra_bw et comptabilité de bout en bout

- **Poids de Dijkstra_bw** : 1 / bwa par lien orienté (`drsir/baselines/dijkstra.py`, bwa = capacité − débit
  mesuré, plancher 0,005 Mbit/s), pas bwa. Conforme à `OSPF_bwd` des auteurs.
- **Les quatre métriques de l'article** sont dans le premier tableau de chaque topologie de
  `docs/results/campaign-standard-mininet-v2/RESULTATS.md` : stretch (sauts du chemin / sauts du plus court
  chemin en nombre de sauts, moyenne sur les paires), délai moyen **des liens**, perte moyenne des liens, débit
  moyen **des liens**, tous vus du contrôleur et moyennés sur les liens orientés et les cycles mesurés.
- **Le « délai » de l'article est le délai moyen des liens** (vue du contrôleur), pas un délai de bout en bout.
  Le second tableau donne le délai de bout en bout mesuré aux récepteurs, de deux façons : moyenne par paquet et
  moyenne par flux. Elles peuvent beaucoup différer : DRSIR sur GÉANT, 42,5 ms (liens), 41 ms (par paquet),
  97 ms (par flux), parce que beaucoup de petits flux passent par des chemins encombrés.
- **Faille trouvée dans la perte e2e de v1/v2** : elle était calculée par les trous de séquence entre le premier
  et le dernier paquet reçu de chaque flux ; un flux qui ne reçoit rien n'apparaît pas, et les pertes en tête de
  flux non plus. Correction M9 : compteurs d'émission dans udpgen, perte = 1 − reçus / émis sur tous les flux.
  Test réel (`investigate e2e-check`, debug8, lien 1-2 coupé sans reroutage, 6 flux dont 3 traversent ce lien) :
  847 paquets émis et 0 reçu pour chacun des 3 flux coupés ; **nouvelle perte 50,0 %, ancienne formule 0,0 %**
  (`docs/results/investigation/e2e_check_blackhole.json`). Tests unitaires : `tests/test_investigation.py`.
- **Effet sur v2 : aucun.** Les 84 unités v2 ont été recalculées (`campaign rescore`) avec un nombre de paquets
  émis estimé (max_seq + 1 pour un flux reçu, débit × durée sinon, marqué ≈) : la perte estimée est égale à
  l'ancienne colonne à 10⁻⁴ près partout ; 0 à 3 flux par unité n'ont rien reçu, chacun d'environ un paquet
  (débits de l'ordre de 0,0001 Mbit/s). Les 22 flux de GÉANT dont le débit ne remplit jamais un paquet de
  1 470 octets en 110 s n'émettent rien et ne sont pas comptés.
- **Offert, émis, reçu** : « émis » est 1 à 2 % sous « offert » même sans perte, car les émetteurs démarrent
  0,5 s après les récepteurs et prennent un léger retard quand la machine est chargée (médiane 0,992 du débit
  nominal). La perte est calculée sur l'émis, pas sur l'offert.
- **Dijkstra_bw revérifié avec les compteurs exacts** (TM-11, `e2e_check_dijkstra_bw_*.json`) : GÉANT,
  1 187 737 paquets émis et 1 187 737 reçus (perte 0 %, délai 0,19 ms par paquet) ; BA-48, 1 342 772 émis et
  1 342 674 reçus (0,007 %, 1,65 ms). Son avantage est réel : chemins presque les plus courts (stretch 1,00 à
  1,07) et calibrage où le lien le plus chargé n'atteint 100 % qu'en routage par sauts à l'heure de pointe ;
  les agents à apprentissage prennent des détours qui chargent plus de liens.
- **Bogue trouvé pendant cette vérification (M8)** : sur la première exécution BA-48, 630 flux ont perdu tous
  leurs paquets pendant 1,4 à 3,3 s après le démarrage du trafic (perte e2e 1,01 %, ancienne formule 0 %).
  Cause : le premier cycle du processus de connaissance a lu un document Network Data antérieur à la découverte
  des 23 derniers liens ; 924 paires étaient injoignables dans cette vue, l'installateur a **supprimé** leurs
  règles d'amorçage, et elles sont restées en trou noir jusqu'à la réaction au changement de topologie (+3,2 s).
  Correction : une paire absente du document de routes garde ses règles (Ryu et simulateur). Après correction :
  0,007 % de perte. En v2, aucune unité n'a été touchée (au plus 6 flux par unité avec quelques paquets perdus en
  tête, comme une perte en file ordinaire). La machine était chargée par les tests lancés en parallèle, ce qui a
  probablement ralenti le processus de connaissance.

### 9.2 Variante DRSIR one-hot + démarrage à chaud (Mininet, ajoutée à la campagne v2)

`drsir_onehot_warm` = `drsir_onehot` avec `dqn.warm_start=true` (les poids du réseau Online sont gardés d'un
cycle à l'autre au lieu d'être réinitialisés ; la mémoire de rejeu repart vide). Seules ses 12 unités ont été
exécutées (mêmes matrices, même calibrage, graine 1), après la correction M8 et avec les compteurs d'émission ;
les autres algorithmes n'ont pas été relancés. Résultats (moyenne des 6 heures) :

| | GÉANT | BA-48 |
|---|---|---|
| Perte e2e (sur l'émis) | 0,01 % | 0,19 % |
| Délai e2e par paquet / par flux | 1,80 / 4,44 ms | 14,0 / 13,8 ms |
| Stretch | 1,83 | 1,35 |
| Délai moyen des liens | 0,90 ms | 0,55 ms |
| Routes changées par cycle | 285 / 506 | 916 / 2 256 |
| t_lear | 6,9 s | 7,7 s |

Sur BA-48 c'est la meilleure des trois versions de DRSIR (DRSIR 1,34 % et 90 ms, one-hot à froid 0,68 % et
30,7 ms) et le démarrage à chaud divise par près de deux les changements de routes (916 contre 1 680). Sur
GÉANT, perte et délai comparables au one-hot à froid, mais un stretch plus élevé (1,83 contre 1,41). Dijkstra_bw
reste meilleur sur les deux topologies.

### 9.3 Temps de réaction remesurés, machine au repos

Les 4 unités de panne (5 pannes et 5 rétablissements, DRSIR et RSIR, deux topologies) ont été relancées seules,
autres applications fermées, avec t_snap enregistré par réaction (`reactions.jsonl`, champs `t_snap` et
`snapshot_ok`). La première exécution v2 est gardée dans `runs/campaign-standard-mininet-v2/units-failure-run1`.
Code du snapshot inchangé. Moyennes en secondes (panne / rétablissement pour t_snap) :

| Topologie | Agent | t_chad | t_proc (k chemins) | t_lear | t_snap | t_inst − t_snap | t_inst | Total | v2, 1ʳᵉ exécution | v1 (sans snapshot) |
|---|---|---|---|---|---|---|---|---|---|---|
| GÉANT | DRSIR | 0,020 | 0,553 | 0,634 | 0,119 / 0,120 | 0,269 | 0,388 | 1,608 | 2,923 | 1,264 |
| GÉANT | RSIR | 0,018 | 0,437 | 0,220 | 0,111 / 0,121 | 0,204 | 0,316 | 1,062 | 2,086 | 0,941 |
| BA-48 | DRSIR | 0,029 | 2,010 | 0,911 | 0,626 / 0,548 | 2,009 | 2,635 | 5,681 | 5,743 | 4,087 |
| BA-48 | RSIR | 0,039 | 1,943 | 0,786 | 0,536 / 0,537 | 0,823 | 1,359 | 4,178 | 4,087 | 3,594 |

- **t_inst contient t_snap** ; total = t_chad + t_proc + t_lear + t_inst + délai de lecture du document de routes.
- **Aucune lecture hors délai** sur les 40 réactions (`snapshot_ok` toujours vrai). Maximum de t_snap : 0,17 s
  (GÉANT), 0,79 s (BA-48).
- **Ce qui se passe quand une lecture dépasse le délai** (vu dans le code, non modifié) : l'installateur
  attend la réponse de chaque commutateur l'une après l'autre, 0,5 s au plus chacune ; avec plusieurs
  commutateurs en retard l'attente se cumule (jusqu'à 1,7 s observé lors de la première exécution v2). Ensuite
  il installe quand même et note `snapshot_ok = false`. La mesure n'est pas faussée : la réponse tardive est
  absorbée à son arrivée par `OfferedAccumulator`, et OVS traite les messages d'un canal OpenFlow dans l'ordre,
  donc les compteurs lus datent d'avant les modifications de règles. Un dépassement coûte du temps, pas de
  justesse.
- **GÉANT** : sur machine au repos, les réactions sont presque deux fois plus rapides que lors de la première
  exécution v2 (DRSIR 1,61 s contre 2,92 s) ; la charge de la machine expliquait l'essentiel de la régression.
  Par rapport à v1, le surcoût restant est t_snap (≈ 0,12 s) plus un t_inst un peu plus long.
- **BA-48** : inchangé par rapport à la première exécution v2 (5,68 s contre 5,74 s). Il est dominé par t_proc
  (≈ 2 s, 20 plus courts chemins pour 2 256 paires) et par l'installation : un agent DRSIR neuf change presque
  toutes les routes (2 197 paires en moyenne) contre 877 pour RSIR, d'où t_inst − t_snap = 2,0 s contre 0,8 s.
- Pas d'entraînement dans t_inst ; t_lear correspond à 1 200 pas (800 de gradient) sur GÉANT et 1 500 pas
  (1 100 de gradient) sur BA-48 pour DRSIR (inchangé, voir 8.4). Les temps restent inférieurs à ceux de
  l'article (7,9 et 9,8 s pour DRSIR).

### 9.4 Balayage de charge (SIMULÉ)

`docs/results/load-sweep-sim` (`uv run python -m drsir.experiments.load_sweep run`), **simulateur uniquement**.
Matrice de l'heure de pointe du calibrage (GÉANT TM-09, BA-48 TM-10) jouée à 0,5×, 1×, 1,5× et 2× le niveau
`peak_hops` (paramètre `traffic.target_peak_util`, aucune valeur par défaut modifiée), 8 algorithmes, 3 graines
pour DRSIR, DRSIR one-hot, DRSIR one-hot + démarrage à chaud et RSIR, 1 graine pour les Dijkstra ; 128 unités,
17,9 min sur 6 processus. Perte e2e (vérité du modèle, moyenne ± écart type entre graines) :

| Charge | GÉANT : DRSIR | one-hot | one-hot + chaud | RSIR | meilleur Dijkstra | BA-48 : DRSIR | one-hot | one-hot + chaud | RSIR | meilleur Dijkstra |
|---|---|---|---|---|---|---|---|---|---|---|
| 0,5× | 3,2 % | 0,4 % | 0,05 % | 0,0 % | 0,0 % (bw, loss, comp) | 0,0 % | 0,0 % | 0,0 % | 0,6 % | 0,0 % (bw, loss, comp) |
| 1× | 3,8 % | 0,5 % | 0,1 % | 0,0 % | 0,0 % (bw, comp) | 6,0 % | 2,5 % | **0,02 %** | 11,1 % | 0,03 % (loss) |
| 1,5× | 4,5 % | 2,1 % | 2,0 % | 2,6 % | 1,0 % (bw) | 15,1 % | 11,0 % | **1,9 %** | 30,2 % | 6,2 % (loss) |
| 2× | 8,2 % | 8,0 % | 5,9 % | 8,2 % | **4,3 %** (bw) | 22,7 % | 19,5 % | **8,4 %** | 43,0 % | 19,8 % (loss) |

- **BA-48** : DRSIR (agent des auteurs) fait mieux que RSIR à toutes les charges ≥ 1× (perte environ moitié
  moindre, délai e2e 280 contre 570 ms à 1×) : même sens que l'article. DRSIR one-hot + démarrage à chaud est le
  meilleur de tous dès 1×, Dijkstra compris (**dans le simulateur seulement** : sur Mininet, à 1,5×, Dijkstra_bw
  fait mieux, voir 9.6), et change deux fois moins de routes (1 000 à 1 200 paires sur
  2 256 contre plus de 2 000 pour les autres agents).
- **GÉANT** : jusqu'à 1×, RSIR et les Dijkstra bw, loss, comp ne perdent rien ; DRSIR perd déjà 3 à 4 % à 0,5×
  (stretch 2,0 : l'indice dominant commun à toutes les paires, section 8.1, fait faire des détours inutiles à
  faible charge). À 2×, Dijkstra_bw est le meilleur (4,3 %), DRSIR, one-hot et RSIR sont ex aequo vers 8 %.
- **Dijkstra_bw se dégrade avec la charge sur BA-48** (0 % à 0,5×, 1,6 % à 1×, 35,6 % à 2×) et ses changements de
  routes passent de 616 à 2 023 paires : toutes les paires se déplacent en même temps vers les liens les moins
  chargés du cycle précédent (oscillation). Dijkstra_delay oscille déjà à 0,5× sur BA-48 (26 % de perte).
- Le modèle fluide produit des files d'attente beaucoup plus longues que Mininet (délais e2e de plusieurs
  centaines de ms à 1× et plus) : comparer les algorithmes entre eux, pas les valeurs absolues avec Mininet. La
  campagne Mininet ne contient pas TM-10 sur BA-48 (son heure de pointe de calibrage).

### 9.5 Campagne complète sur le simulateur (SIMULÉ)

`docs/results/campaign-full-sim` : profil `full` (toutes les matrices, 28 cycles mesurés sur GÉANT et 38 sur
BA-48 comme chez les auteurs, 10 pannes par cas), 8 algorithmes dont one-hot + démarrage à chaud, 244 unités en
76,5 min sur 6 processus (option `--jobs`, ajoutée pour tenir le budget de temps : 4,4 h estimées en séquentiel).
Les temps de calcul (t_proc, t_lear) sont gonflés par la concurrence ; les temps de réaction simulés ne sont de
toute façon pas des mesures (t_chad fixé à 1 s, t_inst du modèle). Perte et délai e2e (modèle), moyennes sur
toutes les heures :

| | GÉANT perte e2e | GÉANT délai e2e (ms) | GÉANT stretch | BA-48 perte e2e | BA-48 délai e2e (ms) | BA-48 stretch |
|---|---|---|---|---|---|---|
| DRSIR | 3,29 % | 230 | 2,01 | 2,51 % | 169 | 1,59 |
| DRSIR one-hot | 0,49 % | 72 | 1,79 | 1,18 % | 74 | 1,50 |
| DRSIR one-hot + chaud | 0,18 % | 26 | 2,17 | **0,00 %** | **2,0** | 1,29 |
| RSIR | 0,11 % | 20 | 1,78 | 8,70 % | 476 | 1,56 |
| Dijkstra_delay | 6,31 % | 141 | 1,72 | 45,45 % | 1 460 | 2,03 |
| Dijkstra_loss | 0,06 % | 21 | 1,00 | 0,01 % | 8,8 | 1,00 |
| Dijkstra_bw | **0,02 %** | **12** | 1,08 | 0,64 % | 64 | 1,04 |
| Dijkstra_comp | 0,03 % | 16 | 1,11 | 23,73 % | 654 | 1,48 |

Mêmes conclusions que sur Mininet et le balayage de charge : sur BA-48, DRSIR fait mieux que RSIR (délai moyen
des liens 62 % plus bas, article 24 %) et one-hot + démarrage à chaud est le meilleur de tous (classement des Dijkstra non fiable dans le
simulateur, voir 9.6) ; sur GÉANT, DRSIR
(agent scalaire des auteurs) est l'avant-dernier, derrière RSIR et les Dijkstra, sens contraire de l'article.

### 9.6 Confirmation sur Mininet et démonstration BA-48

**Un point du balayage de charge rejoué sur Mininet** (`docs/results/load-sweep-mininet`, BA-48, TM-10, 1,5×,
graine 1, 4 algorithmes, 10 min) : perte e2e sur l'émis, Mininet contre simulé (3 graines pour les agents) :

| | Mininet | SIMULÉ |
|---|---|---|
| DRSIR one-hot + démarrage à chaud | 2,16 % | 1,87 % |
| RSIR | 17,73 % | 30,16 % |
| Dijkstra_bw | **0,81 %** | 16,86 % |
| Dijkstra_loss | 21,78 % | 6,16 % |

Les agents à apprentissage gardent leur comportement d'un backend à l'autre. Les Dijkstra réactifs à la charge,
non : dans le simulateur, Dijkstra_bw oscille (1 867 paires changées par cycle, contre 838 sur Mininet) et perd
16,9 % ; sur Mininet il est le meilleur. Dijkstra_loss fait l'inverse. **Conclusion corrigée** : l'affirmation
« one-hot + démarrage à chaud est le meilleur de tous dès 1× sur BA-48 » (9.4) ne vaut que pour le simulateur ;
sur Mininet, à 1,5×, Dijkstra_bw fait mieux. Le classement des Dijkstra dans les résultats SIMULÉS (9.4, 9.5)
n'est pas fiable ; celui des agents à apprentissage entre eux est confirmé sur ce point.

**Démonstration BA-48** (`make demo-ba48`, vérifiée le 29 novembre avec un navigateur sans tête) : panne du lien
1-3, réaction mesurée 4,29 s (t_chad 0,07 ; t_proc 2,12 ; t_lear 1,08 ; t_snap 0,46 ; t_inst 0,81), mais
8,23 s de la commande à la dernière règle installée : la panne est tombée pendant le cycle périodique 7, que le
processus de connaissance (une seule boucle) a terminé avant de traiter le changement ; pendant ces 3,9 s, les
routes de ce cycle, calculées avant la panne, pouvaient encore emprunter le lien coupé. Les expériences de la
campagne déclenchent les pannes juste après un cycle, d'où un bout en bout proche du total. Le panneau
« Réaction » du tableau de bord affiche maintenant t_snap séparément ; le README conseille de déclencher la panne
juste après le passage d'un cycle et explique l'écart.

## 10. Déploiement Docker (branche `docker`, décembre 2026)

Aucun résultat, aucune mesure, aucune valeur par défaut de l'agent ou des algorithmes n'est modifié ; aucune
campagne n'est relancée. Seuls l'empaquetage et quelques points d'entrée sont ajoutés.

- **Résultats exportés** : `scripts/export_results.sh` copie `results.csv`, `campaign.json` et `reactions.csv`
  de chaque `runs/campaign-*` dans `deploy/results/` (versionné, ~310 Ko, copies identiques octet par octet).
  `index.json` y garde la date d'origine de chaque campagne (git ne conserve pas les dates de répertoire ; le
  tableau de bord trie les campagnes par date). Le tableau de bord lit `runs/campaign-*` s'il en existe
  (comportement inchangé sur la machine de mesure) ; **sinon seulement**, il lit `DRSIR_RESULTS_DIR`, par défaut
  `deploy/results/` (auparavant : onglet « Résultats » vide).
- **Hôte du tableau de bord** : `drsir/dashboard/app.py` écoutait `127.0.0.1` en dur ; il lit maintenant
  `dashboard.host` (défaut inchangé `127.0.0.1`), transmis par le lanceur (`--set dashboard.host=...`). Seule
  l'image Docker passe `0.0.0.0`, à l'intérieur du conteneur ; le port publié reste lié à `127.0.0.1` sur l'hôte.
- **Lanceur au premier plan** : `python -m drsir.launcher run ...` (mêmes options que `start`) reste au premier
  plan, recopie les journaux sur la sortie standard, arrête la pile sur SIGTERM/SIGINT (code 0) ou dès qu'un
  processus meurt (code 1). C'est le point d'entrée des images. `start`, `stop`, `status` sont inchangés, sauf
  un correctif : si `start` échoue en cours de route (ex. matrice absente pour la topologie), il arrête les
  processus déjà lancés au lieu de les laisser tourner.
- **Image `drsir-mininet`** : conteneur privilégié avec **son propre espace de noms réseau** (et non
  `network_mode: host` comme prévu dans la demande, décision de l'utilisateur du 4 décembre) : l'OVS de l'hôte
  et ses ports 8051/6653 ne sont pas touchés ; le module noyau `openvswitch` de l'hôte est utilisé. Open vSwitch
  du conteneur : 3.3.9 (Ubuntu 24.04), contre 4.0.0 sur la machine de mesure ; Ryu et ses dépendances ont
  exactement les versions de la machine de mesure (`docker/ryu-constraints.txt`).
- **Limite de descripteurs** : le point d'entrée ramène `ulimit -n` à 524288 (valeur de la machine de mesure) ;
  la valeur par défaut de Docker (~2³¹) bloque `mnexec -c` plusieurs minutes par nœud.
- **Limites réseau de l'hôte** : en natif, Mininet relève `net.core.wmem_max`/`rmem_max` (16 Mo),
  `netdev_max_backlog` (5000), etc. Depuis l'espace de noms du conteneur il ne le peut pas (lecture seule ou
  absent) ; les valeurs de l'hôte s'appliquent (4 Mo et 1000 sur la machine de mesure après redémarrage).
  `scripts/docker-host-tuning.sh` (root, sur l'hôte) applique les valeurs de Mininet ; le conteneur avertit
  sinon. Sans ce réglage, l'émulation en conteneur n'est pas identique au natif sous forte charge.
- **Chemin de données utilisateur** (`OVS_DATAPATH=user`, variable `DRSIR_OVS_DATAPATH` lue par
  `drsir/topology/mininet_net.py`, défaut `kernel` inchangé) : commutateurs `datapath=user`. Il faut alors
  désactiver le calcul de somme de contrôle déporté (`ethtool -K hX-eth0 tx off`) sur les hôtes, sinon les
  paquets UDP arrivent avec une somme incomplète et sont jetés par le récepteur (0 paquet reçu). Corrigé ainsi,
  debug8 passe les 6 contrôles de `validate_mininet` et le débit reçu est à ±0,04 % de la capacité configurée
  (vérification du 4 décembre, chiffres dans `DEPLOIEMENT.md`). Sur GÉANT (TM-11, Dijkstra en sauts), débit et perte suivent le mode noyau mais le délai
  moyen des liens mesuré passe de 0,00-0,03 ms à 0,5-1 ms (commutation en espace utilisateur) : le délai entrant
  dans la récompense, DRSIR peut s'y comporter autrement. Non validé sous WSL2 ; aucun de nos résultats ne vient
  de ce mode.
- **Chemins locaux retirés avant publication** : dans 7 fichiers de `docs/results/` (`investigation/e2e_check_*.json`,
  `investigation/mininet_ab_geant23_TM-11.*`, `phase4_validation/validation.json`,
  `phase5_closed_loop/closed_loop.json`), le préfixe du dossier du projet sur la machine de mesure est remplacé par
  `<repo>/` dans les champs de chemin (`run_dir`...). Aucune valeur mesurée n'est modifiée.
