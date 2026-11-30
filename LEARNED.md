# Journal d'apprentissage MONITUS (LEARNED.md)

Ce journal garde en mémoire tout ce que nous avons appris étape par étape. Il doit rester à jour après chaque action.

## Étape 1 : Mise en place initiale du projet (2026-10-24)

### 1) Date et numéro d'étape
- Date : 2026-10-24
- Étape n°1

### 2) Ce que nous avons fait et quels fichiers ont changé
- Initialisation du dépôt Git local dans `C:\Users\doudaa\Documents\MONITUS` (`git init`).
- Création des dossiers : `frontend/`, `ai-service/`, `hedera-service/`, `contracts/`, `data/`, `docs/`, `scripts/`, `tests/`.
- Création de `README.md`.
- Création de `.gitignore`.
- Création de `docs/PROJECT_PLAN.md`.
- Création de `AGENTS.md`.

### 3) Pourquoi nous devions le faire
Nous devons partir d'un socle clair : dossiers bien rangés, un dépôt Git local pour suivre les changements, et des documents pour comprendre le projet et respecter les règles de développement (sécurité, anonymat, incrémental).

### 4) Comment ça fonctionne, expliqué simplement
- **Dépôt Git** (système qui garde l'historique des modifications) : `git init` crée un dossier `.git/` qui suivra les fichiers ajoutés/modifiés/supprimés.
- **Dossiers** : chacun représente un module du projet (frontend = interface web, ai-service = détection, etc.). Les mettre vides maintenant permet d'avancer module par module sans générer tout le projet d'un coup.
- **Fichiers .md** : `README.md` explique le projet, `PROJECT_PLAN.md` liste ce qui est prévu/fait, `AGENTS.md` donne les règles à respecter.

### 5) Nouveaux concepts appris
- **Git init** : démarrer un suivi local sans envoyer sur internet.
- **Anonymat** : ne pas utiliser de vraies données de patients, seulement des données agrégées (regroupées) sans identifiants.
- **Hedera** (registre distribué) : comme un cahier partagé et infalsifiable entre plusieurs hôpitaux, où l'on note des alertes/coordination sans tout recopier manuellement.
- **Développement incrémental** : avancer petit à petit, étape validée avant la suivante, plutôt que tout créer d'un coup.

### 6) Erreurs rencontrées et causes réelles
Aucune erreur rencontrée

### 7) Comment nous les avons corrigées et pourquoi
N/A

### 8) Tests effectués, résultats réels, ce qui reste non vérifié
- **Test 1** : `git -C "C:\Users\doudaa\Documents\MONITUS" rev-parse --git-dir` -> résultat réel : non trouvé avant init; après init -> `.git` existe.
- **Test 2** : affichage des dossiers/fichiers avec `Get-ChildItem` -> résultat réel : tous les dossiers et fichiers créés présents.
- **Test 3** : `git status` -> résultat réel : repo vide, fichiers non suivis présents.
- **Ce qui reste non vérifié** : aucun commit effectué (demande de ne pas en faire), aucun code généré, pas de déploiement.

### 9) Ce qu'il reste à faire
- Suivre strictement les règles d'AGENTS.md.
- Continuer à avancer étape par étape, en vérifiant chaque action.
- Conserver ce journal à jour après chaque tâche/bogue/config/test.

## Étape 15 : Détecteur challenger EWMA indépendant (Step 3.1) (2026-10-24)

- Étape n°15

- Création de `ai_service/ewma_detector.py` (bibliothèque standard Python uniquement).
- Création de `tests/test_ewma_detector.py` (16 tests).
- Exécution du CLI EWMA sur les 3 CSV synthétiques.
- Exécution de tous les tests (anciens + nouveaux).
- Mise à jour de `docs/PROJECT_PLAN.md` (uniquement Step 3.1).
- Mise à jour de `LEARNED.md` (ceci).
- Aucun fichier existant de détection, dataset, API ou dashboard modifié.

Notre détecteur actuel utilise médiane + MAD. Pour éviter de dépendre d'une seule méthode, il faut une **deuxième méthode indépendante**. EWMA (Exponentially Weighted Moving Average = moyenne mobile à pondération exponentielle) est une méthode classique de surveillance qui donne plus de poids aux jours récents. Le but de cette étape n'est PAS de dire laquelle est meilleure (ce sera Step 3.2), mais de produire des résultats EWMA propres, séparés et reproductibles.

- **Alpha (α)** : facteur de lissage, par défaut `0.2`. Chaque jour, la nouvelle moyenne attendue = `α × valeur_du_jour + (1-α) × ancienne_moyenne`. Avec α=0.2, le jour actuel compte pour 20 % et l'historique pour 80 %.
- **Exemple concret** : si la moyenne attendue est 10 et qu'on observe 20, la moyenne devient `0.2×20 + 0.8×10 = 12`. Le lendemain, on observe 30 : on la compare d'abord à 12 (donc avant mise à jour), puis la moyenne devient `0.2×30 + 0.8×12 = 15.6`.
- **Initialisation** : les 21 premiers jours servent uniquement à calculer la moyenne de départ. Aucune alerte n'est émise avant le 22e jour (21 jours d'historique + 1 jour à noter).
- **Score** : `(cas_observés - attendu) / échelle`. Le score est calculé **avant** de mettre à jour la moyenne : le jour actuel ne peut donc pas influencer sa propre référence (pas de fuite future).
- **Échelle (variabilité)** : au départ, on mesure l'écart absolu moyen autour de la moyenne initiale, puis on le convertit en équivalent écart-type avec le facteur `1.2533`. Ensuite, l'échelle est mise à jour causalement : `nouvelle_échelle_brute = α × |observé - attendu_avant| + (1-α) × ancienne_échelle_brute`.
- **Variabilité nulle ou quasi nulle** : si l'échelle tombe sous `min_scale` (1.0 par défaut), on la bloque à 1.0. Cela évite une division par zéro et un score infini quand tous les comptages sont identiques. Le champ `scale_fallback_used` indique quand ce garde-fou est utilisé.
- **Sens unique** : seules les hausses anormales sont signalées (`score > threshold`, défaut 3.0). Une forte baisse n'est pas une alerte. Le seuil est statistique et **non validé cliniquement**.

- **EWMA** : moyenne qui oublie progressivement le passé lointain et réagit plus vite aux changements récents.
- **Détecteur challenger** : deuxième méthode indépendante pour comparer plus tard, sans mélanger les scores.
- **Causalité** : utiliser uniquement le passé pour prédire le présent ; ne jamais regarder le futur.
- **Échelle robuste** : estimer la variabilité à partir des écarts absolus, avec un plancher pour les séries plates.
- **Un seul côté** : une surveillance épidémique s'intéresse aux augmentations, pas aux baisses.

- **Erreur 1** : Dans ma première version, l'échelle était déjà convertie en équivalent écart-type puis reconvertie à chaque mise à jour avec `1.2533` (double conversion).
- **Erreur 2** : Imports inutilisés et ligne de test sans effet.

- L'échelle reste en unités écart absolu moyen et n'est convertie qu'au moment du score. Mise à jour avec la bonne unité.
- Nettoyage des imports/lignes inutiles.

- **CLI EWMA** (seuil 3.0, α=0.2) : normal 0/0/0 ; regional_outbreak Tunis 1 (17/03/2024), Sousse 1 (17/03/2024), Sfax 0 ; reporting_error Tunis 1 (28/02/2024).
- **Tests EWMA** : 16/16 OK. **Tous les tests** : 67/67 OK.
- **Limitation** : EWMA ne signale que le début de la hausse dans regional_outbreak car il s'adapte rapidement (comportement attendu). Comparaison avec médiane/MAD à venir Step 3.2.

Step 3.2 : comparer les deux détecteurs sans les modifier. Ne pas installer de paquets, ne pas committer/pousser.

## Étape 16 : Comparaison rigoureuse Median/MAD vs EWMA (Step 3.2) (2026-10-24)

- Étape n°16

- Création de `ai_service/detector_benchmark.py` (bibliothèque standard uniquement).
- Création de `tests/test_detector_benchmark.py` (12 tests).
- Création de `reports/` et `reports/detector_benchmark.json`.
- Exécution du benchmark CLI.
- Aucun fichier de détection existant, données synthétiques, API ou dashboard modifié.

Comparer objectivement les deux détecteurs sans les trafiquer, avec une vérité terrain dérivée directement du générateur (scripts/generate_hospital_data.py), pas avec les prédictions d'un détecteur.

**Vocabulaire débutant** :
- **TP (vrai positif)** : alarme signalée ET c'est bien un jour étiqueté comme événement. Juste.
- **FP (faux positif)** : alarme signalée MAIS ce n'est pas un événement étiqueté. Faux signal.
- **TN (vrai négatif)** : pas d'alarme ET ce n'est pas un événement. Correct.
- **FN (faux négatif)** : pas d'alarme MAIS c'était un événement. Raté.
- **Précision** = TP/(TP+FP) - Parmi les alarmes, combien sont justes ?
- **Rappel** = TP/(TP+FN) - Parmi les événements, combien sont détectés ?
- **F1** = 2×(précision×rappel)/(précision+rappel) - Compromis entre les deux. Si dénominateur nul, on écrit **N/A** (non défini), on n'invente pas de valeur.
- **Délai de détection** = jours entre le début (onset) et la première vraie alarme.

**Vérité terrain depuis le générateur** :
- **normal** : aucun label positif (tout doit être TN).
- **regional_outbreak** : augmentation **soutenue** les **14 derniers jours** uniquement pour HOSP_TUN et HOSP_SOU. HOSP_SFX non étiqueté. On ne labelle **pas** les 90 jours entiers comme anormaux.
- **reporting_error** : **un seul jour** de pic extrême sur **HOSP_TUN uniquement**, offset calculé de façon déterministe avec seed 12345 (`rng.randint(10, days-20)`). Traité comme **événement simulé de qualité de données**, **pas** comme une épidémie confirmée.

