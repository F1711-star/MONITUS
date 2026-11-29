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

### 1) Date et numéro d'étape
- Date : 2026-10-24
- Étape n°15

### 2) Ce que nous avons fait et quels fichiers ont changé
- Création de `ai_service/ewma_detector.py` (bibliothèque standard Python uniquement).
- Création de `tests/test_ewma_detector.py` (16 tests).
- Exécution du CLI EWMA sur les 3 CSV synthétiques.
- Exécution de tous les tests (anciens + nouveaux).
- Mise à jour de `docs/PROJECT_PLAN.md` (uniquement Step 3.1).
- Mise à jour de `LEARNED.md` (ceci).
- Aucun fichier existant de détection, dataset, API ou dashboard modifié.

### 3) Pourquoi nous devions le faire
Notre détecteur actuel utilise médiane + MAD. Pour éviter de dépendre d'une seule méthode, il faut une **deuxième méthode indépendante**. EWMA (Exponentially Weighted Moving Average = moyenne mobile à pondération exponentielle) est une méthode classique de surveillance qui donne plus de poids aux jours récents. Le but de cette étape n'est PAS de dire laquelle est meilleure (ce sera Step 3.2), mais de produire des résultats EWMA propres, séparés et reproductibles.

### 4) Comment ça fonctionne, expliqué simplement
- **Alpha (α)** : facteur de lissage, par défaut `0.2`. Chaque jour, la nouvelle moyenne attendue = `α × valeur_du_jour + (1-α) × ancienne_moyenne`. Avec α=0.2, le jour actuel compte pour 20 % et l'historique pour 80 %.
- **Exemple concret** : si la moyenne attendue est 10 et qu'on observe 20, la moyenne devient `0.2×20 + 0.8×10 = 12`. Le lendemain, on observe 30 : on la compare d'abord à 12 (donc avant mise à jour), puis la moyenne devient `0.2×30 + 0.8×12 = 15.6`.
- **Initialisation** : les 21 premiers jours servent uniquement à calculer la moyenne de départ. Aucune alerte n'est émise avant le 22e jour (21 jours d'historique + 1 jour à noter).
- **Score** : `(cas_observés - attendu) / échelle`. Le score est calculé **avant** de mettre à jour la moyenne : le jour actuel ne peut donc pas influencer sa propre référence (pas de fuite future).
- **Échelle (variabilité)** : au départ, on mesure l'écart absolu moyen autour de la moyenne initiale, puis on le convertit en équivalent écart-type avec le facteur `1.2533`. Ensuite, l'échelle est mise à jour causalement : `nouvelle_échelle_brute = α × |observé - attendu_avant| + (1-α) × ancienne_échelle_brute`.
- **Variabilité nulle ou quasi nulle** : si l'échelle tombe sous `min_scale` (1.0 par défaut), on la bloque à 1.0. Cela évite une division par zéro et un score infini quand tous les comptages sont identiques. Le champ `scale_fallback_used` indique quand ce garde-fou est utilisé.
- **Sens unique** : seules les hausses anormales sont signalées (`score > threshold`, défaut 3.0). Une forte baisse n'est pas une alerte. Le seuil est statistique et **non validé cliniquement**.

### 5) Nouveaux concepts appris
- **EWMA** : moyenne qui oublie progressivement le passé lointain et réagit plus vite aux changements récents.
- **Détecteur challenger** : deuxième méthode indépendante pour comparer plus tard, sans mélanger les scores.
- **Causalité** : utiliser uniquement le passé pour prédire le présent ; ne jamais regarder le futur.
- **Échelle robuste** : estimer la variabilité à partir des écarts absolus, avec un plancher pour les séries plates.
- **Un seul côté** : une surveillance épidémique s'intéresse aux augmentations, pas aux baisses.

### 6) Erreurs rencontrées et causes réelles
- **Erreur 1** : Dans ma première version, l'échelle était déjà convertie en équivalent écart-type puis reconvertie à chaque mise à jour avec `1.2533` (double conversion).
- **Erreur 2** : Imports inutilisés et ligne de test sans effet.

### 7) Comment nous les avons corrigées et pourquoi
- L'échelle reste en unités écart absolu moyen et n'est convertie qu'au moment du score. Mise à jour avec la bonne unité.
- Nettoyage des imports/lignes inutiles.

