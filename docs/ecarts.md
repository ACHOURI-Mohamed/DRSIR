# Écarts par rapport à l'article et à notre rapport de conception

Ce document liste **tous** les écarts entre notre implémentation, l'article DRSIR
(Casas-Velasco et al., IEEE TNSM, DOI 10.1109/TNSM.2021.3132491), notre rapport de
conception (`TP_Rx_Haut_Débit.pdf`) et le code de référence des auteurs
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
| M7 | **Attribution des octets offerts (campagne v2)** | — | — | les compteurs des règles de paire sont aussi lus **juste avant chaque installation** (`OfferedAccumulator`, `DrsirInstaller.install`) : les octets d'une règle sont attribués au port qu'elle utilisait à ce moment. Corrige la limite de M5 (perte fantôme sur le nouveau port quand une route change en cours d'intervalle) ; coût : une lecture des compteurs de quelques ms, incluse dans t_inst. Voir section 8 [`monitoring.offered_attribution: snapshot` ; `interval` = campagne v1] |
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
6. **Campagne `standard` sur Mininet** (`docs/results/campaign-standard-mininet`, 6 matrices par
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