**Règles** : jours avec contexte historique valide uniquement (période d'échauffement exclue). Réutilisation des fonctions existantes, pas de modification/tuning des détecteurs.

- **Matrice de confusion** : voir clairement les erreurs
- **Compromis précision/rappel** : il y a souvent un équilibre
- **Vérité terrain indépendante** : doit venir de la source de construction
- **Warm-up** : exclure pour une évaluation équitable
- **Gérer dénominateur zéro** : mieux vaut dire N/A que donner un faux chiffre

- Erreur de calcul de l'offset du spike → corrigé en reproduisant exactement le code du générateur.
- Division par zéro potentielle → ajout de gestion explicite avec None/N/A.
- Confusion "tout le dataset" vs "14 derniers jours" → corrigé en labelant uniquement les jours de l'événement.

Relecture du générateur, reproduction déterministe, gestion explicite des cas indéfinis avec documentation.

**Résultats réels** :
- **normal** : tous TN, pas de faux positifs.
- **regional_outbreak** (onset 2024-03-17, 14 jours, TUN/SOU) :
  - Médiane/MAD (fenêtre 21j, seuil 3.5) : TUN TP=9/14 (rappel 0.643), SOU TP=10/14 (rappel 0.714), global précision 1.000, rappel 0.679, F1 0.809. Détecte au jour 0.
  - EWMA (alpha 0.2, seuil 3.0) : seulement 1er jour (TUN/SOU TP=1 chacun), global précision 1.000, rappel 0.071, F1 0.133. S'adapte rapidement à hausse soutenue → rate la suite avec ces paramètres (comportement attendu).
- **reporting_error** (pic unique 2024-02-06 sur TUN) : résultats mitigés, traité comme événement qualité données.
- **Sensibilité seuils** (sans changer défauts) : Médiane/MAD 2.5→21 alarmes, 4.0→18 ; EWMA 2.0→5, 3.0→2.
- **Tests** : `tests.test_detector_benchmark` 12/12 OK. **Tous les tests** : `Ran 79 tests in 3.750s` / **OK**. `reports/detector_benchmark.json` généré.

**Limitations** : uniquement données synthétiques, pas de revendication clinique/réelle, warm-up exclu, détecteurs non optimisés, comparaison sensible aux paramètres/au type d'événement.

Aucun changement aux détecteurs. Benchmark terminé. Respecter les règles.

## 29 novembre 2026 - Récupération sur nouvel ordinateur et environnement de développement

Contexte : nouvel ordinateur Windows, projet restauré dans C:\Users\Chahd\MONITUS. Objectif : retrouver un environnement utilisable sans toucher à l'historique Git, aux données synthétiques ni aux artéfacts ML.

### 1) Vérification initiale en lecture seule
- Racine du dépôt confirmée : C:/Users/Chahd/MONITUS, identique au dossier de travail.
- Branche master, HEAD 4a4aca0 (fusion de la PR 1), arbre de travail propre.
- Branches distantes présentes : origin/master, origin/HEAD, origin/feature/ml-detector et origin/feature/federated-simulation.
- Le commit 1087ac4 de FIRAS est déjà disponible localement ; il n'a pas été consulté ni modifié. Aucun changement de branche, aucun stage, commit, push ou merge.

### 2) Correction du chemin dans AGENTS.md
- Seul le chemin obsolète C:\Users\doudaa\Documents\MONITUS a été remplacé par C:\Users\Chahd\MONITUS.
- Toutes les autres règles sont inchangées ; le diff ne contient que cette ligne.

### 3) Python et environnement virtuel
- La commande python du PATH est un raccourci Microsoft Store inutilisable : il affiche « Python was not found ».
- L'interpréteur réel est Python 3.12.10, installé dans C:\Users\Chahd\AppData\Local\Programs\Python\Python312. On l'appelle par son chemin complet ; le PATH Windows et les paramètres système n'ont pas été modifiés.
- Un environnement virtuel .venv a été créé dans le projet avec cet interpréteur. Il est déjà ignoré par Git grâce à la règle .venv/ du fichier .gitignore, qui n'a pas été modifié.

### 4) Dépendances installées
- Installation uniquement dans .venv, à partir des deux fichiers du projet, sans les modifier : requirements-ml.txt et requirements-api.txt.
- Versions obtenues : scikit-learn 1.9.1, numpy 2.5.5, scipy 1.18.1, joblib 1.6.0, cloudpickle 3.1.3, fastapi 0.162.0, httpx 0.28.1, pydantic 2.14.1, pydantic_core 2.50.1, uvicorn 0.54.0. Dépendances indirectes : starlette 1.10.0, anyio 4.16.0, httpcore 1.0.9, h11 0.16.0, certifi 2026.11.20, idna 3.20, click 8.5.1, typing-extensions 4.16.0, typing-inspection 0.4.5, annotated-types 0.8.0, annotated-doc 0.0.7, narwhals 2.29.0, opentelemetry-api 1.45.2, threadpoolctl 3.8.0. pip reste en 25.0.1, sans mise à jour.
- Le fichier requirements-api.txt est en UTF-16LE avec BOM ; pip l'a lu correctement. Aucune conversion, aucun remplacement ni mise à jour des requirements.

### 5) Vérification des imports
- Import réussi depuis .venv pour les dix modules attendus : sklearn, numpy, scipy, joblib, cloudpickle, fastapi, httpx, pydantic, pydantic_core et uvicorn.
- Deux erreurs de diagnostic sont survenues dans les commandes de vérification seulement : la transmission des guillemets à Python par PowerShell, puis le nom de distribution scikit-learn au lieu du module sklearn. Elles ont été corrigées sans modifier le projet.

### 6) Tests réellement exécutés
- Commande : interpréteur .venv avec unittest discover sur tests, sans entraînement ni régénération des modèles.
- Résultat exact : 138 tests exécutés, 137 réussis, 1 échec, 0 erreur, 0 ignoré.
- L'échec est test_imports de test_dashboard_smoke : pandas n'est pas installé. pandas n'est déclaré dans aucun fichier requirements du projet ; il n'a donc pas été installé sans autorisation. C'est le point ouvert de cette restauration.
- Un avertissement StarletteDeprecationWarning précise que l'usage de httpx avec starlette.testclient est déprécié. Ce n'est pas un échec de test.

### 7) État Git après les tests
- Seul AGENTS.md est modifié. Les trois CSV synthétiques n'ont pas changé ; aucune restauration de fichier n'a été nécessaire.
- Les modèles, rapports, l'API, le tableau de bord et le code fédéré n'ont pas été touchés.

### 8) Incertitude et suite
- Il faut décider si pandas doit être ajouté aux dépendances ou si le test doit être adapté. Tant que ce choix n'est pas fait, la suite complète n'est pas verte.- Note finale : l'ajout de cette entrée au journal rend LEARNED.md également modifié. L'état Git final est donc AGENTS.md et LEARNED.md, sans aucun autre fichier touché.
## 29 novembre 2026 - Dépendances du tableau de bord

La lecture de demo/dashboard.py confirme trois seules bibliothèques tierces : pandas, streamlit et plotly.graph_objects. Un fichier séparé requirements-dashboard.txt a été créé avec des plages justifiées : pandas 2.x, streamlit 1.4x (le tableau de bord utilise use_container_width), plotly 5.x. Les fichiers requirements-ml.txt et requirements-api.txt n'ont pas été modifiés.

Un essai pip --dry-run a d'abord confirmé qu'aucune bibliothèque déjà installée ne serait changée. L'installation s'est faite uniquement dans .venv : pandas 2.3.3, streamlit 1.49.1 et plotly 5.24.1.

Suite complète : 138 tests exécutés, 138 réussis, 0 échec, 0 erreur, 0 ignoré. L'avertissement StarletteDeprecationWarning subsiste mais ne change pas le résultat. Les modèles, rapports, CSV synthétiques, l'API et le tableau de bord n'ont pas été touchés. Aucune erreur rencontrée.
## 29 novembre 2026 - MONITUS Command Center

Sur la branche feature/command-center, le tableau de bord Streamlit est devenu un Command Center en cinq vues : Overview, Hospital Network, Incident Center, Evidence & Audit et Response Coordination. Les moteurs de détection existants et leurs paramètres n'ont pas été modifiés : fenêtre de 21 jours, score > 3,5, corroboration d'au moins 2 sites, persistance 2 jours sur 3.

Fonctions ajoutées dans demo/dashboard.py : compute_scenario lance les trois moteurs existants ; load_scenario met ce calcul en cache pour éviter de le refaire à chaque interaction ; summarize dérive les indicateurs uniquement des résultats réels ; hospital_frame et timeseries_figure construisent les graphiques avec les vraies dates et comptes ; flagged_frame produit la table des dates non normales ; human_status traduit les états en français lisible ; hedera_evidence_for_date est une frontière d'intégration qui renvoie toujours None tant qu'aucune preuve HCS réelle n'existe. Aucun identifiant de transaction, horodatage ou résultat de vérification blockchain n'est inventé. La section Response Coordination presente un workflow humain et des cases explicitement simulees, sans multisig ni escalation automatique.

Tests reels : 148 tests executes, 148 reussis, 0 echec, 0 erreur, 0 ignore, dont 10 nouveaux tests dans tests/test_command_center.py. Resultats verifies : normal donne 0 signal regional et 0 anomalie ; regional_outbreak donne 9 jours de signal regional, 8 a revoir, 1 non confirme et 1 anomalie isolee ; reporting_error donne 1 anomalie isolee et 0 signal regional.

Verification navigateur : les cinq vues se sont affichees sans erreur console ni debordement horizontal a 1000 px. Les captures d'ecran ont ete produites mais ce modele ne peut pas les visualiser : une validation visuelle finale par captures utilisateur reste necessaire. Le port 8501 etait deja occupe, donc le nouveau lancement a quitte ; le navigateur a affiche le code courant via le serveur deja actif.

Fichiers modifies : demo/dashboard.py, tests/test_command_center.py (nouveau) et ce journal. Aucun artefact Step 3.3, CSV synthetique, module de detection, code fédéré PR 2 ou fichier Hedera n'a ete touche. Aucune erreur de code ou de test rencontrée ; seule la inspection visuelle directe reste incertaine.
## 29 novembre 2026 - Préparation release et preuve Hedera (PROPOSÉ)

Session de préparation release sur feature/command-center, départ fecd94f et arbre de travail propre. Fetch de origin sans fusion ni rebase : aucune divergence. Aucun changement inattendu à écarter.

Recherche faite : aucun contrat de preuve Hedera partagé n'existe dans le dépôt, ni dans la branche fédérée de FIRAS. J'ai créé docs/HEDERA_EVIDENCE_CONTRACT.md, marqué PROPOSÉ - en attente de coordination avec FIRAS. Il décrit un schéma v0.1 avec six états : missing, pending, submitted, verified, failed, unavailable. Les champs optionnels sont topic_id, transaction_id, consensus_timestamp, sequence_number, payload_hash et explorer_url.

Côté tableau de bord seulement : ajout de set_evidence_provider() pour attacher un fournisseur réel, hedera_evidence_for_date() ne lit que ce fournisseur, et normalize_evidence() ne copie que les valeurs réellement fournies. Un identifiant de transaction seul ne devient jamais une vérification. Un état inconnu ou absent devient unavailable. Aucune URL ni aucun identifiant n'est construit par le tableau de bord. Sans fournisseur, la vue affiche Hedera integration pending et les détections restent utilisables. La vue précise aussi les trois couches : données synthétiques, signaux statistiques ou IA à revoir, preuves externes vérifiées.

Tests réels : 157 exécutés, 157 réussis, 0 échec, 0 erreur, 0 ignoré, dont 9 nouveaux tests pour la frontière de preuve. Vérification navigateur : cinq vues affichées, aucun débordement horizontal ni titre coupé, aucune erreur console, scénarios normal/regional_outbreak/reporting_error cohérents,capture des cinq vues dans un dossier temporaire hors du dépôt.

Fichiers modifiés : demo/dashboard.py, tests/test_command_center.py, docs/HEDERA_EVIDENCE_CONTRACT.md (nouveau) et ce journal. Aucun artefact Step 3.3, CSV synthétique, module de détection, fichier Hedera ni code fédéré PR 2 touché. Aucune erreur rencontrée. Incertitude : l'acceptation visuelle finale par l'utilisateur reste à faire, et le contrat dépend de l'accord de FIRAS.

## 29 novembre 2026 — CHAHD-02 : audit visuel et système premium

La vérification du dépôt a confirmé que le push précédent était terminé : la branche distante `feature/command-center` pointait déjà sur `1902120ac9f425bacc37aca4f0243671884da519`, identique au commit local, sans divergence ni push concurrent.

La cause réelle des défauts visuels était l'absence de thème Streamlit natif : des cartes HTML claires étaient affichées dans une application dont les widgets, tableaux et graphiques conservaient le thème sombre du navigateur. Le conteneur principal était aussi inutilement étroit, l'en-tête était répété et la grille de workflow laissait une troisième carte orpheline.

Le correctif centralise les jetons de design dans `demo/dashboard.py` et dans `.streamlit/config.toml` : fond `#0B1422`, surface `#142336`, texte `#F1F5F9`, texte secondaire `#94A3B8`, accents cyan `#00C5D4`, bleu `#005C98`, avertissement `#F59E0B`, signal élevé `#EF4444` et succès `#22C55E`. Les styles natifs (libellés, selectbox, cases à cocher, tableaux, métriques) utilisent maintenant les mêmes couleurs, le bouton Deploy est masqué, les graphiques Plotly ont des axes et légendes lisibles, et la grille de workflow passe de trois colonnes sur desktop à une colonne sous 1020 px. Un seul en-tête compact est rendu par section. Les paramètres de query `section` et `scenario` servent seulement à présélectionner les widgets au premier chargement ; l'état de session conserve ensuite les choix de l'utilisateur. Cette correction a été trouvée lors des tests d'interaction : une première version réappliquait la query à chaque rerun et réinitialisait les widgets.

La vue Overview montre maintenant la progression inter-hôpitaux et une topologie utilisant uniquement les identifiants réels `HOSP_TUN`, `HOSP_SOU` et `HOSP_SFX`, avec des statuts calculés à partir des sorties des détecteurs. Aucun nouveau fait n'est inventé. Les cinq sections conservent leurs fonctions de détection et leur frontière de preuve Hedera inchangées ; `docs/HEDERA_EVIDENCE_CONTRACT.md` reste PROPOSED en attente de FIRAS.

Suite complète exécutée après les corrections : 167 tests exécutés, 167 réussis, 0 échec, 0 erreur, 0 ignoré, code de sortie 0. Les tests ciblés ajoutent le thème natif, la coloration des libellés, les actifs locaux, la présélection sûre par query, la topologie et la progression inter-hôpitaux.

Validation navigateur avec Playwright et Chrome local sur 1440×900, 1250×875, 768×900 et 1440×1600 pour les cinq sections : aucun débordement horizontal, aucun titre coupé, aucune superposition légende/titre, aucune erreur console. Les libellés de widgets mesurés sont tous en `rgb(241, 245, 249)` sur fond sombre ; les contrastes calculés vont de 6,19:1 (texte secondaire sur surface) à 16,85:1 (texte principal sur fond). Les interactions vérifient le changement de scénario, la sélection d'hôpital, le basculement de la médiane, les filtres d'incident (1 non confirmé, 8 à révision), le panneau d'enquête, l'état Hedera sans fournisseur et les deux cases de workflow simulé. Les captures sont dans `C:\Users\Chahd\AppData\Local\Temp\opencode\monitus-qa-v2\`, hors du dépôt. L'acceptation visuelle humaine finale reste à faire.

Le fichier officiel `monitus_logo.jpg` annoncé n'était toujours pas présent dans le dépôt au moment de la validation. Le code utilise donc des actifs locaux s'ils existent et un repli typographique « M » + wordmark sans URL externe ; aucun logo officiel n'a été redessiné ni fabriqué. Les dérivés transparents, le symbole et le favicon devront être générés depuis le fichier source réel quand il sera ajouté. Incertitude : l'apparence exacte du logo et la zone de recadrage du symbole ne peuvent pas être validées sans ce fichier.

Aucune modification des détecteurs, des CSV synthétiques, de l'API, de la branche FIRAS ou de la PR #2. Aucune donnée patient ni secret introduit.

## 29 novembre 2026 — CHAHD-03A : intégration officielle du logo

Le chemin Bureau résolu par PowerShell est `C:\Users\Chahd\Desktop`. Le fichier source officiel a été trouvé dans `C:\Users\Chahd\Desktop\MONITUS\monitus_logo.jpg` (1254×1254, JPG, 50 239 octets, SHA-256 `b9bfb687d5149ad377e0eaef6cf6b574fd324246b07276b942a36d53faccca94`). Une copie identique avait été déposée à la racine du dépôt actif ; après vérification des trois empreintes, seule la copie du dépôt a été déplacée vers `assets\branding`, sans toucher au fichier du Bureau.

Quatre actifs sont maintenant versionnés dans `assets\branding` : le JPG original inchangé, `monitus_logo_transparent.png` (1191×862, RGBA), `monitus_symbol.png` (938×657, RGBA) et `favicon.png` (256×256, RGBA). Le fond blanc du JPG a été retiré en estimant l'alpha depuis la distance au blanc puis en défaisant le mat blanc des pixels anti-aliasés. Le contrôle de composition sur le fond `#0B1422` donne 0 pixel de bord proche du blanc, donc pas de halo blanc visible.Les recadrages sont basés sur les zones mesurées dans l'image source : symbole M en haut, wordmark en bas. Aucune proportion, déformation ni dégradation du dégradé cyan-bleu n'a été introduite.

Une vérification dans l'application réelle a montré que les deux images `MONITUS symbol` sont des URI de données PNG locales (938×657 en source, affichées 32×32 dans la barre latérale et 28×28 dans l'en-tête), que le coin des images est transparent, que le wordmark reste blanc et qu'aucune URL externe n'est utilisée. Elle a aussi révélé un bug réel : la variable `--mu-blue` n'était pas injectée dans le CSS, donc le fond bleu prévu derrière le symbole était transparent. L'ajout de cette variable donne maintenant `rgb(0, 92, 152)` pour les deux conteneurs.

Suite complète après intégration : 168 tests exécutés, 168 réussis, 0 échec, 0 erreur, 0 ignoré, code de sortie 0. Dix captures finales ont été créées dans `C:\Users\Chahd\AppData\Local\Temp\opencode\monitus-qa-v3\` : cinq sections en 1440×900 et cinq en 1440×1600 pour le contenu sous la ligne de flottaison. Aucun débordement, titre coupé ni erreur console. Les captures précédentes restent intactes.

Aucune modification des moteurs de détection, de la sémantique des preuves, des fichiers FIRAS, de master ou de la PR #2. Aucune donnée patient ni secret introduit. L'acceptation visuelle humaine finale reste à faire.

## 29 novembre 2026 — CHAHD-03C : retheme clair et violet

Une revue humaine a demandé un dernier passage visuel : l'interface sombre cyan était jugée trop générique et trop cyber-sécurité. La direction approuvée est un fond neutre très clair, des cartes blanches et un système d'accents prune/violet/magenta. Ce passage est uniquement stylistique : aucune architecture, aucun moteur de détection, aucun seuil, aucune sémantique de preuve, aucun fichier FIRAS, master ou PR #2 n'a été modifié.

Les jetons centraux de `demo/dashboard.py` et le thème natif `.streamlit/config.toml` utilisent maintenant : fond application `#F7F4F8`, surface blanche `#FFFFFF`, texte principal `#1F1726`, texte secondaire `#6B6173`, bordure `#E8DFF0`, prune `#21002E`, pourpre `#5A006A`, violet `#8A00FF` et magenta `#C000B8`. Les noms historiques des jetons sont conservés comme alias pour ne pas casser les importations, mais leurs valeurs suivent la nouvelle palette. Les dégradés sont limités à une fine ligne d'en-tête, aux petits marqueurs de titres de section, aux cartes de workflow et à une bordure autour de la zone Hedera. Les cartes, tableaux, badges, pills, notes, métriques native et libellés de widgets ont été harmonisés sur fonds clairs.

Le traitement de marque a changé sans redessiner le logo : la barre latérale affiche maintenant le fichier officiel transparent complet `monitus_logo_transparent.png`, et l'en-tête affiche le symbole officiel seul. Les deux conteneurs ont un fond transparent ; le bloc bleu précédent a été supprimé. Les images restent des URI de données locales, sans URL externe, et les proportions d'origine sont conservées.

Les graphiques Plotly utilisent désormais un fond blanc, une grille `#E8DFF0`, des axes et titres en `#1F1726`/`#6B6173`, des courbes violettes, des anomalies magenta et une mediane grise. Les légendes restent sous le graphique pour éviter tout chevauchement avec le titre.

Validation exécutée après les changements : compilation Python code de sortie 0 ; suite complète 170 tests exécutés, 170 réussis, 0 échec, 0 erreur, code de sortie 0. Un avertissement `StarletteDeprecationWarning` venant de `httpx`/`starlette.testclient` est apparu pendant les tests, mais il est non bloquant et les tests sont OK.

Validation dans l'application réelle avec Playwright/Chrome sur 1440×900 et 1440×1600 pour les cinq sections, soit 10 captures dans `C:\Users\Chahd\AppData\Local\Temp\opencode\monitus-qa-v4\`. Fond calculé `rgb(247, 244, 248)`, libellés de widgets `rgb(31, 23, 38)`, aucun libellé sous 4,5:1, aucun titre coupé, aucun débordement horizontal, aucune erreur console. Deux images de marque par page, toutes en URI de données locales, avec un fond parent `rgba(0, 0, 0, 0)` et aucune URL d'image externe. Les graphiques vérifiés après défilement ont `paper_bgcolor`/`plot_bgcolor` `#FFFFFF`, police `#1F1726`, ticks `rgb(31, 23, 38)` et aucun tick peu contrasté. Les titres des graphiques « Daily cross-hospital corroboration » et « Hospital network · real hospital IDs » ont été lus depuis la disposition Plotly, car `body.innerText` n'inclut pas le texte SVG des graphiques ; le contrôle précédent basé sur `innerText` donnait donc faux à tort.

La preuve reste véridique : « Hedera integration pending », 6 champs « Unavailable · not supplied », aucun faux topic ID, aucune fausse transaction, contrat PROPOSED intact. Les interactions vérifient toujours le changement de scénario, la sélection d'hôpital, la bascule de médiane, les filtres d'incident (1 non confirmé, 8 à révision), le panneau d'enquête et les deux cases de workflow simulé.

Incertitude : l'acceptation visuelle humaine des nouvelles captures n'a pas encore été faite ; les contrôles ci-dessus sont programmatically vérifiés et ne remplacent pas une revue humaine. Aucune donnée patient ni secret introduit.

## 29 novembre 2026 — CHAHD-03D : direction visuelle finale néon sombre

La revue humaine a rejeté le thème clair précédent, jugé trop blanc. La direction finale demandée est un tableau de bord sombre, immersif et néon, avec une ambiance startup technologique plutôt qu'un style cyber-sécurité générique. Ce passage reste strictement visuel : détection, seuils, scénarios, sémantique Hedera, FIRAS, master et PR #2 n'ont pas été modifiés.

Les jetons de `demo/dashboard.py` et le thème natif `.streamlit/config.toml` utilisent maintenant : fond `#080511`, surface `#140A24`, panneau `#2A0D45`, fond de graphique `#0E061A`, texte `#F5EEFF`, texte secondaire `#C9B8D9`, texte atténué `#9B8AAA`, bordure `rgba(255,255,255,0.10)`, violet `#8A00FF`, pourpre `#A100FF`, magenta `#D100B8`, rose électrique `#FF3ACD`, bleu d'accent `#2D7DFF`. Les anciens noms de jetons sont conservés comme alias pour les importations, mais leurs valeurs suivent la nouvelle palette.

Le fond n'est plus plat. Le conteneur principal utilise une couleur sombre explicite plus trois halos radiaux et un dégradé vertical. Deux cercles lumineux fixes et flous ajoutent une profondeur discrète. La barre supérieure possède une grille numérique très légère, un halo magenta et un dégradé prune/violet. La barre latérale a son propre dégradé sombre et un halo violet. Les cartes sont des panneaux sombres translucides avec de légères bordures, ombres et lignes d'accent néon. Le flou est utilisé avec retenue.

La navigation latérale reste accessible mais n'a plus l'apparence radio Streamlit par défaut : conteneur arrondi,survol violet, élément actif avec dégradé violet/magenta et filet rose à gauche. Les libellés natifs, selectboxes, cases à cocher, dataframes et métriques suivent le thème sombre.

Les graphiques Plotly utilisent un papier `#080511`, une zone de tracé `#0E061A`, une police `#F5EEFF` et une grille à faible opacité. La série observée est pourpre (`#A100FF`, épaisseur 3), la médiane est gris clair en pointillés (`#C9B8D9`), les anomalies sont des losanges rose électrique (`#FF3ACD`), la corroboration dépasse en rose quand le seuil multi-sites est atteint et en bleu sinon, et le réseau hospitalier utilise le violet. Les titres restent sous forme de texte de disposition Plotly pour éviter tout chevauchement avec la légende.

Le logo officiel n'a pas été redessiné ni recoloré. La barre latérale affiche `monitus_logo_transparent.png` en URI de données locale, et l'en-tête affiche `monitus_symbol.png`. Les deux conteneurs ont un fond transparent ; aucun carreau bleu, cadre ou bloc coloré n'a été réintroduit. Aucune URL d'image externe n'est utilisée.

Validation exécutée après les changements : compilation Python code de sortie 0 ; suite complète 171 tests exécutés, 171 réussis, 0 échec, 0 erreur, code de sortie 0 en 5.827 s. Un `StarletteDeprecationWarning` de `httpx`/`starlette.testclient` est apparu, non bloquant.

Validation dans l'application réelle avec Playwright/Chrome, 10 captures dans `C:\Users\Chahd\AppData\Local\Temp\opencode\monitus-qa-v5\` : 1440×900 et 1440×1600 pour les cinq sections. Fond calculé `rgb(8, 5, 17)`, ambiance radiale détectée, libellés `rgb(245, 238, 255)`, aucun libellé sous 4,5:1, aucun titre coupé, aucun débordement horizontal, élément de navigation actif détecté sur les 10 pages, 0 erreur console, 0 bouton de déploiement, 0 URL d'image externe. Deux images de marque par page, toutes locales, avec un parent transparent. Une analyse PIL des 10 PNG donne une moyenne d'environ 19 à 34 pour le rouge, 10 à 14 pour le vert et 34 à 50 pour le bleu, avec 94 à 99 % de pixels sombres : l'interface est bien sombre et les accents fuchsia/violet sont présents sans dominer.

Les graphiques vérifiés après défilement ont `paper_bgcolor` `#080511`, `plot_bgcolor` `#0E061A`, police `#F5EEFF`, ticks `rgb(245, 238, 255)` et aucun tick peu contrasté. Les titres « Daily cross-hospital corroboration », « Hospital network · real hospital IDs » et « Tunis · HOSP_TUN — synthetic daily signals » ont été lus depuis la disposition Plotly, car `body.innerText` n'inclut pas le texte SVG des graphiques.

La preuve reste véridique : « Hedera integration pending », 6 champs « Unavailable · not supplied », aucun faux topic ID, aucune fausse transaction, contrat PROPOSED intact. Les interactions vérifient le changement de scénario, l'absence de signal en scénario normal, l'erreur de rapport isolée, le changement d'hôpital, la bascule de médiane, les filtres d'incident (1 non confirmé, 8 à révision), le panneau d'enquête et les deux cases de workflow simulé.