### 8) Tests effectués, résultats réels, ce qui reste non vérifié
- **CLI EWMA** (seuil 3.0, α=0.2) : normal 0/0/0 ; regional_outbreak Tunis 1 (17/03/2024), Sousse 1 (17/03/2024), Sfax 0 ; reporting_error Tunis 1 (28/02/2024).
- **Tests EWMA** : 16/16 OK. **Tous les tests** : 67/67 OK.
- **Limitation** : EWMA ne signale que le début de la hausse dans regional_outbreak car il s'adapte rapidement (comportement attendu). Comparaison avec médiane/MAD à venir Step 3.2.

### 9) Ce qu'il reste à faire
Step 3.2 : comparer les deux détecteurs sans les modifier. Ne pas installer de paquets, ne pas committer/pousser.

## Étape 16 : Comparaison rigoureuse Median/MAD vs EWMA (Step 3.2) (2026-10-24)

### 1) Date et numéro d'étape
- Date : 2026-10-24
- Étape n°16

### 2) Ce que nous avons fait et quels fichiers ont changé
- Création de `ai_service/detector_benchmark.py` (bibliothèque standard uniquement).
- Création de `tests/test_detector_benchmark.py` (12 tests).
- Création de `reports/` et `reports/detector_benchmark.json`.
- Exécution du benchmark CLI.
- Exécution de tous les tests (anciens + nouveaux).
- Mise à jour de `LEARNED.md` (ceci).
- Aucun fichier de détection existant, données synthétiques, API ou dashboard modifié.

### 3) Pourquoi nous devions le faire
Comparer objectivement les deux détecteurs sans les trafiquer, avec une vérité terrain dérivée directement du générateur (scripts/generate_hospital_data.py), pas avec les prédictions d'un détecteur.

### 4) Comment ça fonctionne, expliqué simplement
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

### 5) Nouveaux concepts appris
- **Matrice de confusion** : voir clairement les erreurs
- **Compromis précision/rappel** : il y a souvent un équilibre
- **Vérité terrain indépendante** : doit venir de la source de construction
- **Warm-up** : exclure pour une évaluation équitable
- **Gérer dénominateur zéro** : mieux vaut dire N/A que donner un faux chiffre

### 6) Erreurs rencontrées et causes réelles
- Erreur de calcul de l'offset du spike → corrigé en reproduisant exactement le code du générateur.
- Division par zéro potentielle → ajout de gestion explicite avec None/N/A.
- Confusion "tout le dataset" vs "14 derniers jours" → corrigé en labelant uniquement les jours de l'événement.

### 7) Comment nous les avons corrigées et pourquoi
Relecture du générateur, reproduction déterministe, gestion explicite des cas indéfinis avec documentation.

### 8) Tests effectués, résultats réels, ce qui reste non vérifié
**Résultats réels** :
- **normal** : tous TN, pas de faux positifs.
- **regional_outbreak** (onset 2024-03-17, 14 jours, TUN/SOU) :
  - Médiane/MAD (fenêtre 21j, seuil 3.5) : TUN TP=9/14 (rappel 0.643), SOU TP=10/14 (rappel 0.714), global précision 1.000, rappel 0.679, F1 0.809. Détecte au jour 0.
  - EWMA (alpha 0.2, seuil 3.0) : seulement 1er jour (TUN/SOU TP=1 chacun), global précision 1.000, rappel 0.071, F1 0.133. S'adapte rapidement à hausse soutenue → rate la suite avec ces paramètres (comportement attendu).
- **reporting_error** (pic unique 2024-02-06 sur TUN) : résultats mitigés, traité comme événement qualité données.
- **Sensibilité seuils** (sans changer défauts) : Médiane/MAD 2.5→21 alarmes, 4.0→18 ; EWMA 2.0→5, 3.0→2.
- **Tests** : `tests.test_detector_benchmark` 12/12 OK. **Tous les tests** : `Ran 79 tests in 3.750s` / **OK**. `reports/detector_benchmark.json` généré.

**Limitations** : uniquement données synthétiques, pas de revendication clinique/réelle, warm-up exclu, détecteurs non optimisés, comparaison sensible aux paramètres/au type d'événement.

### 9) Ce qu'il reste à faire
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
