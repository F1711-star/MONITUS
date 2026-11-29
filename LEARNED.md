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

---

## 2026-11-29 — Sprint HEDERA HCS 02 : exécution testnet réelle et preuve vérifiée

### 1) Date et numéro d'étape
- Date : 2026-11-29
- Étape : Sprint HCS 02, après le Sprint 01 implémenté sans écriture réseau.

### 2) Ce que nous avons fait et quels fichiers ont changé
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

### 3) Pourquoi nous devions le faire
Le Sprint 01 prouvait seulement le fonctionnement hors ligne. Il fallait vérifier le SDK réel, préserver un état récupérable si une transaction devenait incertaine, exécuter une seule écriture testnet autorisée avec des données synthétiques, puis fournir une preuve publique indépendamment vérifiable sans exposer la clé ni inventer de résultat.

### 4) Comment ça fonctionne, expliqué simplement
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

### 5) Nouveaux concepts appris
- Une clé privée hexadécimale de 32 octets peut être Ed25519 ou ECDSA. Le parseur générique du SDK a choisi Ed25519 alors que le compte était ECDSA. Il faut indiquer explicitement `HEDERA_PRIVATE_KEY_TYPE=ecdsa`.
- Un reçu Hedera n'est pas une vérification indépendante : il donne le statut de la transaction, mais le Mirror Node doit prouver que les octets exacts sont dans le topic.
- Le format d'identifiant de transaction change entre le SDK (`0.0.10621505@1795960683.205219030`) et le Mirror Node (`0.0.10621505-1795960683-205219030`).
- `BUSY (12)` est un refus temporaire du service Hedera. Une requête Mirror Node en lecture seule peut confirmer le compte sans écriture.
- HashScan peut retourner 404 pour une URL pourtant logique ; la preuve publique ne doit contenir que des URLs réellement vérifiées en HTTP 200.

### 6) Erreurs rencontrées et causes réelles
- **Erreur 1** : `CryptoGetAccountBalanceQuery` a échoué plusieurs fois avec `BUSY (12)`. Cause : service testnet occupé, pas un problème de signature. Correction : repli documenté sur l'API Mirror Node en lecture seule.
- **Erreur 2** : première création de topic avec `INVALID_SIGNATURE (7)`, transaction `0.0.10621505@1795960472.208796501`. Cause réelle : clé ECDSA analysée comme Ed25519 par le parseur générique du SDK. Correction : `HEDERA_PRIVATE_KEY_TYPE=ecdsa` et appel à `from_string_ecdsa`.
- **Erreur 3** : la vérification réelle échouait avec « Retrieved HCS bytes differ from the locally recorded submitted bytes ». Cause réelle : `persistence.py` écrivait le JSON avec `sort_keys=True`, ce qui changeait l'ordre des clés de l'envelope après rechargement. Correction : ne plus trier les clés.
- **Erreur 4** : le callback de transaction créait un enregistrement intermédiaire sans `submitted_bytes_sha256`, puis le service le rejetait comme « unresolved ». Correction : enregistrer l'empreinte des octets en même temps que l'identifiant de transaction.
- **Erreur 5** : la commande `submit` avec le store par défaut a échoué avec « Offline evidence cannot contain submission metadata ». Cause réelle : le store ignoré `data/hedera/evidence.json` contenait encore les preuves fictives du Sprint 01 avec un ancien digest. Correction : utiliser un store séparé `data/hedera/evidence-sprint02.json` et ne pas modifier l'ancien.
- **Erreur 6** : la suite complète dans le `.venv` du worktree a échoué avec `ModuleNotFoundError: No module named 'pandas'`. Cause réelle : cet environnement ne contient volontairement que le SDK Hedera. Aucune dépendance non liée n'a été installée ; la suite a été relancée avec le `.venv` existant du projet, qui contient les dépendances du dashboard.

### 7) Comment nous les avons corrigées et pourquoi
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