Deux ajustements de script QA ont été nécessaires, sans erreur applicative : la première lecture de couleur donnait `rgba(0,0,0,0)` parce que la propriété `background:` avec dégradés laissait la couleur de fond transparente ; l'utilisation séparée de `background-color` et `background-image` a donné `rgb(8, 5, 17)`. Deux contrôles interactifs ont aussi donné faux à tort : l'un lisait le titre Plotly dans `innerText`, l'autre lisait le texte de priorité avant la fin du rerender Streamlit. Les contrôles attendent désormais l'état réel ou lisent la disposition Plotly ; ils sont tous vrais. Aucune erreur console applicative rencontrée.

Incertitude : l'acceptation visuelle humaine finale des captures v5 reste à faire ; les contrôles ci-dessus sont programmatiques et ne remplacent pas une revue humaine. Aucune donnée patient, secret, portefeuille ou déploiement blockchain introduit.
---

## 2026-11-29 — Sprint HEDERA HCS IMPLEMENTATION 01

### 1) Objectif
Implémenter une intégration Hedera Consensus Service (HCS) réelle et démontrable pour MONITUS, sans patient réel, sans secret, sans master, sans push, sans PR, sans déploiement de contrat et sans écriture testnet non autorisée.

### 2) Travail réellement effectué
- Création d'un worktree séparé `feature/hedera-hcs` à partir de `origin/master` (`4a4aca0`) pour ne pas toucher les modifications FL non commitées de l'autre worktree.
- Lecture du dépôt de référence du formateur et de la documentation officielle du SDK Python Hiero.
- Création du paquet Python `hedera_hcs/` indépendant de Streamlit.
- Ajout de `scripts/hedera_hcs_demo.py`, `data/synthetic/hedera_incident.json`, `.env.example`, `requirements-hedera.txt` et `docs/HEDERA_HCS_INTEGRATION.md`.
- Modification de `.gitignore` pour ignorer la persistance locale `data/hedera/`.

### 3) Fonctions et logique apprises
- `canonical.py` transforme un incident synthétique en payload canonique versionné. Les champs sont dans un ordre fixe, les hôpitaux sont triés et uniques, les dates sont `YYYY-MM-DD`, et les champs inconnus ou ambigus sont refusés. Le JSON est compact, UTF-8, sans espaces et sans `NaN`.
- Trois empreintes distinctes sont conservées : `upstream_evidence_hash` venant de l'IA, `payload_hash` calculé sur le payload canonique, et `envelope_sha256` calculé sur les octets exacts envoyés à HCS. Il n'y a pas de hachage circulaire.
- Seul un petit envelope `schema_version`, `incident_id`, `hash_algorithm`, `payload_hash` est destiné à HCS. Aucun contenu clinique n'est publié.
- `offline.py` crée une preuve visiblement simulée : source `offline_simulation`, statut `simulated`, tous les identifiants Hedera restent `null`.
- `testnet.py` charge le SDK seulement quand nécessaire, refuse mainnet/previewnet, exige un `--allow-submit` ou `--allow-topic-create` explicite, et ne remplace jamais un échec réel par une simulation.
- `mirror.py` récupère le message exact par topic et numéro de séquence, décode la base64, compare les octets, le schéma, l'identité et le hash ancré, puis conserve le timestamp de consensus avec sa précision. Les 404, 429, timeouts et erreurs 5xx sont réessayés un nombre limité de fois puis restent récupérables.
- `persistence.py` écrit un fichier JSON unique de façon atomique avec `os.replace`. Une sauvegarde corrompue n'est pas écrasée silencieusement. Une nouvelle version est créée quand l'incident change.
- `service.py` fournit `get_evidence_dict(incident_id)` au futur Command Center. Les doublons réels sont bloqués. Si un identifiant de transaction a été capturé avant une exécution incertaine, l'état reste `submitted` avec note « ne pas resubmettre ».
- Un succès de reçu n'est pas une vérification : le statut `verified` exige la vérification indépendante par Mirror Node.

### 4) Résultats de tests réellement exécutés
- Baseline avant implémentation : `Ran 138 tests ... OK`.
- Nouveaux tests Hedera : `Ran 48 tests ... OK (skipped=1)` (le test réel opt-in est ignoré par défaut).
- Suite complète finale : `Ran 186 tests in 3.949s ... OK (skipped=1)`.
- Commandes utilisées avec le Python du projet :
  - `PYTHONPATH="$PWD" .../python -m unittest discover -s tests -p 'test_*.py'`
  - `PYTHONPATH="$PWD" .../python -m unittest discover -s tests -p 'test_hedera_*.py' -v`
- Démo offline réellement exécutée : payload_hash `93f6fd798e77bf1c5d7e42f52264787ffb06ba7949afea1909f6101a412572c5`, statut `simulated`, source `offline_simulation`, transaction_id/topic_id/sequence_number/consensus_timestamp tous `null`.
- Démo tamper réellement exécutée : hash modifié différent, `matches_anchored_hash=false`, `published=false`.
- Commande `submit` sans `--allow-submit` réellement exécutée : statut `failed`, aucun identifiant Hedera, erreur d'autorisation claire. Aucun appel réseau d'écriture.

### 5) Erreurs rencontrées et causes réelles
- Le CLI utilisait `EvidenceStore.path`, qui n'existe pas sur la classe → corrigé avec `DEFAULT_STORE_PATH`.
- La re-vérification d'un payload canonique stocké échouait parce que `schema_version` était refusé comme champ d'entrée → le schéma canonique est maintenant accepté seulement s'il est exactement `monitus.incident.v1`.
- Le faux SDK de test n'exposait pas `transaction_id` sur la fabrique de transaction → ajout de l'attribut dans le fake ; le code réel utilisait déjà la bonne API.
- Deux helpers de tests passaient deux fois le même argument keyword → corrigé.
- Une expression régulière de test était sensible à la casse pour « mainnet » → corrigé avec `(?i)mainnet`.
- La suite existante réécrit les fins de ligne des trois CSV synthétiques en CRLF. Comme c'était un effet de test et non notre travail, les trois fichiers ont été restaurés dans le worktree avant le commit. Les modifications FL de l'autre worktree n'ont pas été touchées.

### 6) Exemple utile
```python
from hedera_hcs import HCSEvidenceService

service = HCSEvidenceService()
evidence = service.get_evidence_dict("SYN-INC-2026-11-29-REGIONAL-001")
```

### 7) État Hedera réel et incertitude
- Exécution testnet réelle : **NON EXÉCUTÉE**. Aucune credential, topic autorisé ou autorisation d'écriture n'a été fournie.
- Aucun identifiant de transaction, topic, séquence, timestamp de consensus ou lien explorer n'a été inventé.
- Le SDK PyPI `hiero-sdk-python==0.3.0` a été vérifié en téléchargeant le paquet et en comparant les classes HCS avec la documentation officielle. Il n'a pas été installé dans le venv du projet afin de garder les tests normaux sans dépendance réseau.
- Incertitude restante : le comportement exact du réseau testnet et la latence d'indexation du Mirror Node ne peuvent être confirmés qu'avec une exécution autorisée.

### 8) Étapes suivantes
- Revue technique du diff et du document d'intégration.
- Fournir un compte testnet, une clé et un topic autorisé, puis approuver explicitement une écriture.
- Exécuter la démo B, puis la vérification C, et seulement alors rapporter `VERIFIED ON HEDERA TESTNET`.
- Ne pas faire de push, PR, merge, modification du dashboard ni écriture blockchain sans autorisation supplémentaire.


## 2026-11-29 — Sprint HEDERA HCS 02 : exécution testnet réelle et preuve vérifiée

- Date : 2026-11-29
- Étape : Sprint HCS 02, après le Sprint 01 implémenté sans écriture réseau.

- Travail dans le worktree `feature/hedera-hcs`, branche vérifiée avant modification, sans toucher `master`, `main`, `feature/command-center`, `demo/dashboard.py` ni la PR #2.
- Ajout de `hedera_hcs/normalize.py` pour mapper les évaluations MONITUS réelles sans inventer d'identité.
- Renforcement de `hedera_hcs/service.py` : autorisation avant persistance, récupération par identifiant de transaction, priorité des enregistrements réels sur les simulations.
- Renforcement de `hedera_hcs/testnet.py` : type de clé privée explicite, reçu, solde, information de topic, création de topic et récupération sans nouvelle transaction.
- Renforcement de `hedera_hcs/mirror.py` : corrélation transaction/timestamp/message, informations de compte et de topic, précision sur les octets récupérés.
- Correction de `hedera_hcs/persistence.py` pour conserver l'ordre exact des clés canoniques après relecture du fichier JSON.
- Correction de `hedera_hcs/evidence.py` pour exiger `submitted_bytes_sha256` dès qu'un identifiant de transaction réel existe.
- Ajout de `scripts/hedera_sdk_runtime_check.py` et `scripts/hedera_account_check.py`.
- Ajout de la commande `recover` dans `scripts/hedera_hcs_demo.py`.
- Ajout de `tests/test_hedera_sprint02.py` et ajustement de trois tests existants.
- Mise à jour de `.env.example`, `docs/HEDERA_HCS_INTEGRATION.md` et création de `docs/evidence/hedera-testnet-proof.json`.
- Ajout de ce journal. Aucun secret, aucune clé privée et aucune donnée patient réelle n'a été écrite dans ces fichiers.

Le Sprint 01 prouvait seulement le fonctionnement hors ligne. Il fallait vérifier le SDK réel, préserver un état récupérable si une transaction devenait incertaine, exécuter une seule écriture testnet autorisée avec des données synthétiques, puis fournir une preuve publique indépendamment vérifiable sans exposer la clé ni inventer de résultat.

- `normalize_assessment` copie seulement `date`, `status` et `supporting_hospitals` depuis une évaluation. Les champs `incident_id`, `scenario` et l'éventuel digest amont doivent être fournis par l'appelant. Les autres champs sont listés dans `unanchored_fields` : ils existent mais ne sont pas couverts par le hash HCS.
- L'autorisation est vérifiée avant toute écriture dans le store. Sans `--allow-submit` ou `--allow-topic-create`, aucun client SDK n'est créé et aucun appel réseau n'est fait.
- Dès que l'identifiant de transaction est connu, le service enregistre `submitted_bytes_sha256`, l'empreinte des octets exacts envoyés. Si l'exécution échoue après cette étape, l'état reste `submitted` avec la note « ne pas resubmettre automatiquement ».
- `recover_existing` interroge le reçu de la transaction d'origine, puis exige une correspondance unique dans le Mirror Node entre l'identifiant de transaction, le topic, le timestamp de consensus, le numéro de séquence et les octets du message. Il ne crée jamais de nouvelle transaction.
- Les enregistrements `hedera_testnet` priment sur les `offline_simulation` lors de la récupération du dernier état, même si une simulation plus récente existe. Toutes les versions restent consultables séparément.
- Le store JSON n'est plus écrit avec les clés triées. L'ordre des clés fait partie du contrat d'octets : le trier changeait l'empreinte des octets après relecture et empêchait la vérification réelle.
- Exemple utile :
  ```python
  from hedera_hcs import HCSEvidenceService
  from hedera_hcs.persistence import EvidenceStore

  service = HCSEvidenceService(store=EvidenceStore("data/hedera/evidence-sprint02.json"))
  preuve = service.get_evidence_dict("SYN-INC-2026-11-29-REGIONAL-001")
  ```

- Une clé privée hexadécimale de 32 octets peut être Ed25519 ou ECDSA. Le parseur générique du SDK a choisi Ed25519 alors que le compte était ECDSA. Il faut indiquer explicitement `HEDERA_PRIVATE_KEY_TYPE=ecdsa`.
- Un reçu Hedera n'est pas une vérification indépendante : il donne le statut de la transaction, mais le Mirror Node doit prouver que les octets exacts sont dans le topic.
- Le format d'identifiant de transaction change entre le SDK (`0.0.10621505@1795960683.205219030`) et le Mirror Node (`0.0.10621505-1795960683-205219030`).
- `BUSY (12)` est un refus temporaire du service Hedera. Une requête Mirror Node en lecture seule peut confirmer le compte sans écriture.
- HashScan peut retourner 404 pour une URL pourtant logique ; la preuve publique ne doit contenir que des URLs réellement vérifiées en HTTP 200.

- **Erreur 1** : `CryptoGetAccountBalanceQuery` a échoué plusieurs fois avec `BUSY (12)`. Cause : service testnet occupé, pas un problème de signature. Correction : repli documenté sur l'API Mirror Node en lecture seule.
- **Erreur 2** : première création de topic avec `INVALID_SIGNATURE (7)`, transaction `0.0.10621505@1795960472.208796501`. Cause réelle : clé ECDSA analysée comme Ed25519 par le parseur générique du SDK. Correction : `HEDERA_PRIVATE_KEY_TYPE=ecdsa` et appel à `from_string_ecdsa`.
- **Erreur 3** : la vérification réelle échouait avec « Retrieved HCS bytes differ from the locally recorded submitted bytes ». Cause réelle : `persistence.py` écrivait le JSON avec `sort_keys=True`, ce qui changeait l'ordre des clés de l'envelope après rechargement. Correction : ne plus trier les clés.
- **Erreur 4** : le callback de transaction créait un enregistrement intermédiaire sans `submitted_bytes_sha256`, puis le service le rejetait comme « unresolved ». Correction : enregistrer l'empreinte des octets en même temps que l'identifiant de transaction.
- **Erreur 5** : la commande `submit` avec le store par défaut a échoué avec « Offline evidence cannot contain submission metadata ». Cause réelle : le store ignoré `data/hedera/evidence.json` contenait encore les preuves fictives du Sprint 01 avec un ancien digest. Correction : utiliser un store séparé `data/hedera/evidence-sprint02.json` et ne pas modifier l'ancien.
- **Erreur 6** : la suite complète dans le `.venv` du worktree a échoué avec `ModuleNotFoundError: No module named 'pandas'`. Cause réelle : cet environnement ne contient volontairement que le SDK Hedera. Aucune dépendance non liée n'a été installée ; la suite a été relancée avec le `.venv` existant du projet, qui contient les dépendances du dashboard.

- Ajout d'un repli Mirror Node pour la vérification de compte, sans écriture.
- Ajout d'un type de clé explicite validé avant le chargement du SDK, avec test de non-régression.
- Suppression du tri des clés dans le store, avec test de non-régression.
- Correction du callback pour conserver un état valide et récupérable.
- Séparation du store réel Sprint 02 du vieux store Sprint 01.
- Utilisation de l'environnement Python du projet pour la suite complète, sans installer ni mettre à jour d'autre paquet.

### 8) Résultats réels des commandes et tests exécutés
- Vérification des secrets : `.env` ignoré, non suivi, mode `600 firas:firas`, `repr` de configuration avec `private_key=<redacted>` ; clé privée jamais affichée.
- `scripts/hedera_sdk_runtime_check.py` : `sdk_version=0.3.0`, `python_version=3.13.7`, `writes_executed=false`, `status=ok`.
- `scripts/hedera_account_check.py` : SDK `BUSY (12)`, repli Mirror Node, compte `0.0.10621505`, solde `1000.0 HBAR` avant création puis `999.41584995 HBAR` après.
- Démo offline : payload_hash `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611`, envelope_sha256 `409ce8a5f1f3f130778aa89db998d4fd900d19c96cd7ba2b88384016aee46d23`, statut `simulated`, métadonnées réelles toutes `null`.
- Création d'un seul topic : `0.0.11662667`, transaction `0.0.10621505@1795960582.228306293`, timestamp `1795960590.589363104`, `deleted=false`, clés admin et submit présentes.
- Un seul message synthétique soumis : transaction `0.0.10621505@1795960683.205219030`, topic `0.0.11662667`, séquence `1`.
- Vérification Mirror exécutée deux fois dans deux processus séparés : `status=verified`, timestamp de consensus `1795960689.289430104`.
- Transaction Mirror : `0.0.10621505-1795960683-205219030`, résultat `SUCCESS`, nom `CONSENSUSSUBMITMESSAGE`, topic cohérent.
- Récupération : reçu trouvé, corrélation timestamp/message réussie, octets récupérés égaux aux octets soumis, aucun nouvel identifiant de transaction généré.
- Démo de falsification locale : hash modifié `d589d48af951f3e95a7f6871b7cf36a496eee5b5d2fd0b55abdca7fe01bbfd27`, `matches_anchored_hash=false`, `published=false`.
- Quatre URLs Mirror Node ont répondu HTTP 200 ; trois URLs HashScan candidates ont répondu HTTP 404 et n'ont pas été incluses dans la preuve.
- Tests Hedera avec le `.venv` du worktree : `Ran 65 tests`, `OK (skipped=1)`, soit 64 réussis, 0 échec, 0 erreur, 1 test réel opt-in ignoré volontairement.
- Suite complète avec le `.venv` existant du projet : `Ran 203 tests`, `OK (skipped=1)`, soit 202 réussis, 0 échec, 0 erreur, 1 ignoré.
- Suite complète avec le `.venv` du worktree (SDK seulement) : `Ran 203 tests`, `FAILED (failures=1, skipped=1)`, unique échec dû à l'absence de `pandas`. Ce résultat est rapporté tel quel, sans masquer l'environnement utilisé.

### 9) Incertitude et état réel
- Exécution testnet réelle : **OUI**, uniquement sur testnet, avec une seule transaction de création de topic réussie après un échec de signature, et un seul message HCS synthétique.
- Aucune donnée patient réelle, aucun mainnet, aucun previewnet, aucun contrat intelligent, aucun portefeuille créé, aucun déploiement, aucune PR créée ou fusionnée, aucun force-push et aucune modification du dashboard.
- L'indexation du Mirror Node est éventuelle : une vérification immédiate peut rester `submitted`, puis devenir `verified` plus tard avec la même commande de lecture seule.
- La preuve publique est dans `docs/evidence/hedera-testnet-proof.json`. Elle contient uniquement des métadonnées publiques et synthétiques vérifiées.
- Incertitude restante : la validité clinique d'une alerte n'est pas prouvée par HCS ; le contrat proposé au Command Center doit encore être accepté par l'équipe consommatrice ; le topic utilise la clé de l'opérateur comme clé de publication, donc il n'est pas limité à un éditeur distinct.

### 10) Ce qu'il reste à faire
- Terminer la revue finale du diff et des secrets.
- Commiter puis pousser uniquement la branche `feature/hedera-hcs`, sans force-push, sans PR et sans fusion.
- Ne jamais relancer `submit` sur le store Sprint 02 : la protection anti-doublon doit bloquer la même preuve. Pour toute vérification future, utiliser `verify` ou `recover` avec `--store data/hedera/evidence-sprint02.json`.


## 2026-11-29 — Sprint HEDERA HCS 03 : contrat de preuve exact et portabilité

- Étape : Sprint HCS 03, après la preuve testnet réelle du Sprint 02.

- Branche `feature/hedera-hcs` vérifiée avant modification ; `master`, `main`, `feature/command-center`, `demo/dashboard.py` et la PR #2 n'ont pas été modifiés.
- Branche distante `origin/feature/command-center` inspectée en lecture seule au commit exact `832d02b3ddd5dd9fb53b89b81130a8cafe7738b1` ; aucun checkout de cette branche n'a été fait.
- Ajout de `hedera_hcs/query.py` : requête typée à quatre champs (`assessment_date`, `scenario`, `incident_id`, `payload_hash`), sans repli faible.
- Ajout de `hedera_hcs/portable.py` : lecture validée de la preuve publique inchangée et ré-vérification Mirror explicite en lecture seule.
- Modification de `hedera_hcs/normalize.py` : scénario obligatoire, identifiant d'incident dérivé de façon déterministe quand il est absent, rapport `anchored_fields` / `unanchored_fields`.
- Modification de `hedera_hcs/evidence.py` : projection publique exacte `monitus.evidence-record.v1`, séparation avec l'enregistrement interne, validation des états, sources et URLs.
- Modification de `hedera_hcs/persistence.py` : sélection exacte déterministe, clé logique anti-doublon et import protégé.
- Modification de `hedera_hcs/service.py` et `hedera_hcs/__init__.py` : API de requête, fournisseur exact en lecture seule, import et ré-vérification de la preuve.
- Ajout de `tests/test_hedera_sprint03.py` (32 tests), de `docs/HEDERA_EVIDENCE_CONTRACT_V1.md` (PROPOSED) et mise à jour de `docs/HEDERA_HCS_INTEGRATION.md`.
- `docs/evidence/hedera-testnet-proof.json` n'a pas été modifié. Ajout de ce journal. Aucun secret ni donnée patient réelle n'a été écrit.

La preuve Sprint 02 était réelle mais isolée. Il fallait la rendre consultable par un futur consommateur sans inventer d'identité, sans exposer de clé, sans dépendre du store local ignoré et sans attacher un ancien incident synthétique à une évaluation différente du Command Center.

- Une date seule ne suffit pas : deux scénarios peuvent exister le même jour. La requête contient donc toujours la date, le scénario choisi explicitement, l'identifiant d'incident et le hash exact de la version canonique.
- Quand l'évaluation ne possède pas d'identifiant, `derive_incident_id` mélange seulement les données anonymisées et ancrées : scénario, date, statut, hôpitaux triés et éventuel digest amont. Le résultat est stable après redémarrage ; ce n'est jamais un UUID aléatoire.
- `monitus.incident.v1` et le hachage canonique n'ont pas changé. Une seule implémentation (`hedera_hcs.canonical`) calcule les octets et empreintes.
- Le public reçoit un objet `monitus.evidence-record.v1` précis. Les sept champs historiques sont conservés. Les champs internes restent locaux. Il n'existe pas de second champ `state`.
- Les états persistés sont `pending`, `simulated`, `submitted`, `verified`, `mismatch` et `failed`. Les libellés `missing` et `unavailable` appartiennent seulement à l'interface et ne sont jamais enregistrés comme statut.
- Un enregistrement réel prime sur une simulation plus récente ; toutes les versions restent consultables et un `mismatch` postérieur reste visible.
- `get_matching_evidence` ne écrit rien, ne charge pas de credentials, ne fait pas de requête réseau et ne retombe jamais sur une correspondance plus faible. Si aucun store local n'est utilisable, la preuve publique validée sert uniquement en cas d'égalité exacte des quatre champs.
  from hedera_hcs import build_evidence_query, HCSEvidenceService

  query = build_evidence_query(assessment, scenario="regional_outbreak")
  record = HCSEvidenceService().get_matching_evidence(query)

- Une requête par date est ambiguë : le scénario fait partie de l'identité logique, même quand l'évaluation du Command Center ne le porte pas.
- Une preuve capturée et une re-vérification réseau en direct sont deux affirmations différentes. La preuve publique n'invente pas `verified_at` ; elle n'a qu'une date de capture.
- Il faut séparer l'enregistrement interne complet de l'objet public exact consommé par un tableau de bord.
- Un store local corrompu ou obsolète ne doit jamais être réparé silencieusement par une simple lecture.
- `HashScan` n'a pas fourni d'URL vérifiée ; `explorer_url` reste donc `null`, seules les URLs Mirror Node vérifiées sont exposées.

- **Erreur 1** : le validateur de preuve refusait initialement `writes_executed=false`. Cause réelle : test booléen inversé. Correction : refuser uniquement `true`.
- **Erreur 2** : la validation d'URL refusait l'URL Mirror avec `?timestamp=...`. Cause réelle : interdiction trop large des paramètres de requête. Correction : conserver l'hôte HTTPS autorisé et interdire seulement credentials et fragments.
- **Erreur 3** : la lecture manuelle a échoué à cause de l'ancien store ignoré `data/hedera/evidence.json`, non conforme au contrat actuel. Cause réelle : données de test anciennes, pas la preuve publique. Correction : attraper l'erreur du store en lecture seule, jamais l'écraser, puis utiliser la preuve validée uniquement sur correspondance exacte.
- **Erreur 4** : un test de concurrence supposait que les deux soumissions retournent un enregistrement. Cause réelle : la protection anti-doublon lève correctement `DuplicateSubmissionError` pour la seconde. Correction : le test accepte maintenant un enregistrement et une erreur attendue.
- **Erreur 5** : suite complète intermédiaire dans le `.venv` du projet : `Ran 235 tests`, `FAILED (errors=1, skipped=1)`. Cause réelle : `mock.patch("hiero_sdk_python.Client", create=True)` essaie d'importer un module absent de cet environnement. Correction : patcher `sys.modules` avec `None` ; aucune dépendance installée.
- **Erreur 6** : la suite complète a modifié les fins de ligne de trois CSV synthétiques. Cause réelle : écriture de fichiers par des tests existants. Correction : restauration via `git checkout --` et vérification que le contenu était identique.

- Chaque correction a été ajoutée avec un test de non-régression dans `tests/test_hedera_sprint03.py`.
- La preuve publique est validée avant toute utilisation : hash canonique, enveloppe, octets soumis/reçus, correspondance transaction/topic/timestamp et absence de champs secrets.
- La lecture exacte ne modifie aucun état ; l'import dans un store reste une opération explicite et protégée contre le remplacement d'une preuve réelle.

- Module Sprint 03 avec le `.venv` du worktree : `Ran 41 tests`, `OK` — 41 réussis, 0 échec, 0 erreur, 0 ignoré.
- Module Sprint 03 avec le `.venv` du projet : `Ran 41 tests`, `OK` — 41 réussis, 0 échec, 0 erreur, 0 ignoré.
- Suite Hedera combinée avec le `.venv` du worktree : `Ran 106 tests`, `OK (skipped=1)` — 105 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Suite complète avec le `.venv` du projet : `Ran 244 tests`, `OK (skipped=1)` — 243 réussis, 0 échec, 0 erreur, 1 ignoré.
- Les anciens comptes corrects restent : Sprint 02 Hedera `65 découverts, 64 réussis, 1 ignoré` ; suite complète Sprint 02 `203 découverts, 202 réussis, 1 ignoré`. Aucun test ignoré n'est compté comme réussi.
- Preuve publique lue sans `.env` ni store ignoré : `verification_status=verified`, `explorer_url=null`, `verified_at=null`, URL Mirror de transaction exposée.
- Évaluation réelle `2024-03-18` du scénario `regional_outbreak` : identifiant dérivé `INC-A0F33A2EA29DDEE2167FE988`, payload hash `4ec508725a452768c05a42a52a305141ac05c2e81f4a5a25bf04433edc90277a`, aucune correspondance avec la preuve historique.

- Aucune nouvelle écriture Hedera : aucun topic, message HCS, contrat, mainnet, previewnet, portefeuille ou déploiement.
- Aucune PR créée ou fusionnée, aucun force-push, aucune modification du dashboard ni des branches protégées.
- La ré-vérification Mirror en direct a été implémentée et testée avec des réponses simulées ; elle n'a pas été relancée contre le réseau pendant ce sprint.
- Le contrat partagé reste **PROPOSED** : l'intégration de bout en bout n'est pas terminée tant que l'équipe Command Center n'a pas accepté les changements côté dashboard.
- La preuve historique est un incident synthétique autonome de 2026. Elle n'est pas une preuve d'une évaluation réelle de 2024 et ne doit pas être réinterprétée.

- Examiner le diff complet et scanner les secrets avant commit.
- Commiter puis pousser uniquement `feature/hedera-hcs`, sans force-push ni PR.
- Attendre l'accord technique conjoint avant tout changement `demo/dashboard.py` ou toute publication réelle sur HCS.

### 11) Correction après revue finale (ajout)
- Trois défauts réels ont été trouvés par une relecture indépendante avant commit.
- **Défaut A** : `query_from_canonical_payload` cherchait `payload_hash` dans le payload canonique. Cause réelle : ce payload ne contient jamais sa propre empreinte. Correction : recalculer le hash avec `canonical_incident`, puis comparer la requête à celle de la preuve.
- **Défaut B** : un store local avec un ancien enregistrement invalide pouvait lever `CanonicalEvidenceError` au lieu d'être ignoré en lecture seule. Cause réelle : la validation du store ne convertissait pas toutes les erreurs de contrat. Correction : `EvidenceStore` transforme ces erreurs en `EvidenceStoreError`, et le service les ignore sans réécrire le fichier.
- **Défaut C** : la re-vérification Mirror pouvait laisser passer le statut interne `pending`. Cause réelle : le statut du vérificateur était copié sans conversion. Correction : `pending` devient `submitted`, `failed` reste `failed`, `mismatch` reste `mismatch`, et tout statut inconnu devient `mismatch`.
- Trois tests de non-régression ont été ajoutés. Comptes réels après cette première correction : module Sprint 03 `35 réussis`, suite Hedera `100 découverts / 99 réussis / 1 ignoré`, suite complète `238 découverts / 237 réussis / 1 ignoré`. Ces comptes sont remplacés par les comptes finaux de la section 12.

### 12) Seconde relecture et comptes finaux (ajout)
- Une seconde relecture en lecture seule a trouvé trois groupes de défauts supplémentaires avant commit.
- **Défaut D** : une valeur corrompue non hachable dans `verification_status` ou `source` pouvait lever `TypeError` au lieu d'une erreur de contrat. Cause réelle : tests d'appartenance sur des ensembles sans contrôle de type. Correction : `EvidenceRecord` et `PublicEvidenceRecord` vérifient d'abord le type `str`.
- **Défaut E** : un artefact de preuve qui lève `CanonicalEvidenceError` pouvait interrompre le fournisseur en lecture seule. Cause réelle : `load_public_proof` n'était pas entouré de cette erreur. Correction : `get_matching_evidence` retourne `None` pour cette erreur, sans écriture ni repli faible.
- **Défaut F** : un statut `failed` du vérificateur Mirror était enregistré comme `submitted`. Cause réelle : seules les branches `verified` et `mismatch` étaient explicites. Correction : `verify_existing` et `recover_existing` persistent maintenant `failed`.
- Erreur réelle pendant l'ajout du test de récupération : le premier essai a affiché `AssertionError: 'submitted' != 'failed'`. Cause réelle : la branche `STATUS_FAILED` avait été ajoutée à `verify_existing` mais pas à `recover_existing`. Correction : ajout explicite de la branche dans `recover_existing`.
- Quatre tests de non-régression supplémentaires ont été ajoutés (valeurs non hachables, erreur canonique de la preuve, échec persisté après vérification, échec persisté après récupération).
- Comptes observés après la seconde relecture : module Sprint 03 `Ran 39 tests`, `OK` — 39 réussis ; suite Hedera combinée `Ran 104 tests`, `OK (skipped=1)` — 103 réussis et 1 ignoré volontairement ; suite complète `Ran 242 tests`, `OK (skipped=1)` — 241 réussis et 1 ignoré. Ces comptes sont remplacés par les comptes finaux de la section 13.
- La suite complète a de nouveau modifié les fins de ligne de trois CSV synthétiques ; ces fichiers ont été restaurés avec `git checkout --` et ne font pas partie du diff final.
- Aucun secret, donnée patient réelle, nouveau topic, message HCS, contrat, portefeuille, déploiement, PR, fusion, force-push ou modification de branche protégée n'a été ajouté. `demo/dashboard.py` et `docs/evidence/hedera-testnet-proof.json` restent inchangés.
- Le contrat partagé reste **PROPOSED**. L'intégration de bout en bout n'est pas déclarée terminée tant que l'équipe Command Center n'a pas accepté les changements côté dashboard.

### 13) Troisième relecture, corruption supplémentaire et comptes définitifs (ajout)
- Une troisième relecture en lecture seule a trouvé deux chemins de corruption qui pouvaient encore faire lever une exception Python non contractuelle pendant une lecture du store local.
- **Défaut G** : `verified_at` pouvait être un nombre. Cause réelle : `fullmatch` était appelé sans vérifier que la valeur était une chaîne. Correction : exiger `str` avant la validation du format.
- **Défaut H** : `canonical_payload` pouvait être une liste. Cause réelle : le code appelait `.get()` avant d'exiger un objet. Correction : refuser tout `canonical_payload` qui n'est pas un dictionnaire.
- Un test de non-régression avec deux variantes (`verified_at` numérique et `canonical_payload` en liste) a été ajouté. Le fournisseur retourne la preuve publique exacte et le fichier local corrompu reste inchangé.
- Comptes observés après la troisième relecture : module Sprint 03 `Ran 40 tests`, `OK` — 40 réussis ; suite Hedera combinée `Ran 105 tests`, `OK (skipped=1)` — 104 réussis et 1 ignoré volontairement ; suite complète `Ran 243 tests`, `OK (skipped=1)` — 242 réussis et 1 ignoré. Ces comptes sont remplacés par les comptes finaux de la section 14.
- Les trois CSV synthétiques modifiés par la suite complète ont été restaurés une nouvelle fois ; ils ne font pas partie du commit.
- Aucune erreur réseau n'a été rencontrée : la ré-vérification live reste testée avec des réponses simulées uniquement. Aucune nouvelle écriture Hedera, clé, donnée patient réelle, PR, fusion, force-push ou modification protégée n'a été ajoutée.

### 14) Quatrième relecture, scénario non hachable et comptes finaux (ajout)
- Une quatrième relecture en lecture seule a trouvé un dernier chemin de corruption : un scénario sous forme de liste ou de dictionnaire pouvait lever `TypeError` lors d'un test d'appartenance.
- **Défaut I** : `canonical_incident` vérifiait `scenario` dans l'ensemble des scénarios avant d'exiger une chaîne. Cause réelle : appartenance à un `frozenset` avec une valeur non hachable. Correction : exiger `str` avant l'appartenance.
- **Défaut J** : `EvidenceQuery` avait le même risque. Correction : exiger `str` et lever `EvidenceQueryError`.
- Deux tests de non-régression ont été ajoutés : un store corrompu avec `canonical_payload.scenario=[]` est ignoré sans réécriture, et une requête avec un scénario non hachable lève une erreur de contrat au lieu d'un `TypeError`.
- Comptes finaux réellement observés : module Sprint 03 `Ran 41 tests`, `OK` — 41 réussis ; suite Hedera combinée `Ran 106 tests`, `OK (skipped=1)` — 105 réussis et 1 ignoré volontairement ; suite complète `Ran 244 tests`, `OK (skipped=1)` — 243 réussis et 1 ignoré. Aucun test ignoré n'est compté comme réussi.
- Les CSV modifiés par la suite complète ont été restaurés. Aucune erreur réseau, aucun secret, aucune donnée patient réelle, aucune écriture Hedera supplémentaire, aucune PR, fusion, force-push ou modification de branche protégée n'a été ajoutée.
- Le contrat reste **PROPOSED** ; l'intégration de bout en bout n'est pas déclarée terminée.


## 2026-11-29 — Sprint HEDERA HCS 04 : couverture v2, identité stable et préparation de publication

- Étape : Sprint HCS 04, après le contrat exact du Sprint 03.

- Branche `feature/hedera-hcs` vérifiée avant modification ; elle était synchronisée avec `origin/feature/hedera-hcs` au commit `1b15cfe40f1691d9f2181f19b3ca230197f20fd7`.
- Aucune modification de `master`, `main`, `feature/command-center`, `demo/dashboard.py`, de la PR #2 ni de `docs/evidence/hedera-testnet-proof.json`.
- Réécriture de `hedera_hcs/canonical.py` : un seul point d'hachage canonique pour `monitus.incident.v1` (preuve historique inchangée) et `monitus.incident.v2` (évaluation complète à neuf champs).
- Réécriture de `hedera_hcs/normalize.py` : identité stable, scénario explicite, `assessment_id` optionnel fourni par la source, et retour au adaptateur v1 seulement pour une ancienne évaluation incomplète.
- Mise à jour de `query.py`, `evidence.py`, `portable.py`, `service.py`, `mirror.py` et `__init__.py` pour la requête exacte à quatre champs, les deux extensions publiques compatibles et les six valeurs de provenance.
- Ajout de `hedera_hcs/publication.py`, `scripts/hedera_command_center_publication.py`, `data/synthetic/hedera_command_center_assessment.json` et `docs/evidence/hedera-command-center-golden.json`.
- Ajout de `tests/test_hedera_sprint04.py` (33 tests) et mise à jour de `tests/test_hedera_sprint03.py`.
- Mise à jour de `docs/HEDERA_EVIDENCE_CONTRACT_V1.md` et `docs/HEDERA_HCS_INTEGRATION.md`. Le contrat partagé reste **PROPOSED**.

Le Sprint 03 permettait une lecture exacte mais n'anchrait que trois champs de l'évaluation. Il fallait couvrir les neuf champs réels du Command Center, rendre l'identité stable quand le contenu change, distinguer clairement une preuve capturée d'une re-vérification live, et préparer une publication future sans jamais la déclencher sans autorisation séparée.

- `canonical.py` choisit le schéma depuis `schema_version`. Une absence de version signifie v1 pour garder les octets historiques. Une version inconnue est refusée. Il n'y a pas de conversion v2 vers v1 pour une évaluation complète.
- Le payload v2 contient : schéma, identifiant, date, scénario, statut, hôpitaux triés, nombre de sites, explication, dates de preuve, checks réussis/échoués, avertissements et `upstream_evidence_hash` explicite (`null` si absent). Les listes de checks gardent leur ordre ; les hôpitaux sont triés car c'est un ensemble.
- L'identifiant stable vient seulement du contexte immuable : type d'évaluation, scénario explicite, date canonique et `assessment_id` optionnel. Le statut, les hôpitaux, l'explication et le digest amont sont exclus de l'identité mais sont bien ancrés dans le hash. Exemple : `INC-62910CA8065DE496CA113941` pour l'évaluation synthétique `2024-03-18` / `regional_outbreak`.
- `EvidenceQuery` garde exactement quatre champs : date, scénario, identifiant et hash. Il n'existe ni recherche par date seule, ni repli « latest », ni scénario implicite. Une lecture ne charge pas de credentials et ne contacte pas le réseau.
- Les états (`pending`, `submitted`, `verified`, `failed`, `mismatch`, `simulated`) restent séparés de la provenance. Celle-ci indique comment l'affirmation a été obtenue : preuve capturée, re-vérification live, import non vérifié, préparation hors ligne, désaccord autoritaire ou vérification live non concluante.
- Le fichier doré contient les valeurs attendues et reste `not_published`. La commande `prepare` recalcule tout et refuse toute différence. Elle ne crée pas de store, ne lit pas de clé et ne publie rien. Exemple :
  ```bash
  PYTHONPATH="$PWD" .venv/bin/python scripts/hedera_command_center_publication.py prepare
- La publication réelle nécessite une autorisation distincte et explicite. Un reçu `submitted` n'est pas une vérification indépendante.

- Une identité logique stable ne doit pas changer quand une preuve est corrigée ; sinon la même évaluation paraît être deux incidents différents.
- Un `assessment_id` est un discriminateur fourni par la source. Le module ne doit jamais inventer d'UUID pour séparer deux évaluations du même jour.
- `upstream_evidence_hash` peut être ancré sans faire partie de l'identité : c'est une donnée mutable capable de changer le hash sans changer l'incident logique.
- La provenance évite de confondre « vérifié autrefois », « vérifié maintenant », « importé », « préparé hors ligne » et « échec temporaire ».
- Un fichier doré avec empreintes attendues permet de détecter toute dérive du format canonique avant une publication autorisée.

- **Erreur 1** : `NameError: name 'scenario' is not defined` dans la construction v2. Cause réelle : variable locale omise. Correction : utiliser explicitement le scénario validé.
- **Erreur 2** : les anciennes évaluations minimales du Sprint 02 échouaient quand on exigeait les neuf champs. Cause réelle : application de v2 à un ancêtre incomplet. Correction : chemin v1 réservé aux évaluations incomplètes, jamais repli depuis une évaluation complète.
- **Erreur 3** : `ImportError: cannot import name 'DEFAULT_PROOF_PATH' from 'hedera_hcs'`. Cause réelle : constante définie dans `hedera_hcs.portable`, pas exportée à la racine. Correction : importer depuis `hedera_hcs.portable`.
- **Erreur 4** : `parse_envelope` manquait dans les imports du nouveau test. Cause réelle : oubli dans la liste d'import. Correction : ajout de l'import.
- **Erreur 5** : un test appelait `canonical_incident` sur un dictionnaire encore au format évaluation. Cause réelle : ce dictionnaire n'avait pas encore été normalisé, donc le dispatch prenait v1 et refusait les champs supplémentaires. Correction : appeler d'abord `incident_from_assessment`.
- **Erreur 6** : une commande de test a utilisé un chemin de worktree dupliqué `/home/firas/2 FIRAS/2 FIRAS/...`. Cause réelle : faute de frappe dans l'appel. Correction : chemin exact `/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs`.
- **Erreur 7** : la suite complète dans le `.venv` du worktree a affiché 1 échec, `ModuleNotFoundError: No module named 'pandas'`. Cause réelle : cet environnement contient seulement le SDK Hedera. Correction : aucun paquet installé ; suite relancée avec le `.venv` du projet qui possède les dépendances du dashboard.
- Aucune erreur réseau n'a été rencontrée pendant la re-vérification live autorisée en lecture seule.

Chaque correction a été couverte par un test de non-régression dans `tests/test_hedera_sprint03.py` ou `tests/test_hedera_sprint04.py`. Les tests vérifient notamment l'ordre exact des champs v2, les hash attendus, l'absence de repli faible, les deux extensions publiques, les six provenances, le refus de publication sans autorisation et la détection d'une falsification du fichier doré.

- Avant implémentation : suite Hedera combinée `Ran 106 tests`, `OK (skipped=1)` ; suite complète `Ran 244 tests`, `OK (skipped=1)`.
- Module Sprint 04 : `Ran 33 tests`, `OK` — 33 réussis, 0 échec, 0 erreur, 0 ignoré.
- Suite Hedera combinée après changements : `Ran 139 tests`, `OK (skipped=1)` — 138 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Suite complète avec le `.venv` du projet : `Ran 277 tests`, `OK (skipped=1)` — 276 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Dry run réel : `mode="dry_run"`, `published=false`, `status="not_published"`, `guard="expected_hashes_match"`. Aucun fichier `data/hedera/evidence-sprint04.json` n'a été créé.
- Valeurs attendues et observées : identifiant `INC-62910CA8065DE496CA113941`, payload SHA-256 `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, envelope SHA-256 `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`.
- Re-vérification live réelle de la preuve historique inchangée : `status="verified"`, `verified=true`, `verified_at="2026-11-29T17:00:41Z"`, topic `0.0.11662667`, séquence `1`, timestamp `1795960689.289430104`, provenance `live_reverification`.
- Preuve historique conservée : payload SHA-256 `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611` et envelope SHA-256 `409ce8a5f1f3f130778aa89db998d4fd900d19c96cd7ba2b88384016aee46d23`.

- Aucune nouvelle écriture Hedera : aucun topic, message HCS, contrat, portefeuille, mainnet, previewnet ou déploiement. Aucune clé ni credential n'a été ajoutée aux fichiers suivis.
- Aucune donnée patient réelle n'a été utilisée ; la fixture est entièrement synthétique et non identifiante.
- Aucune PR créée ou fusionnée, aucune modification de branche protégée, aucun force-push et aucune modification du dashboard.
- La preuve Sprint 02 reste un incident synthétique autonome. La re-vérification live confirme cette preuve historique ; elle ne prouve pas qu'une évaluation du Command Center est vérifiée.
- Le contrat partagé reste **PROPOSED**. L'intégration de bout en bout n'est pas déclarée terminée.
- Incertitude restante : la publication v2 réelle n'a pas été exécutée. Elle demande une autorisation explicite, des credentials configurés, une vérification Mirror séparée après publication et l'acceptation du contrat par l'équipe Command Center.

- Examiner le diff complet, vérifier l'absence de secrets et de branches protégées modifiées.
- Commiter puis pousser uniquement `feature/hedera-hcs`, sans force-push, PR ni fusion.
- Attendre l'autorisation séparée avant d'exécuter la commande `publish --allow-testnet-publish`.

### 11) Vérification finale relancée avant commit
- Suite Hedera combinée relancée après la documentation : `Ran 139 tests in 0.185s`, `OK (skipped=1)` — 138 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Suite complète relancée avec le `.venv` du projet : `Ran 277 tests in 2.900s`, `OK (skipped=1)` — 276 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Les trois CSV synthétiques modifiés par les tests ont été restaurés avec `git checkout --` ; ils ne font pas partie du changement.
- Aucune erreur rencontrée pendant cette dernière exécution.

## 30 novembre 2026 - CHAHD-04C : branche d'intégration de publication

Objectif : réunir les historiques épinglés de CHAHD et FIRAS sur une branche
d'intégration distincte, brancher le fournisseur de preuve FIRAS au Command
Center, puis vérifier sans écrire sur Hedera ni publier quoi que ce soit.

### 1) Historique et branches
- Branche créée : `integration/monitus-release`, worktree séparé
  `C:\Users\Chahd\MONITUS-release`. Le worktree CHAHD actif est resté sur
  `feature/command-center` propre à `832d02b3ddd5dd9fb53b89b81130a8cafe7738b1`.
- Base commune vérifiée : `4a4aca0f254f1a60b2251f97cf59afdcc2f725b8`.
- Fusion CHAHD `--no-ff` : `0c66fc7f4e864ed41d45f839477a9e2b08792d31`, parents
  master et `832d02b3ddd5dd9fb53b89b81130a8cafe7738b1`.
- Fusion FIRAS `--no-ff` : `e12c1ac5d59103b1b256370be13c9b3de3c76f3a`, parents
  la fusion CHAHD et `3509703b9b4ea0d80d5fab1a022247ce93a71460`.
- La tête fédérée `1087ac477b84626d15cbc98a771adbe15e05c443` n'est pas un
  ancêtre de la branche d'intégration. Aucune PR, rebase, squash, reset ni
  force-push n'a été fait.
- Conflit `LEARNED.md` résolu en conservant toutes les lignes uniques des deux
  branches : 308 lignes CHAHD et 519 lignes FIRAS présentes dans la fusion.

### 2) Contrat et adaptateur
- `docs/HEDERA_EVIDENCE_CONTRACT.md` est devenu le contrat courant unique.
  `docs/HEDERA_EVIDENCE_CONTRACT_V1.md` est conservé comme source historique
  remplacée. Le contrat reste **PROPOSED** et l'acceptation du consommateur est
  conditionnelle, sans autorisation de publication.
- Nouveau fichier `demo/evidence_adapter.py` : requête exacte à quatre champs
  (`date`, `scenario`, `incident_id`, `payload_hash`), cache clé par cette
  requête complète, lecture seule, sans credentials, réseau, écriture, signature
  ni hash codé en dur en production.
- `demo/dashboard.py` n'a plus de recherche par date seule. Le hook reçoit un
  `EvidenceQuery`. Le fournisseur réel est attaché paresseusement via
  `ensure_default_evidence_provider()`, et le bouton de rafraîchissement vide
  seulement le cache mémoire.
- Les cinq sections, le thème dark neon V5, les seuils, les scénarios, les
  marques officielles transparentes et la sémantique d'autorisation humaine ont
  été conservés. Aucun changement aux détecteurs, CSV synthétiques, jeux de
  données ni à `hedera_hcs/canonical.py`.

### 3) Vérifications réelles
- Après correction de l'interface du fournisseur, tests ciblés :
  `Ran 58 tests in 0.799s` / `OK`. Les 24 tests du consommateur FIRAS couvrent
  requête exacte, isolation par scénario, tous les états, provenance et
  fraîcheur, cache, initialisation sans credentials, réponses malformées,
  timeout et absence d'écriture.
- Suite combinée complète relancée deux fois : d'abord
  `Ran 335 tests in 10.583s` / `OK (skipped=1)`, puis après correction
  `Ran 335 tests in 9.326s` / `OK (skipped=1)`. Le test ignoré est celui du
  testnet réel opt-in, non activé.
- Porte de hachage rejouée dans deux processus Python neufs après la dernière
  correction (PID 15680 et 15592) : empreinte de l'évaluation
  `417925330aced3810ee5c7772e954dabd3da02b90138a506436e6160f35c50ac`,
  identifiant `INC-62910CA8065DE496CA113941`, hash du payload
  `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, hash de
  l'enveloppe `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`,
  `upstream_evidence_hash=null`, `not_published`. Tous les contrôles étaient vrais.
- QA navigateur sur `http://127.0.0.1:8504/` : cinq sections ouvertes, options
  de scénario `Normal baseline`, `Regional outbreak`, `Reporting error`, seuils
  et avertissement `NO PATIENT DATA` visibles, zéro erreur console après
  redémarrage. Captures gardées hors dépôt dans
  `C:\Users\Chahd\AppData\Local\Temp\opencode\monitus-integration-qa`.
- La preuve historique Sprint 02 est restée isolée ; elle n'a pas été attachée
  à l'évaluation `2024-03-18`.

### 4) Erreurs rencontrées et corrigées
- Deux échecs d'assertion pendant les premiers tests ciblés : l'état
  `missing` n'est pas un état renvoyé par le fournisseur, et les champs nuls ne
  sont pas copiés. Les tests ont été corrigés pour refléter le contrat.
- Le QA navigateur a montré `Provider read failed: TypeError` : le fournisseur
  par défaut était attaché avec une signature qui attendait `(assessment,
  scenario)` alors que le dashboard transmet un `EvidenceQuery`. La méthode
  `lookup_query` a été ajoutée et le test de démarrage renforcé.
- Le premier serveur Streamlit a été arrêté par la limite de 120 secondes de
  l'outil ; les erreurs de santé vues à ce moment-là venaient de cet arrêt. Le
  serveur a été relancé avec une limite plus longue et la vérification a été
  refaite sans erreur console.

### 5) Limites et état de sécurité
- Aucun message HCS, écriture Hedera, portefeuille, clé privée, commande de
  publication, contrat déployé, PR ni modification de `master` ou des branches
  source n'a eu lieu.
- Incertitude restante : la ratification conjointe du contrat et toute
  publication réelle demandent une autorisation séparée. Les tests navigateur
  utilisent uniquement des scénarios synthétiques et ne prouvent aucune
  vérification blockchain de l'évaluation de référence.

### 6) Publication de la branche d'intégration
- Commit d'intégration final : `403c497563fa25a46d4399603b290c5bf1c32a03`,
  arbre `80233a901cd7f6cbf8c33d5c6c5f474b072d4e85`. La branche contient les
  deux fusions `--no-ff` puis l'adaptateur, le contrat harmonisé et les tests.
- Push normal effectué uniquement vers `integration/monitus-release` avec suivi
  `origin/integration/monitus-release`. HEAD distant vérifié :
  `403c497563fa25a46d4399603b290c5bf1c32a03`, identique au HEAD local.
- GitHub a affiché une suggestion de PR, mais aucune PR n'a été créée. Aucun
  force-push, aucun changement de `master`, de `feature/command-center`, de
  `feature/hedera-hcs` ni de la branche fédérée exclue.

## Étape 17 : Step 3.4 micro-step 1 - Modèle LogReg NumPy compatible FedAvg (2026-10-27)

- Date : 2026-10-27
- Étape n°17

- Création de `ai_service/fl_model.py` (modèle `BinaryLogisticRegression` en NumPy pur)
- Création de `tests/test_fl_model.py` (15 tests focalisés)
- Mise à jour de `LEARNED.md` (ceci)
- Aucun fichier existant du Step 3.3 modifié (`ai_service/ml_detector.py`, artifacts, `reports/ml_evaluation.json`)
- Aucun ajout de partitionnement/client/serveur/FedAvg/CLI

Préparer un socle minimal et agrégable pour la simulation fédérée. Un objet `sklearn.LogisticRegression` déjà ajusté n'est pas directement moyennable de façon triviale ; il faut des paramètres explicites (`coef_`, `intercept_`) pour un FedAvg pondéré plus tard.

- **Modèle linéaire explicite** : entrée 18 dimensions, vecteur de poids et biais distincts. Paramètres accessibles via `get_params()`/`set_params()` avec copies et vérification des formes.
- **Sigmoïde stable** : clipping de `z` dans `[-500,500]` avant `exp` pour éviter débordements.
- **Entropie croisée binaire stable** : clipping des probabilités avec epsilon avant log.
- **Descente de gradient** : `fit(X,y)` met à jour les paramètres actuels par itérations documentées (`learning_rate`, `max_iter`). Support `class_weight='balanced'` (pondération par classe). Pour FedAvg, un client doit appeler `set_params(global_params)` avant chaque round local.
- **Prédictions** : `predict_proba` / `predict` avec seuil configurable.
- **Validations** : entrées vides, valeurs non-finies, labels invalides (seulement 0/1), dimensions incompatibles avec 18 features.

- **Paramètres agrégables** : séparer modèle et paramètres numériques pour permettre une moyenne pondérée.
- **Stabilité numérique** : clipping/logits extrêmes pour sigmoïde et BCE.
- **Déterminisme** : initialisation avec `random_state` pour reproductibilité.



**Tests focalisés `tests.test_fl_model`** : **15/15 OK** (`Ran 15 tests in 0.059s`)
- Couverture : initialisation, stabilité sigmoïde, formes `predict_proba/predict` (1D/2D), apprentissage (baisse de loss), déterminisme, copies dans `get/set_params` + vérification formes, validations (vides/non-finis/labels/dimensions), stabilité numérique, BCE stable.

**Suite complète** : **153/153 OK** (`Ran 153 tests in 3.479s`) - inclut les 15 nouveaux tests.

**Ce qui reste non vérifié** : partitionnement par hôpital, clients/serveur, agrégation FedAvg pondérée, CLI, comparaison baseline vs fédéré, stratégie de transformation sans scaler global sur données privées.

Micro-step 2 : partitionnement, clients, serveur, FedAvg pondéré selon le plan approuvé, avec avertissement explicite "Ordinary FedAvg provides no formal privacy guarantee, secure aggregation, or differential privacy".

**Limites connues** :
- Uniquement le modèle (pas de logique fédérée)
- `fit()` démarre depuis les paramètres actuels (nécessite `set_params(global_params)` avant chaque round local pour FedAvg)
- Pas de transformation fixe partagée encore définie (sera abordée séparément selon ajustements)
- Confidentiel/simulation uniquement, aucune garantie formelle de confidentialité


## Étape 18 : Step 3.4 micro-step 2 - Partitionnement par hôpital pour simulation fédérée (2026-10-27)

- Étape n°18

- Création de `ai_service/fl_utils.py` (partitionnement déterministe par hôpital)
- Création de `tests/test_fl_partitioning.py` (12 tests focalisés)
- Aucun fichier Step 3.3 modifié (ml_detector, models, rapport ml_evaluation)
- Aucun client/serveur/agrégation/CLI/baseline centralisé implémenté

Créer une couche de partitionnement testable pour simuler un apprentissage fédéré à travers trois hôpitaux fictifs (Tunis, Sousse, Sfax), sans mélanger les données brutes entre hôpitaux ni entre simulations.

- **Isolation par hôpital** : chaque partition contient uniquement les données de son `hospital_id`. Pas de fusion de données brutes entre hôpitaux dans ce module.
- **Réutilisation Step 3.3** : mêmes 18 features causales via `ai_service.ml_features.build_causal_features`, même fenêtre de 21 observations (réchauffement), mêmes sémantiques de labels.
- **Séparation stricte par simulation** : split train/val/test par simulations entières avec graines/seeds disjoints. Historiques réinitialisés par simulation/hôpital, pas de fuite temporelle ou entre simulations.
- **Provenance** : métadonnées `sim_id`, `sim_seed`, `hospital_id`, `date`, `scenario`, `split`, `is_reporting_error` pour auditabilité.
- **Labels** : `reporting_error` traité comme négatif (0) comme dans Step 3.3.
- **Pas de scaler global sur données privées** : aucun ajustement de scaler sur données agrégées hospitalières. Constantes fixes documentées (`FIXED_TRANSFORMATION_CONSTANTS`) sans ajustement sur test.
- **Validation** : dimensions features (18), valeurs finies, alignement X/y/meta, identifiants manquants/dupliqués, partitions vides justifiées.

- **Partitionnement fédéré simulé** : chaque client garde ses propres données localement.
- **Auditabilité** : métadonnées de provenance essentielles pour détecter les fuites.
- **Pas de pooling** : séparation claire entre "partitionnement local" et "benchmark centralisé" (ce dernier serait dans un contexte séparé si ajouté plus tard).



**Tests focalisés `tests.test_fl_partitioning`** : **12/12 OK** (`Ran 12 tests in 2.057s`)
- Isolation simulations, disjonction splits, isolation par hôpital, alignement features (18), provenance, labels reporting_error négatifs, déterminisme, alignement échantillons, warmup 21 obs, validation entrées.

**Suite complète** : **165/165 OK** (`Ran 165 tests in 5.163s`) - 12 nouveaux tests ajoutés.

**Comptes par partition (réels)** :
- Train: HOSP_TUN 560 (56 pos/504 neg), HOSP_SOU 560 (56 pos/504 neg), HOSP_SFX 560 (0 pos/560 neg). Sims: 1001-1008
- Val: HOSP_TUN 350 (14/336), HOSP_SOU 350 (14/336), HOSP_SFX 350 (0/350). Sims: 2001-2005
- Test: HOSP_TUN 420 (28/392), HOSP_SOU 420 (28/392), HOSP_SFX 420 (0/420). Sims: 3001-3006

**Ce qui reste non vérifié** : clients/serveur fédérés, agrégation FedAvg, CLI d'entraînement, baseline centralisé, normalisation partagée.

Micro-step 3 (si approuvé) : clients/serveur, agrégation pondérée par nombre d'échantillons, sans échange de données brutes.

- **Simulation uniquement** : aucun garantie formelle de confidentialité (pas de secure aggregation, pas de differential privacy)
- Pas de scaler global ajusté sur données privées (transformation fixe documentée si nécessaire plus tard)
- Pas d'accès central aux données brutes hospitalières dans ce module


## Étape 19 : Step 3.4 micro-step 3 - Clients fédérés locaux (2026-10-27)

- Étape n°19

- Création de `ai_service/fl_client.py` (`LocalFederatedClient`)
- Création de `tests/test_fl_client.py` (13 tests focalisés)
- Aucun serveur d'agrégation, baseline centralisé, CLI, intégration dashboard/API
- Aucun fichier Step 3.3 modifié

Ajouter des clients locaux simulés, chacun lié à un hôpital et à sa partition isolée, capables de s'entraîner à partir de paramètres globaux sans exposer de données brutes.

- **Propriétaire unique** : chaque client possède exactement une partition (`HOSP_TUN`, `HOSP_SOU`, `HOSP_SFX`).
- **Round local** : `train_round(global_params)` appelle obligatoirement `set_params(global_params)` avant `fit()`, pour partir des mêmes paramètres globaux à chaque round.
- **Entraînement local uniquement** : utilise uniquement ses propres `X_local`, `y_local` copiés. Aucune fusion de données.
- **Mise à jour restreinte** : retourne `{hospital_id, coef (copie), intercept (copie), n_samples, num_samples}`. Aucun `X`, `y`, `meta`, historique de features.
- **Copies & isolation** : paramètres retournés copiés, états mutables non partagés entre clients, accès inter-hôpitaux impossible.
- **Pas de class_weight='balanced'** : tous clients utilisent `class_weight=None`. Sfax n'a que des négatifs (0 positifs) dans les partitions utilisées ; équilibrage indépendant serait incohérent.
- **Client tout-négatif** : Sfax géré sans erreur, entraînement fini, paramètres restitués finis.
- **Taux d'apprentissage/itérations identiques** : mêmes hyperparamètres pour tous les clients dans cette expérience initiale.

- **Initialisation round** : séparation claire "recevoir paramètres globaux" vs "entraîner localement".
- **Minimisation de fuite** : n'échanger que des paramètres agrégables, pas des échantillons.
- **Gestion client dégénéré** : cas sans positifs doit rester numériquement stable.



**Tests focalisés `tests.test_fl_client`** : **13/13 OK** (`Ran 13 tests in 0.755s`)
- 3 identités hôpital distinctes, liaisons partitions correctes, initialisation depuis mêmes paramètres globaux, isolation entre états clients, pas de données brutes dans update, copies non-mutables, comptes corrects, Sfax tout-négatif OK, déterminisme, validations formes/inputs, pas d'accès inter-hôpitaux, mises à jour finies.

**Suite complète** : **178/178 OK** (`Ran 178 tests in 6.863s`) - 13 nouveaux tests ajoutés.

**Normalisation fixe** : `FIXED_TRANSFORMATION_CONSTANTS` dans `ai_service/fl_utils.py` documente des constantes prédéfinies (`mean/scale` None, `applied: False`). **Aucun** ajustement sur validation/test ni sur données privées agrégées. Aucun scaler global utilisé. Cela correspond aux exigences.

**Ce qui reste non vérifié** : serveur FedAvg, agrégation pondérée, baseline centralisé, boucle complète d'entraînement fédéré.

Micro-step 4 (si approuvé) : serveur d'agrégation FedAvg pondéré par nombre d'échantillons, sans échange de données brutes.

- **Simulation uniquement** : **Ordinary FedAvg ne fournit aucune garantie formelle de confidentialité, secure aggregation ou differential privacy**. Échanger uniquement des paramètres peut encore fuiter de l'information.
- Pas d'agrégation encore implémentée
- Pas de transformation appliquée (constantes fixes non utilisées)
- Pas d'équilibrage de classes (intentionnel pour Sfax sans positifs)


## Étape 20 : Step 3.4 micro-step 4 - Serveur d'agrégation FedAvg (2026-10-27)

- Étape n°20

- Création de `ai_service/fl_server.py` (`FederatedAggregator`)
- Création de `tests/test_fl_server.py` (13 tests focalisés)
- Mise à jour de `ai_service/fl_client.py` : unification champ update vers `n_samples` uniquement (suppression `num_samples` redondant), tests clients mis à jour
- Aucun multi-round orchestration, baseline centralisé, réseau/blockchain/secure aggregation/DP, dashboard/API

Ajouter un agrégateur FedAvg déterministe acceptant uniquement des mises à jour locales (paramètres + compte), sans exposer de données brutes.

- **Agrégation pondérée** : $coef_{global} = \sum_k \frac{n_k}{\sum_j n_j} coef_k$, $intercept_{global} = \sum_k \frac{n_k}{\sum_j n_j} intercept_k$
- **Comptes inégaux** : gère correctement des hôpitaux avec différents nombres d'échantillons
- **Entrées restreintes** : seuls `hospital_id`, `coef`, `intercept`, `n_samples` acceptés. Rejette `X`, `y`, `meta`, historiques, etc.
- **Validations** : collections vides, IDs dupliqués, comptes négatifs/zéro totaux, NaN/Inf, formes/dimensions incompatibles, mises à jour malformées
- **Sécurité des copies** : jamais de mutation des updates clients, retourne des tableaux copiés indépendants
- **Auditabilité** : identités hôpitaux et comptes conservés, pas de données patients

- **FedAvg pondéré** : poids = taille de partition locale
- **Agrégation stricte** : interface minimale réduit surface de fuite
- **Ordre indépendant** : agrégation commutative



**Tests focalisés `tests.test_fl_server`** : **13/13 OK**
- Agrégation pondérée basique, comptes inégaux, agrégation intercept, indépendance ordre, IDs dupliqués rejetés, collections vides, comptes invalides/zéro, NaN/Inf, dimensions incompatibles, rejet données brutes, pas de mutation, déterminisme, calcul manuel sur 3 hôpitaux

**Tests clients mis à jour** : toujours OK avec champ unique `n_samples`

**Suite complète** : **191/191 OK** (+13 nouveaux tests)

**Ce qui reste non vérifié** : orchestration multi-rounds, baseline centralisé, intégration bout-en-bout

Micro-step 5 (si approuvé) : orchestration multi-rounds (clients démarrent chaque round depuis globaux identiques, agrégation, itérations)

- **Simulation uniquement** : **Ordinary FedAvg ne fournit aucune garantie formelle de confidentialité, secure aggregation ou differential privacy**. Les mises à jour de modèle peuvent encore fuir de l'information sur les données locales.
- Agrégateur seul, pas d'orchestration
- Pas de mécanismes de confidentialité supplémentaires


## Étape 21 : Step 3.4 micro-step 5 - Orchestration multi-rounds FedAvg + baseline centralisé (2026-10-27)

- Étape n°21

- Création de `scripts/train_federated_sim.py` (orchestration multi-rounds + baseline centralisé)
- Création de `tests/test_fl_training.py` (9 tests focalisés)
- Correction serveur : `n_samples` doit être > 0 (chaque client), ajout test régression
- Mise à jour `ai_service/fl_client.py` unification champ unique `n_samples`
- Mise à jour tests clients/serveur
- Aucun fichier Step 3.3/API/dashboard/modifié

Orchestrer des rounds FedAvg avec réinitialisation globale identique à chaque round, et fournir un baseline centralisé dans un chemin explicitement séparé.

- **FedAvg multi-rounds** : initialisation globale identique, chaque client reçoit mêmes paramètres globaux, s'entraîne localement, agrégation pondérée, nouveau global pour round suivant.
- **Réinitialisation par round** : tous clients partent des mêmes paramètres globaux à chaque round (vérifié).
- **Baseline centralisé** : utilise même `BinaryLogisticRegression` NumPy, mêmes features/conventions, données agrégées **uniquement** dans `run_centralized_baseline()` (chemin offline benchmark explicitement étiqueté). Jamais dans API serveur/client.
- **Hyperparams/seuils** : sélection sur train/val uniquement, test non utilisé
- **Pas de promesse d'amélioration** : comparaison uniquement, aucun revendication automatique
- **Pas de garantie** : échanges de paramètres peuvent fuir de l'information

- **Orchestration fédérée** : boucle serveur/clients avec agrégation
- **Séparation claire** : pooling centralisé restreint au benchmark uniquement



### 8) Tests effectués, résultats réels
**Tests focalisés training** : 9/9 OK
**Tests serveur/clients mis à jour** : OK
**Suite complète** : **200/200 OK**

Vérifié: propagation multi-rounds, reset global par round, déterminisme, isolation splits, baseline avec données équivalentes, configurations malformées, stabilité numérique, pas de transfert données brutes.

Micro-step 6 (si approuvé) : évaluation finale sur test held-out uniquement, rapport comparatif sans ajuster hyperparams sur test.

- **Simulation uniquement** - aucune garantie formelle confidentialité/secure aggregation/differential privacy
- Orchestration basique
- Pas de rapport test final dans ce micro-step
- Baseline centralisé avec pooling uniquement dans chemin benchmark


## Étape 22 : Step 3.4 micro-step 6 - Évaluation finale fédéré vs centralisé (2026-10-27)

- Étape n°22

- Création de `scripts/eval_federated.py` (évaluation finale held-out test)
- Création de `reports/fl_simulation.json` (résultats réels reproductibles)
- Tests existants: 200/200 OK, aucun test supprimé
- Serveur corrigé: `n_samples > 0` par client (micro-step 4 fix), clients unifiés à `n_samples` unique

Évaluer fédéré vs centralisé sur test held-out une seule fois, avec hyperparams choisis sur train/val uniquement.

- **Orchestration**: 10 rounds FedAvg, 20 itérations locales, lr 0.01, même params globaux chaque round, agrégation pondérée
- **Baseline centralisé**: même `BinaryLogisticRegression` NumPy, mêmes features 18, pooling **uniquement** dans chemin benchmark explicite
- **Test once**: évaluation held-out test après configuration figée
- **Métriques**: précision/rappel/F1/matrice confusion par global et par hôpital
- **Analyse reporting_error**: pics isolés évalués séparément

### 5) Résultats réels (held-out test)
**Fédéré global**: TP=3, TN=1194, FP=10, FN=53, P=0.231, R=0.054, F1=0.087, acc=0.950, n=1260
**Centralisé global**: TP=3, TN=1192, FP=12, FN=53, P=0.200, R=0.054, F1=0.085, acc=0.948, n=1260

Apprentissage modeste (faible rappel) - comportement attendu avec modèle linéaire simple, peu de rounds/itérations. Fédéré légèrement meilleur que centralisé ici mais **aucune promesse** d'amélioration.

### 6) Limites et avertissements
- **Confidentialité**: ORDINARY FEDAVG HAS NO FORMAL PRIVACY GUARANTEE, NO SECURE AGGREGATION, NO DIFFERENTIAL PRIVACY
- **Données**: simulation synthétique uniquement
- **Déséquilibre**: BCE non pondéré, Sfax tout-négatif en entraînement local
- **Normalisation**: aucune transformation appliquée (pas de scaler ajusté)
- **Fenêtres corrélées**, petit nombre de simulations

### 7) Vérification
- Suite complète: 200/200 OK
- CSV restaurés (uniquement fins de ligne)
- Step 3.3 intact, API/dashboard inchangés


## Étape 23 : Corrections post-review PR #2 (2026-10-27)

- Étape n°23

### 2) Ce que nous avons fait
Corrections demandées par le reviewer indépendant sur feature/federated-simulation (a6a7f00).

### 3) Défauts corrigés
- **Client**: renforcement de la cohérence hospital_id/metadata, rejet split non-train, validation stricte shapes (X (n,18), y 1D)
- **Serveur**: schéma exact (hospital_id, coef, intercept, n_samples), rejet clés inconnues (dont patient_records)
- **Modèle**: rejet labels colonne (n,1), validation shapes stricte
- **Tests**: ajout tests régression pour les cas ci-dessus, checks gradient finis, reset paramètres entre rounds
- **Nettoyage**: espaces finaux supprimés dans fichiers FL/tests/scripts

### 4) Intégrité évaluation
- Hyperparams actuels fixés (non sélectionnés exhaustivement) - remarque documentée
- Test held-out non réévalué/tuné
- Résultats historiques conservés (recall 3/56, F1~0.087) - non prêts pour clinique/production
- Pas de garantie confidentialité (FedAvg seul, pas secure aggregation/dp)

### 5) Vérification
- Tests focalisés FL + suite complète: 200/200 OK
- git diff --check propre
- Step 3.3/API/dashboard inchangés


## Étape 24 : Corrections post-review PR #2 + sélection train/val + évaluation seeds vierges (2026-10-27)

- Étape n°24

### 2) Corrections défauts confirmés
- Client: cohérence hospital_id/métadonnées, rejet split non-train, formes strictes (X 2D, y 1D), partition vide refusée (comportement cohérent avec serveur), copies uniquement.
- Serveur: schéma exact (hospital_id, coef, intercept, n_samples), rejet clés inconnues (dont patient_records).
- Modèle: rejet labels colonne (n,1), validation formes stricte.
- Tests régression ajoutés et **collectés** (correction: les ajouts précédents étaient hors classe; maintenant dedans). Checks gradient fini, reset paramètres entre rounds, isolation/comptage/agrégation/déterminisme.
- Espaces finaux nettoyés dans fichiers FL/tests/scripts.

### 3) Intégrité évaluation (train/val uniquement, pas de test)
- Investigation magnitudes train: feature `robust_zscore` (index 9) std ~6e6 (MAD≈0) → effondrement sans transformation.
- Grid recherche sur train/validation uniquement (clip {None,10,5,3}, lr {0.01,0.1,0.5}, local_iter {20,100}, rounds {5,10,20}), sélection par F1 validation à seuil choisi sur validation. Config figée dans `reports/fl_frozen_config.json`, `selected_on_test: false`.
- Transform fixe sans ajustement (winsorisation) appliqué explicitement orchestration; non utilisé pour scaler agrégé.

### 4) Nouvelle évaluation held-out à seeds vierges
- Seeds vierges choisis AVANT évaluation par règle fixe: train 4xxx/val 5xxx/test 6xxx, disjoints 1xxx/2xxx/3xxx; disjointes des seeds test v1 (3001-3006). Disparition post-review documentée.
- `reports/fl_simulation_v1` conservé inchangé (historique). Nouveau `reports/fl_simulation_v2.json`.
- Fédéré v2 (test fresh): TP=52, TN=1204, FP=0, FN=4, P=1.000, R=0.929, F1=0.963, n=1260
- Centralisé v2 (test fresh): TP=53, TN=1198, FP=6, FN=3, P=0.898, R=0.946, F1=0.922, n=1260
- Analyse reporting_error/pics isolés et faux positifs scénario normal enregistrés. Convergence/gradients/prob distributions/per-class métriques documentés.

### 5) Limites et avertissements
- Simulation uniquement, pas de validité clinique, pas de garantie confidentialité (FedAvg ordinaire, pas secure aggregation, pas DP).
- Faible nombre de simulations, fenêtres chevauchantes/corrélées, modèle linéaire simple, Sfax tout-négatif, pas de pondération classes.
- Amélioration v2 due majoritairement à correction échelle feature; résultats ne généralisent pas.

### 6) Vérification
- Tests: 227/227 OK (incluant tests schéma rapport/isolation/counts/déterminisme/guard)
- git diff --check propre; CSV uniquement fins de ligne restaurés


## Étape 25 : Corrections ciblées post-review PR #2 (2026-10-28)

- Date : 2026-10-28
- Étape n°25

### 2) Corrections
- **Client**: métadonnées obligatoires, non-null, exactement len(X), chaque entrée dict avec hospital_id correspondant et split=train, rejet None/[]/trop court/trop long/invalide/non cohérent.
- **Isolation train/val**: `partition_hospital_data` supporte `splits` (interdiction explicite test), `scripts/diagnose_federated_trainval.py` utilise `splits=["train","val"]` uniquement. Test de régression anti-génération test.
- **Scripts entraînement**: `run_federated_training`/`run_centralized_baseline` routent via `apply_fixed_feature_transform`, utilisent config gelée si disponible, `use_validation_for_selection` retiré/déprécié sans effet trompeur, chemins compatibles.
- **Gradient**: vérification non-finie gradients/mises à jour, test un pas `fit()` vs différences finies (lr/signe/normalisation), cohérence perte.
- **Tests significatifs**: remplacement `assertTrue(True)`, vérification params globaux entrants par round, comparaison client réutilisé/frais, valeurs features/labels vs extracteur Step 3.3, warmup 21 observations, fuites inter-histoires, isolation validation.

### 3) Vérification
- Tests complets: **239/239 OK**
- `git diff --check`: **0**
- v1 `reports/fl_simulation.json` inchangé, v2/config/frozen/diagnostics préservés


## 30 novembre 2026 - CHAHD-05B : inclusion fédérée et préparation finale de la version

Objectif : inclure l'implémentation fédérée comme module expérimental isolé dans une branche candidate distincte, préparer la documentation finale et vérifier l'intégrité sans toucher à la branche validée.

### 1) Sécurité et bases
- Après `fetch origin`, les bases restaient exactes : intégration `95458b267e1a41d9c882e683bc4e3e8c32030001`, master `4a4aca0f254f1a60b2251f97cf59afdcc2f725b8`, CHAHD `832d02b3ddd5dd9fb53b89b81130a8cafe7738b1`, FIRAS `3509703b9b4ea0d80d5fab1a022247ce93a71460`, fédéré `1087ac477b84626d15cbc98a771adbe15e05c443`.
- Aucune branche n'avait avancé. Le chemin `C:\Users\Chahd\MONITUS-final-candidate` était libre.
- Une nouvelle worktree et la branche `integration/monitus-final-candidate` ont été créées depuis le commit d'intégration validé. Les worktrees source et publication n'ont pas été modifiés.

### 2) Fusion contrôlée
- Fusion ordinaire `--no-ff` du commit fédéré épinglé dans la branche candidate.
- Seul conflit : `LEARNED.md`. La résolution a conservé toutes les lignes non vides uniques des deux parents : 546 lignes uniques côté intégration, 328 côté fédéré, 766 dans le résultat, 0 ligne unique manquante.
- Commit de fusion créé : `c9f3d24cf7ec6a78c1af1a255229b1dde7cf71c4`, avec les deux parents `95458b267e1a41d9c882e683bc4e3e8c32030001` et `1087ac477b84626d15cbc98a771adbe15e05c443`.
- Aucun changement détecté dans les détecteurs, seuils, CSV synthétiques, modèles,adaptateur de preuve, canonicalisation, tableau de bord ni contrat Hedera par rapport au commit validé.

### 3) Erreur de vérification corrigée
- Les scripts fédérés n'implémentent pas `--help`. Une sonde `--help` les a donc exécutés et a réécrit quatre rapports suivis : `fl_frozen_config.json`, `fl_simulation.json`, `fl_simulation_v2.json` et `fl_trainval_diagnostics.json`.
- Les quatre fichiers ont été restaurés depuis le commit de fusion avec `git restore --source=HEAD`. Le statut était propre avant la rédaction de la documentation. Aucune modification de rapport n'est incluse dans le commit final.

### 4) Documentation préparée
- `README.md` remplacé par un README complet et ancré dans les fichiers réels : logo `assets/branding/monitus_logo_transparent.png`, architecture, scénarios, workflow Hedera, module fédéré, démarrage PowerShell Python 3.12.10, commandes de test, limites et avertissements.
- `docs/FEDERATED_SIMULATION.md` créé : trois hôpitaux synthétiques, 18 caractéristiques, fenêtre de 21 observations, régression logistique NumPy, FedAvg pondéré, isolations train/validation/test, commandes, chemins de rapports et métriques lues dans les rapports suivis.
- `docs/DEMO_RUNBOOK.md` créé : installation, démarrage sans identifiants, échauffement Plotly, trois scénarios, enquête du 18 mars 2024, Evidence & Audit, coordination humaine, démonstration fédérée séparée, vérification Mirror future et repli hors ligne.
- `docs/HEDERA_HCS_INTEGRATION.md` : les chemins absolus d'autres machines ont été remplacés par des commandes depuis la racine du dépôt. Les résultats historiques n'ont pas été changés.
- Aucun LICENSE, COPYING ou NOTICE n'existe. Aucune licence n'a été inventée ; la décision reste à prendre par les propriétaires du projet.

### 5) Validation réelle
- Python du projet : 3.12.10. Toutes les commandes documentées et tous les chemins documentés ont été vérifiés depuis la candidate.
- `prepare` Hedera en mode sec : `status=not_published`, `published=false`, `mode=dry_run`. Aucun réseau, identifiant ou écriture de store.
- Porte de hachage canonique dans deux processus neufs : PID 18924 et 18324, tous les contrôles vrais. Incident `INC-62910CA8065DE496CA113941`, assessment `417925330aced3810ee5c7772e954dabd3da02b90138a506436e6160f35c50ac`, payload `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, enveloppe `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`, `upstream_evidence_hash=null`, `not_published`.
- Tests fédérés : 101 tests, `OK`, en 56,116 s.
- Suite combinée : 436 tests découvertes, `OK (skipped=1)` en 71,167 s. Le skip est le test réel Hedera opt-in.
- Ces résultats viennent de la branche candidate finale, pas d'une publication sur la branche intégrée.

### 6) QA navigateur
- Le port 8504 était occupé par un processus antérieur. La candidate a donc été lancée sur le port libre 8510 avec l'URL `http://127.0.0.1:8510/`.
- Les cinq sections du tableau de bord ont été ouvertes et vérifiées. Les trois scénarios ont été sélectionnés dans l'interface. Aucune erreur console n'a été observée.
- En Evidence & Audit, la date `2024-03-18` donne la requête exacte avec l'incident et le payload attendus, et le message indique explicitement qu'aucune preuve correspondante n'est publiée.
- Une première attente automatisée sur un texte trop précis du scénario `Reporting error` n'a pas abouti ; une vérification directe a confirmé la sélection `Selected Reporting error` et les `Data-quality notes`.
- Captures hors dépôt : `01-overview-regional-outbreak.png`, `02-evidence-audit-2024-03-18.png` et `03-response-coordination.png` dans `C:\Users\Chahd\AppData\Local\Temp\opencode\monitus-chahd05b-qa\screenshots`.

### 7) Limites et décisions
- Le module fédéré reste isolé et opt-in : aucun import depuis le tableau de bord, aucune training automatique, aucun paramètre fédéré dans l'évaluation canonique.
- Aucune garantie formelle de confidentialité, secure aggregation ni differential privacy. Pas de déploiement réel ni de validation clinique.
- La publication Hedera et la ratification du contrat restent des décisions séparées, coordonnées par FIRAS.
- Aucune écriture Hedera, publication, clé, portefeuille, signature, fusion dans master, modification de la branche validée, PR GitHub ni historique réécrit n'a eu lieu pendant cette tâche.
- Incertitude : les décisions de licence et d'attribution des actifs ne sont pas encore arrêtées ; le README ne revendique aucun propriétaire ni licence.

## 30 novembre 2026 - CHAHD-06A : découverte de la preuve portable et préparation finale

### 1) Portée et sûreté
- Branche de départ : `integration/monitus-final-candidate` à `cf47d42cdb3f1bb13f0b2f7784c4d9bee8604b4c`, arbre de travail propre. Les branches protégées et les branches sources sont restées inchangées après `fetch origin`.
- La branche FIRAS `handoff/firas-final-delivery` n'existe ni localement ni sur `origin` au moment de la vérification. Elle n'a pas été fusionnée.
- La branche FIRAS gelée `3509703b9b4ea0d80d5fab1a022247ce93a71460` n'a pas été modifiée. Aucun exporteur FIRAS n'a été réécrit.

### 2) Cause réelle du problème
- `ensure_default_evidence_provider()` construit `ReadOnlyHederaEvidenceProvider()` sans `proof_path`. Le service partagé appelait alors `load_public_proof(self.proof_path)` avec `None`, ce qui sélectionnait uniquement `docs/evidence/hedera-testnet-proof.json`, la preuve historique v1 de Sprint 02.
- Le fichier attendu `docs/evidence/hedera-command-center-proof.json` n'était donc jamais consulté.
- Un second défaut a été découvert par les tests : le service partagé renvoie `PublicEvidenceRecord`, qui expose `to_dict()`, tandis que l'adaptateur ne gérait que `to_public_dict()` ou `dict(record)`. Une preuve réellement trouvée aurait donc été transformée en état `unavailable`.

### 3) Correction minimale appliquée
- `hedera_hcs/portable.py` : ajout de `COMMAND_CENTER_PROOF_PATH`, ancrage des chemins relatifs à la racine du dépôt, et fonction `candidate_proof_paths()` qui renvoie un ordre déterministe : preuve Command Center v2 puis preuve historique v1.
- `hedera_hcs/service.py` : `get_matching_evidence()` essaie chaque source de manière indépendante et ne renvoie un enregistrement que si la requête exacte à quatre champs correspond.
- `demo/evidence_adapter.py` : conversion compatible de `to_public_dict()`, puis `to_dict()`, puis `dict(record)`.
- `tests/test_hedera_proof_discovery.py` : 18 tests synthétiques avec fichiers temporaires et mocks. Aucune fausse preuve n'a été écrite sous le nom réel `hedera-command-center-proof.json`.

### 4) Frontière de confiance
- Une preuve Command Center correctement structurée, même avec des hachages internes cohérents, reste `pending` avec `verification_provenance=unverified_import` tant qu'une vérification publique indépendante n'a pas été réalisée.
- La preuve historique v1 conserve sa provenance `captured_historical` et reste isolée par sa requête exacte.
- La présence du fichier à un chemin attendu ne suffit pas à le promouvoir en `verified`. Aucune logique de canonicalisation ni de publication n'a été modifiée.
- Compatibilité attendue de l'exporteur FIRAS : écrire un document au format existant `monitus.hedera.testnet.proof.v1`, avec charge canonique v2 exacte, réseau `testnet`, métadonnées publiques complètes et aucun champ secret. La correction CHAHD ne fabrique pas ces métadonnées.

### 5) Validation réelle
- Nouveaux tests : 18 tests, `OK` en 0,415 s.
- Suite complète : 454 tests découvertes, `OK (skipped=1)` en 120,380 s. Le skip est le test Hedera réel opt-in. Les chemins d'écriture blockchain ont été désactivés.
- Porte canonique dans deux processus neufs : PID 2088 et 7312, tous les contrôles vrais. Incident `INC-62910CA8065DE496CA113941`, assessment `417925330aced3810ee5c7772e954dabd3da02b90138a506436e6160f35c50ac`, payload `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, enveloppe `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`, `upstream_evidence_hash=null`, `not_published`.
- QA navigateur sur le port libre 8512, URL `http://127.0.0.1:8512/` : cinq sections opérationnelles, trois scénarios sélectionnés, requête exacte du `2024-03-18` confirmée, bouton `Refresh evidence lookup` sans preuve sans échec d'application, zéro erreur console. Le premier serveur de QA a été arrêté par le délai de 120 s du shell ; un second serveur avec une durée plus longue a permis de refaire la vérification proprement.
- Captures hors dépôt : `01-overview-regional-outbreak.png`, `02-evidence-audit-2024-03-18.png` et `03-response-coordination.png` dans `C:\Users\Chahd\AppData\Local\Temp\opencode\monitus-chahd06a-qa\screenshots`.

### 6) Limites et décisions restantes
- Aucune publication Hedera, écriture blockchain, transaction, topic, clé, portefeuille, signature, fusion dans master, PR, modification de branche protégée ni force-push n'a eu lieu.
- Le dépôt reste public et sans `LICENSE`, `COPYING` ou `NOTICE`. Aucune licence ni attribution n'a été inventée.
- La branche candidate reste locale tant que l'autorisation explicite des propriétaires de publier le code et les actifs n'est pas confirmée.
- Incertitude : la future preuve FIRAS devra être publiée puis vérifiée de façon publique et indépendante avant tout affichage `verified` ; ce travail n'a pas été fait ici.

## 30 novembre 2026 - CHAHD-07 : investigation explicable, comparaison des scénarios et parcours connecté

### 1) Portée et sûreté
- Branche de travail : `integration/monitus-final-candidate`, fichier modifié `demo/dashboard.py` et nouveau fichier `tests/test_demo_investigation.py`. Aucun autre fichier applicatif n'a été changé.
- `hedera_hcs/portable.py`, `hedera_hcs/service.py`, `hedera_hcs/query.py`, `ai_service/*` et `demo/evidence_adapter.py` n'ont pas été modifiés.
- Aucune écriture Hedera, transaction, clé, portefeuille, signature, publication, fusion master, PR ni force-push n'a eu lieu.

### 2) Ce qui a été ajouté dans le tableau de bord
- **Investigation explicable dans Incident Center** : `incident_investigation()` joint une évaluation réelle aux sorties déjà produites par les détecteurs. La table affiche, par hôpital, les cas observés, la médiane de référence, le MAD, le score robuste, le seuil `> 3.5`, le dépassement et le rôle « Contributing / Not contributing ». Exemple réel du `2024-03-18` : Tunis 35 cas, médiane 16,0, MAD 1,0, score 12,82 ; Sousse 33 cas, médiane 17,0, MAD 1,0, score 10,79 ; Sfax 16 cas, médiane 15,0, MAD 1,0, score 0,67 et non contributeur.
- **Corroboration et persistance** : le panneau affiche `2 of 2 required site(s) · quorum met` et `2 regional-signal day(s) in the trailing 3-day window (from 2024-03-16): 2024-03-17, 2024-03-18`, avec la règle `≥ 2 · met`. Les contrôles répétés ne sont plus fusionnés : `no_duplicates × 2, persistence_check`.
- **Comparaison des trois scénarios** : `scenario_comparison()` calcule les cartes depuis le pipeline réel, pas depuis des libellés codés en dur. Résultats observés : normal `0/0/0/0/0` (site-jours, jours régionaux, review, unconfirmed, isolated) ; erreur de reporting `1/0/0/0/1` avec exemple `2024-02-28 (Tunis)` ; épidémie régionale `19/9/8/1/1` avec exemple `2024-03-18 (Sousse, Tunis)`. Les unités sont explicitement séparées : un site-jour signalé n'est pas un jour régional.
- **Contexte partagé** : `mu_selected_date` est commun à Incident Center, Evidence & Audit et Response Coordination. `default_inspection_date()` choisit la première date « review required », sinon une anomalie isolée, sinon un signal non confirmé. `resolve_selected_date()` ne garde une sélection que si elle existe encore. Au changement de scénario, `mu_last_scenario` remet la date à zéro pour éviter tout contexte périmé.
- **Navigation connectée** : boutons `Continue to Evidence & Audit`, `Continue to Response Coordination`, puis `Back to Evidence & Audit`. La navigation passe par une file `mu_requested_section` / `mu_requested_date` appliquée avant la création des widgets, car Streamlit interdit d'écrire une clé de widget déjà créée.
- **Identité canonique** : Evidence & Audit et Response Coordination utilisent `build_evidence_query()` sur l'évaluation sélectionnée. Aucun second algorithme d'identifiant, aucune date ni aucun identifiant d'incident codé en dur dans `demo/dashboard.py` (vérifié par recherche).

### 3) Affichage honnête et résilience
- Quand une valeur n'existe pas, la table affiche `n/a` au lieu d'inventer un score, une médiane ou un seuil.
- Quand aucune preuve exacte n'existe, la section Evidence & Audit affiche « No exact provider record for this assessment » et maintient l'évaluation `not_published`.
- Une panne du fournisseur produit un état `unavailable` explicite ; aucun horodatage, hash ou statut de vérification n'est fabriqué.
- L'investigation et la coordination restent consultables même sans preuve. La coordination affiche toujours la date, le statut, les hôpitaux de soutien et l'identifiant d'incident sélectionnés.

### 4) Documentation et expérience jury
- `docs/DEMO_RUNBOOK.md` a été enrichi : séquence jury de 4 à 5 minutes avec tableau de chronométrage, commande de démarrage, choix d'un port libre vérifié, échauffement Plotly, navigation entre sections, sorties attendues du `2024-03-18`, chemin de preuve en ligne, repli hors ligne, dépannage, points de discussion et divulgations obligatoires.
- Le runbook rappelle que la date `2024-03-18` est la valeur par défaut dérivée des évaluations, pas une fixture codée en dur.

### 5) Validation réelle
- Tests ciblés : `python -m unittest tests.test_demo_investigation -v` → 19 tests, `OK`.
- Suite complète sécurisée avec `MONITUS_RUN_REAL_HEDERA_TEST=0` et `MONITUS_ALLOW_HCS_WRITE=0` : `Ran 473 tests in 56.719s`, `OK (skipped=1)`. Le skip est le test Hedera réel opt-in.
- Porte canonique dans deux processus neufs : PID 11476 et 10840, tous les contrôles vrais. Assessment `417925330aced3810ee5c7772e954dabd3da02b90138a506436e6160f35c50ac`, incident `INC-62910CA8065DE496CA113941`, payload `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, enveloppe `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`, `upstream_evidence_hash=null`, `not_published`.
- QA navigateur sur le port libre 8513, URL `http://127.0.0.1:8513/` : les cinq sections fonctionnent, les trois scénarios ont été sélectionnés, les explications hôpital par hôpital et la comparaison s'affichent, la navigation `2024-03-18` propage le même incident, le changement de scénario réinitialise bien la date, les états sans preuve et sans alerte restent lisibles, aucune erreur console, aucun débordement horizontal (`scrollWidth == clientWidth`).
- Captures hors dépôt : deux captures PNG exportées dans `C:\Users\Chahd\.cache\opencode\browser-exports\...`, jamais dans le dépôt.

### 6) Erreurs et incertitudes
- Aucune erreur applicative rencontrée. Un script de QA navigateur a d'abord échoué avec `SyntaxError: Identifier 'o' has already been declared` parce qu'il redéclarait une constante dans le même contexte de page ; le script a été réécrit en fonction immédiatement invoquée et la QA a repris sans erreur. Ce problème concernait l'outil de QA, pas le tableau de bord.
- Incertitude : la preuve FIRAS/genuine `docs/evidence/hedera-command-center-proof.json` reste absente ; aucun affichage `verified` ne peut donc être produit. Les problèmes d'exporteur FIRAS sont documentés pour FIRAS, non corrigés ici.
- La branche candidate reste locale et non poussée tant que l'autorisation explicite de publication n'est pas confirmée. Le dépôt reste sans `LICENSE`, `COPYING` ou `NOTICE`.

## 2026-11-30 — FIRAS-05B final : exporteur de preuve portable, démo jury read-only, publication GitHub

### 1) Contexte et périmètre
- Travail effectué sur la branche dédiée `handoff/firas-final-delivery`, créée depuis la base d'intégration publiée approuvée `95458b267e1a41d9c882e683bc4e3e8c32030001` (worktree durable `/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/firas-final-delivery`).
- Aucune publication HCS, aucun nouveau topic, aucun wallet, aucun contrat, aucun mainnet, aucune modification de `master`, `feature/hedera-hcs`, `feature/command-center`, `integration/monitus-release`, `integration/monitus-final-candidate`, du dashboard CHAHD, de la canonicalisation, des détecteurs ni des données de référence.
- La preuve historique `docs/evidence/hedera-testnet-proof.json` est restée inchangée (SHA-256 `34910c1377a4290c5ff9c00f9293eac6492f084f48190a680e3bfcb72b74ad23`).

### 2) Implémentation
- `hedera_hcs/proof_export.py` : ajout de `ProofExportError`, `build_portable_proof_document(...)` et `export_portable_proof(...)`. L'export sélectionne un enregistrement exact par `incident_id + payload_hash`, refuse les enregistrements non vérifiés/simulés/pending/submitted/mismatch/failed, vérifie l'identité, les hashs payload/envelope, le réseau/topic approuvés, les métadonnées Hedera complètes, puis exige une vérification Mirror Node read-only (`lookup_transaction`, corrélation timestamp/message, `verify`). L'export écrit un JSON sanitizé compatible `monitus.hedera.testnet.proof.v1` avec écriture atomique, refus d'écrasement d'une preuve vérifiée, et validation post-écriture via `load_public_proof`.
- `scripts/hedera_export_proof.py` : CLI `export` read-only (aucune signature/crédential requise). Arguments principaux : `--store`, `--incident-id`, `--payload-hash`, `--assessment-date`, `--scenario`, `--output`, `--topic-id`, `--network`, `--allow-overwrite`.
- `scripts/hedera_jury_demo.py` : démo jury read-only. Charge une preuve portable, recalcule hash payload/envelope, fait `reverify_public_proof`, récupère les bytes HCS par corrélation timestamp, compare les bytes, affiche métadonnées publiques, puis exécute un tamper contrôlé sur une copie en mémoire (un seul champ ancré). Aucune écriture blockchain, aucune modification du fichier de preuve.

### 3) Compatibilité et limites
- Le format exporté réutilise le loader portable existant (`hedera_hcs/portable.py`) sans le modifier. Un fichier externe chargé sans confiance capturée reste `pending/unverified_import` jusqu'à revérification live explicite ; l'export ne fabrique pas cette authentification dashboard.
- `hedera_hcs/portable.py`, `hedera_hcs/service.py`, `demo/evidence_adapter.py` n'ont pas été modifiés pour éviter tout conflit avec CHAHD-06A. La découverte automatique du proof command-center reste un point d'intégration CHAHD/candidat.
- Le RLock de `EvidenceStore` coordonne des threads dans un même processus Python ; ce n'est pas un verrou inter-processus/distribué. Un seul processus publisher désigné reste requis.

### 4) Validation réelle
- Reproduction des 4 valeurs de référence (assessment fixture) : snapshot `417925330aced3810ee5c7772e954dabd3da02b90138a506436e6160f35c50ac`, incident `INC-62910CA8065DE496CA113941`, payload `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, envelope `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`.
- Démo jury historique live (read-only, Mirror Node) : `status=verified`, `verified=true`, `provenance=live_reverification`, tx `0.0.10621505@1795960683.205219030`, topic `0.0.11662667`, seq `1`, consensus `1795960689.289430104`, bytes récupérés égaux à l'envelope attendu. Tamper contrôlé : champ `signal_status` `REGIONAL_SIGNAL_REQUIRES_REVIEW` -> `NORMAL`, hash original `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611` (MATCH), hash modifié `d589d48af951f3e95a7f6871b7cf36a496eee5b5d2fd0b55abdca7fe01bbfd27` (MISMATCH), 0 transaction blockchain supplémentaire, preuve originale inchangée.
- Tests ciblés export/jury : `11 tests, OK`.
- Régression Hedera : `Ran 174 tests in 0.417s, OK (skipped=1)`.
- Régression complète : `Ran 346 tests in 3.447s, OK (skipped=1)`.
- Aucune erreur rencontrée lors des tests finaux. Erreurs corrigées pendant le développement des tests : mauvais appel de signature `canonical_incident` dans le helper de test, attribut `NormalizedAssessment.payload` inexistant (utiliser `canonical`), usage `EvidenceStore.append` inexistant (utiliser `upsert`), import `FORBIDDEN_SECRET_KEYS` inexistant (utiliser `SECRET_KEY_PATTERN`), construction de records invalides rejetée par `EvidenceRecord` (tests ajustés pour accepter le rejet modèle/export).

### 5) Sécurité et publication
- Scan avant commit : pas de secrets, pas de `.env`, pas de stores privés, pas de données patient, pas d'artéfact de preuve fabriqué. CSV synthétiques régénérés par les tests restaurés.
- L'état de publication assessment-spécifique reste `NOT PUBLISHED — NO AUTHORIZATION`.

## 2026-11-30 — CHAHD-08 : intégration finale et authentification de la preuve

- Le merge `4b2e565` réunit exactement la base CHAHD `3d48bed` et le livrable FIRAS `d02ff22`. Le journal CHAHD a été conservé. Les accents de l'entrée FIRAS avaient été altérés pendant la résolution du conflit sous PowerShell ; l'entrée exacte a été reprise depuis les octets Git, sans supprimer d'entrée.
- L'exporteur utilise le Mirror Node public de testnet par défaut. Il vérifie la transaction et les octets du message par horodatage et séquence. Le nouveau JSON décrit le contrôle réellement exécuté, sans déclarer une récupération de reçu ou un nouveau processus fictifs. Le chargeur accepte aussi le format historique. Un fichier de preuve valide existant est protégé et les tests d'export écrivent uniquement dans des répertoires temporaires.
- Une preuve portable externe cohérente reste `pending/unverified_import` à l'ouverture. Le bouton **Verify with Hedera Mirror Node (read-only)** n'est proposé que pour la preuve v2 qui correspond exactement à la date, au scénario, à l'incident et au hachage affichés. Le résultat reste en mémoire pour la session et pour la même transaction, le même topic, la même séquence et le même horodatage. Le rafraîchissement de la recherche reste local. Un conflit confirmé remplace une réussite antérieure et un contrôle ultérieur non concluant ne masque pas ce conflit.
- Avec `MONITUS_RUN_REAL_HEDERA_TEST=0` et `MONITUS_ALLOW_HCS_WRITE=0` : 129 tests ciblés réussis ; régression Hedera : 194 tests, 193 réussis et 1 ignoré ; régression complète : 486 tests, 485 réussis et 1 ignoré. Le test Streamlit avec réponses simulées a observé l'enchaînement attente → vérifiée → conflit, avec zéro appel supplémentaire lors des rafraîchissements.
- Deux processus frais (8196 et 6184) ont confirmé les valeurs : évaluation `417925330aced3810ee5c7772e954dabd3da02b90138a506436e6160f35c50ac` ; incident `INC-62910CA8065DE496CA113941` ; payload `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617` ; enveloppe `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`. Hachage amont `null`, état `not_published`.
- Démo jury historique en lecture seule : vérification publique réussie à `19:43:19Z`, topic `0.0.11662667`, séquence `1`, octets exacts confirmés. Hachage original `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611` : `MATCH`. Modification de `signal_status` en `NORMAL` uniquement en mémoire : `d589d48af951f3e95a7f6871b7cf36a496eee5b5d2fd0b55abdca7fe01bbfd27`, `MISMATCH`. Zéro transaction supplémentaire. Preuve historique Windows inchangée : 4 588 octets, SHA-256 `74fbe7204331beb8968186f52e08a666e3ef76fa5183d0c1b05603eff896cabb`.
- Navigateur local : cinq sections visibles, comparaison des trois scénarios, preuve absente indiquée honnêtement pour le 18 mars, contexte transmis à la coordination humaine simulée, aucune erreur de console et aucun débordement horizontal observé sur l'aperçu. La vérification de la preuve cible a été testée avec des réponses simulées ; aucun véritable fichier de preuve Command Center n'existe.
- Pendant la reprise, le Python système n'avait pas `pandas` ; les vérifications ont repris avec l'environnement virtuel existant. Les premiers scripts temporaires ont aussi révélé une mauvaise méthode de conversion publique et une réponse simulée incomplète ; les contrôles finaux ont réussi.
- Recommandation : ratification technique conjointe du contrat proposé, séparée d'une éventuelle autorisation HCS unique. La livraison GitHub concerne uniquement la branche candidate et ses fichiers versionnés. Aucun accès aux clés, aucune écriture blockchain, aucune modification des branches protégées, aucune PR et aucune attribution de licence.

## 2026-11-30 — FIRAS-06 : publication HCS contrôlée, vérification indépendante, preuve portable et livraison GitHub

### 1) Contexte et autorisation
- Session exécutée sur `handoff/firas-final-proof` (worktree `/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/firas-final-proof`) depuis le commit exact approuvé `067ac0be495856e34ca6265a4151c4aa99155955` (`integration/monitus-final-candidate`).
- Ratification conjointe du contrat `docs/HEDERA_EVIDENCE_CONTRACT.md` et autorisation explicite reçues dans la conversation pour **au plus un** message HCS assessment-spécifique, avec paramètres exacts : testnet, opérateur `0.0.10621505`, topic existant `0.0.11662667`, incident `INC-62910CA8065DE496CA113941`, payload `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, envelope `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`.
- Aucune autre écriture blockchain autorisée. Aucun nouveau topic, wallet, contrat, mainnet, donnée patient, secret exposé, retry aveugle, ni modification de canonicalisation/détection/datasets/dashboard/branches protégées.

### 2) Contrôles immédiats avant publication
- HEAD/remote/clean confirmés sur `067ac0be495856e34ca6265a4151c4aa99155955`. Les 4 valeurs de référence reproduites (snapshot `417925330aced3810ee5c7772e954dabd3da02b90138a506436e6160f35c50ac`, incident/payload/envelope ci-dessus).
- Dry-run guard : `mode=dry_run`, `published=false`, `status=not_published`, `guard=expected_hashes_match`.
- SDK validé : `/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs/.venv/bin/python` (Python 3.13.7), `hiero-sdk-python 0.3.0`, parsing ECDSA OK, clé publique dérivée compatible avec compte/topic (`029d298e91d833266473f55c3be669ccbbc50cb4f37a5206b6fd67ea6546119fb9`).
- Compte `0.0.10621505` existant (999.41120246 HBAR), topic `0.0.11662667` existant/non supprimé/submit key compatible. Aucun publisher actif détecté.
- Inspection Mirror Node complète (HTTP 200, 1 page, seq `[1]` historique uniquement) : classification A, 0 match cible. Store durable cible absent avant publication ; aucun tentative locale non résolue.

### 3) Publication contrôlée (une seule opération)
- Commande exécutée une fois : `scripts/hedera_command_center_publication.py --store /home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs/data/hedera/evidence-command-center.json publish --allow-testnet-publish`.
- Résultat réel : tx `0.0.10621505@1796070315.251350641`, Mirror tx `0.0.10621505-1796070315-251350641`, topic `0.0.11662667`, seq `2`, consensus `1796070323.221649126`, résultat autoritatif `SUCCESS` / `CONSENSUSSUBMITMESSAGE`.
- Submitted/retrieved envelope SHA-256 identiques : `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`. Payload vérifié : `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`.

### 4) Vérification indépendante et preuve portable
- Vérification read-only (`scripts/hedera_hcs_demo.py ... verify`) : `verification_status=verified`, `verification_provenance=live_reverification`, corrélation transaction/message confirmée, bytes récupérés égaux à l'envelope attendu.
- Export après vérification : `docs/evidence/hedera-command-center-proof.json` (schema `monitus.hedera.testnet.proof.v1`), SHA-256 `391eae8008ea3fd5cae0e5c31582c993125d30b32f65c8a9261785f567f35a01`. Aucun écrasement de preuve vérifiée. Revue sécurité : aucun secret, aucun chemin privé inutile, aucune donnée patient.
- Re-vérification fresh-process sans credentials : `scripts/hedera_jury_demo.py --proof docs/evidence/hedera-command-center-proof.json` => `live_verification verified=true`, `provenance=live_reverification`, transaction lookup SUCCESS, bytes match.

### 5) Démo tamper (copie jetable, 0 écriture blockchain)
- Champ modifié : `explanation` (ajout suffixe `[SYNTHETIC JURY TAMPER DEMO - NOT PUBLISHED]` en mémoire uniquement).
- Original/anchored hash : `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617` => `MATCH`.
- Modified hash : `a4b1737adf001a8e83491a14b57747488df4ceab999a2608dbfec936dfdf151f` => `MISMATCH`.
- Preuve originale inchangée, 0 transaction blockchain supplémentaire.

### 6) Tests, préservation et livraison
- Tests ciblés export/discovery : 31 OK. Régression Hedera : 194 tests, 193 réussis, 0 échec, 0 erreur, 1 skip intentionnel. Régression complète : 486 tests, 485 réussis, 0 échec, 0 erreur, 1 skip intentionnel.
- Preuve historique préservée byte-for-byte : `docs/evidence/hedera-testnet-proof.json` SHA-256 `34910c1377a4290c5ff9c00f9293eac6492f084f48190a680e3bfcb72b74ad23`.
- Fichiers livrés sur `handoff/firas-final-proof` : preuve command-center, rapport factuel de publication, et mise à jour LEARNED. Aucune modification de code applicatif, canonicalisation, détection, datasets, dashboard, ou branches protégées.
- Aucune erreur rencontrée pendant la publication contrôlée, la vérification indépendante, l'export, la démo tamper et les régressions finales.

## 2026-11-30 — CHAHD-09 : identité visuelle claire et sombre

- Travail isolé dans `C:\Users\Chahd\MONITUS-dual-theme`, branche `feature/monitus-dual-theme`, depuis `067ac0be495856e34ca6265a4151c4aa99155955`. La branche candidate de publication est restée à ce commit, localement et sur GitHub.
- `demo/theme.py` définit les couleurs approuvées ; `demo/theme.css` applique les mêmes rôles aux composants et contrôles. Les graphiques Plotly utilisent ces couleurs sans modifier leurs données. Streamlit 1.49 garde les en-têtes de grille saphir communs ; les cellules suivent le thème via `Styler`. Le symbole officiel est inchangé, avec un mot-symbole d'affichage adapté au contraste.
- Le sélecteur **Appearance** démarre en sombre et conserve le choix dans la session. Les tests ont vérifié la date, le scénario, l'hôpital, la requête de preuve et les cases de simulation lors d'un changement de thème ; aucune vérification Mirror Node n'a été lancée. En l'absence d'un résultat exact, l'écran indique la limite de la vue locale sans conclure sur la publication globale.
- Tests ciblés : 57 réussis. Suite complète finale : 485 tests découverts, 484 réussis, 1 saut volontaire du test réel testnet ; aucun échec ni erreur. Les premières vérifications ont demandé de corriger l'import de `mock`, la sélection de l'hôpital dans le test et l'attente du redimensionnement de Plotly dans le navigateur. La double atténuation des légendes a été retirée pour améliorer le contraste.
- Les deux processus frais `9272` et `11372` ont confirmé : évaluation `417925330aced3810ee5c7772e954dabd3da02b90138a506436e6160f35c50ac`, incident `INC-62910CA8065DE496CA113941`, payload `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, enveloppe `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`, hachage amont `null`.
- QA Edge : cinq sections dans les deux thèmes, trois scénarios, navigation avec contexte partagé, aucun débordement à 1 440 ou 760 px et aucune erreur console lors du parcours. Dix PNG de 1 440 × 1 620 sont stockés hors Git. L'image de référence séparée n'était pas visible dans la session ; les palettes écrites et le symbole officiel ont servi de référence.
- La preuve historique conserve son SHA-256 `74fbe7204331beb8968186f52e08a666e3ef76fa5183d0c1b05603eff896cabb`. Aucun fichier FIRAS, aucune donnée de référence et aucun code de détection, de preuve ou d'apprentissage fédéré n'ont été modifiés. Aucune écriture blockchain. Le dernier accord de poussée visait seulement la branche candidate ; cette livraison reste sur la branche de design locale.

## 2026-11-30 — CHAHD-10 : livraison finale et gel

- Base `067ac0b`. Les merges `9d3f3b0` (preuve FIRAS `09a83d2`) puis `6491559` (thèmes CHAHD `ace0091`) préservent les deux commits et les deux ajouts au journal, repris octet pour octet. Le propriétaire a autorisé la poussée du thème, du candidat validé et de `master` après validation ; le thème distant a été vérifié à `ace0091`.
- La preuve de la séquence 2 a le SHA-256 `391eae8008ea3fd5cae0e5c31582c993125d30b32f65c8a9261785f567f35a01` dans Git et dans le dossier candidat. Les trois versions de la preuve historique ont le même blob `1ff73f46dd98457ae027a95a3367da5e384f01ab` (4 486 octets LF, SHA-256 `34910c1377a4290c5ff9c00f9293eac6492f084f48190a680e3bfcb72b74ad23`). Le checkout Windows a les mêmes octets plus les 102 CR du CRLF, soit 4 588 octets et `74fbe7204331beb8968186f52e08a666e3ef76fa5183d0c1b05603eff896cabb`. Aucun fichier de preuve n'a été réécrit.
- Deux processus indépendants (`4208`, `3272`) ont confirmé les quatre valeurs immuables du 18 mars, les neuf champs, `HOSP_SOU` et `HOSP_TUN`, les deux occurrences de `no_duplicates` et le hachage amont `null`. Le statut du fichier de préparation ne décrit pas le registre public.
- Vérification jury publique sans clé : transaction `0.0.10621505@1796070315.251350641`, topic `0.0.11662667`, séquence `2`, consensus `1796070323.221649126`, résultat `SUCCESS` et octets conformes. L'original donne `MATCH` ; l'ajout du marqueur à `explanation` seulement en mémoire donne `MISMATCH`, hash `a4b1737adf001a8e83491a14b57747488df4ceab999a2608dbfec936dfdf151f`.
- Dans le navigateur, la preuve commence `pending/unverified_import`. Le clic de vérification a fait trois GET publics et produit `verified/live_reverification` à `2026-11-30T21:07:16Z`. Les deux thèmes, le rafraîchissement local et le parcours vers la coordination ont gardé le bon contexte sans requête de plus. Les autres scénarios restent isolés. Huit captures ont été enregistrées hors Git ; aucune erreur console ni débordement aux largeurs vérifiées de 760 et 1 440 px.
- Le passage de 486 à 485 venait de quatre anciens tests visuels remplacés par trois nouveaux, sans doublon ni problème de découverte. Une vérification utile du logo transparent et des contrôles a été rétablie. Les deux erreurs reproduites venaient d'assertions `None` après l'arrivée de la preuve : les tests séparent maintenant l'absence et une copie publique importée en attente. Les gardes interdisent réseau implicite, signature et écriture. Les premiers essais navigateur ont été ajustés pour l'attente initiale et la lecture des cellules de la grille rendue en canvas.
- Résultats sûrs : 209 tests ciblés réussis ; suite générale de 486 tests, 485 réussis, zéro échec ou erreur, un saut volontaire du test d'écriture testnet. Le contrat conjointement ratifié, les commandes Windows et le repli hors ligne sont documentés. Aucun accès aux clés, aucune transaction blockchain supplémentaire, aucun changement de logique IA, de seuil, de données ou de fédération.
