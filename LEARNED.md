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

---

## 2026-11-29 — Sprint HEDERA HCS 03 : contrat de preuve exact et portabilité

### 1) Date et numéro d'étape
- Date : 2026-11-29
- Étape : Sprint HCS 03, après la preuve testnet réelle du Sprint 02.

### 2) Ce que nous avons fait et quels fichiers ont changé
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

### 3) Pourquoi nous devions le faire
La preuve Sprint 02 était réelle mais isolée. Il fallait la rendre consultable par un futur consommateur sans inventer d'identité, sans exposer de clé, sans dépendre du store local ignoré et sans attacher un ancien incident synthétique à une évaluation différente du Command Center.

### 4) Comment ça fonctionne, expliqué simplement
- Une date seule ne suffit pas : deux scénarios peuvent exister le même jour. La requête contient donc toujours la date, le scénario choisi explicitement, l'identifiant d'incident et le hash exact de la version canonique.
- Quand l'évaluation ne possède pas d'identifiant, `derive_incident_id` mélange seulement les données anonymisées et ancrées : scénario, date, statut, hôpitaux triés et éventuel digest amont. Le résultat est stable après redémarrage ; ce n'est jamais un UUID aléatoire.
- `monitus.incident.v1` et le hachage canonique n'ont pas changé. Une seule implémentation (`hedera_hcs.canonical`) calcule les octets et empreintes.
- Le public reçoit un objet `monitus.evidence-record.v1` précis. Les sept champs historiques sont conservés. Les champs internes restent locaux. Il n'existe pas de second champ `state`.
- Les états persistés sont `pending`, `simulated`, `submitted`, `verified`, `mismatch` et `failed`. Les libellés `missing` et `unavailable` appartiennent seulement à l'interface et ne sont jamais enregistrés comme statut.
- Un enregistrement réel prime sur une simulation plus récente ; toutes les versions restent consultables et un `mismatch` postérieur reste visible.
- `get_matching_evidence` ne écrit rien, ne charge pas de credentials, ne fait pas de requête réseau et ne retombe jamais sur une correspondance plus faible. Si aucun store local n'est utilisable, la preuve publique validée sert uniquement en cas d'égalité exacte des quatre champs.
- Exemple utile :
  ```python
  from hedera_hcs import build_evidence_query, HCSEvidenceService

  query = build_evidence_query(assessment, scenario="regional_outbreak")
  record = HCSEvidenceService().get_matching_evidence(query)
  ```

### 5) Nouveaux concepts appris
- Une requête par date est ambiguë : le scénario fait partie de l'identité logique, même quand l'évaluation du Command Center ne le porte pas.
- Une preuve capturée et une re-vérification réseau en direct sont deux affirmations différentes. La preuve publique n'invente pas `verified_at` ; elle n'a qu'une date de capture.
- Il faut séparer l'enregistrement interne complet de l'objet public exact consommé par un tableau de bord.
- Un store local corrompu ou obsolète ne doit jamais être réparé silencieusement par une simple lecture.
- `HashScan` n'a pas fourni d'URL vérifiée ; `explorer_url` reste donc `null`, seules les URLs Mirror Node vérifiées sont exposées.

### 6) Erreurs rencontrées et causes réelles
- **Erreur 1** : le validateur de preuve refusait initialement `writes_executed=false`. Cause réelle : test booléen inversé. Correction : refuser uniquement `true`.
- **Erreur 2** : la validation d'URL refusait l'URL Mirror avec `?timestamp=...`. Cause réelle : interdiction trop large des paramètres de requête. Correction : conserver l'hôte HTTPS autorisé et interdire seulement credentials et fragments.
- **Erreur 3** : la lecture manuelle a échoué à cause de l'ancien store ignoré `data/hedera/evidence.json`, non conforme au contrat actuel. Cause réelle : données de test anciennes, pas la preuve publique. Correction : attraper l'erreur du store en lecture seule, jamais l'écraser, puis utiliser la preuve validée uniquement sur correspondance exacte.
- **Erreur 4** : un test de concurrence supposait que les deux soumissions retournent un enregistrement. Cause réelle : la protection anti-doublon lève correctement `DuplicateSubmissionError` pour la seconde. Correction : le test accepte maintenant un enregistrement et une erreur attendue.
- **Erreur 5** : suite complète intermédiaire dans le `.venv` du projet : `Ran 235 tests`, `FAILED (errors=1, skipped=1)`. Cause réelle : `mock.patch("hiero_sdk_python.Client", create=True)` essaie d'importer un module absent de cet environnement. Correction : patcher `sys.modules` avec `None` ; aucune dépendance installée.
- **Erreur 6** : la suite complète a modifié les fins de ligne de trois CSV synthétiques. Cause réelle : écriture de fichiers par des tests existants. Correction : restauration via `git checkout --` et vérification que le contenu était identique.

### 7) Comment nous les avons corrigées et pourquoi
- Chaque correction a été ajoutée avec un test de non-régression dans `tests/test_hedera_sprint03.py`.
- La preuve publique est validée avant toute utilisation : hash canonique, enveloppe, octets soumis/reçus, correspondance transaction/topic/timestamp et absence de champs secrets.
- La lecture exacte ne modifie aucun état ; l'import dans un store reste une opération explicite et protégée contre le remplacement d'une preuve réelle.

### 8) Résultats réels des commandes et tests exécutés
- Module Sprint 03 avec le `.venv` du worktree : `Ran 41 tests`, `OK` — 41 réussis, 0 échec, 0 erreur, 0 ignoré.
- Module Sprint 03 avec le `.venv` du projet : `Ran 41 tests`, `OK` — 41 réussis, 0 échec, 0 erreur, 0 ignoré.
- Suite Hedera combinée avec le `.venv` du worktree : `Ran 106 tests`, `OK (skipped=1)` — 105 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Suite complète avec le `.venv` du projet : `Ran 244 tests`, `OK (skipped=1)` — 243 réussis, 0 échec, 0 erreur, 1 ignoré.
- Les anciens comptes corrects restent : Sprint 02 Hedera `65 découverts, 64 réussis, 1 ignoré` ; suite complète Sprint 02 `203 découverts, 202 réussis, 1 ignoré`. Aucun test ignoré n'est compté comme réussi.
- Preuve publique lue sans `.env` ni store ignoré : `verification_status=verified`, `explorer_url=null`, `verified_at=null`, URL Mirror de transaction exposée.
- Évaluation réelle `2024-03-18` du scénario `regional_outbreak` : identifiant dérivé `INC-A0F33A2EA29DDEE2167FE988`, payload hash `4ec508725a452768c05a42a52a305141ac05c2e81f4a5a25bf04433edc90277a`, aucune correspondance avec la preuve historique.

### 9) Incertitude et état réel
- Aucune nouvelle écriture Hedera : aucun topic, message HCS, contrat, mainnet, previewnet, portefeuille ou déploiement.
- Aucune PR créée ou fusionnée, aucun force-push, aucune modification du dashboard ni des branches protégées.
- La ré-vérification Mirror en direct a été implémentée et testée avec des réponses simulées ; elle n'a pas été relancée contre le réseau pendant ce sprint.
- Le contrat partagé reste **PROPOSED** : l'intégration de bout en bout n'est pas terminée tant que l'équipe Command Center n'a pas accepté les changements côté dashboard.
- La preuve historique est un incident synthétique autonome de 2026. Elle n'est pas une preuve d'une évaluation réelle de 2024 et ne doit pas être réinterprétée.

### 10) Ce qu'il reste à faire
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

---

## 2026-11-29 — Sprint HEDERA HCS 04 : couverture v2, identité stable et préparation de publication

### 1) Date et numéro d'étape
- Date : 2026-11-29
- Étape : Sprint HCS 04, après le contrat exact du Sprint 03.

### 2) Ce que nous avons fait et quels fichiers ont changé
- Branche `feature/hedera-hcs` vérifiée avant modification ; elle était synchronisée avec `origin/feature/hedera-hcs` au commit `1b15cfe40f1691d9f2181f19b3ca230197f20fd7`.
- Aucune modification de `master`, `main`, `feature/command-center`, `demo/dashboard.py`, de la PR #2 ni de `docs/evidence/hedera-testnet-proof.json`.
- Réécriture de `hedera_hcs/canonical.py` : un seul point d'hachage canonique pour `monitus.incident.v1` (preuve historique inchangée) et `monitus.incident.v2` (évaluation complète à neuf champs).
- Réécriture de `hedera_hcs/normalize.py` : identité stable, scénario explicite, `assessment_id` optionnel fourni par la source, et retour au adaptateur v1 seulement pour une ancienne évaluation incomplète.
- Mise à jour de `query.py`, `evidence.py`, `portable.py`, `service.py`, `mirror.py` et `__init__.py` pour la requête exacte à quatre champs, les deux extensions publiques compatibles et les six valeurs de provenance.
- Ajout de `hedera_hcs/publication.py`, `scripts/hedera_command_center_publication.py`, `data/synthetic/hedera_command_center_assessment.json` et `docs/evidence/hedera-command-center-golden.json`.
- Ajout de `tests/test_hedera_sprint04.py` (33 tests) et mise à jour de `tests/test_hedera_sprint03.py`.
- Mise à jour de `docs/HEDERA_EVIDENCE_CONTRACT_V1.md` et `docs/HEDERA_HCS_INTEGRATION.md`. Le contrat partagé reste **PROPOSED**.

### 3) Pourquoi nous devions le faire
Le Sprint 03 permettait une lecture exacte mais n'anchrait que trois champs de l'évaluation. Il fallait couvrir les neuf champs réels du Command Center, rendre l'identité stable quand le contenu change, distinguer clairement une preuve capturée d'une re-vérification live, et préparer une publication future sans jamais la déclencher sans autorisation séparée.

### 4) Comment ça fonctionne, expliqué simplement
- `canonical.py` choisit le schéma depuis `schema_version`. Une absence de version signifie v1 pour garder les octets historiques. Une version inconnue est refusée. Il n'y a pas de conversion v2 vers v1 pour une évaluation complète.
- Le payload v2 contient : schéma, identifiant, date, scénario, statut, hôpitaux triés, nombre de sites, explication, dates de preuve, checks réussis/échoués, avertissements et `upstream_evidence_hash` explicite (`null` si absent). Les listes de checks gardent leur ordre ; les hôpitaux sont triés car c'est un ensemble.
- L'identifiant stable vient seulement du contexte immuable : type d'évaluation, scénario explicite, date canonique et `assessment_id` optionnel. Le statut, les hôpitaux, l'explication et le digest amont sont exclus de l'identité mais sont bien ancrés dans le hash. Exemple : `INC-62910CA8065DE496CA113941` pour l'évaluation synthétique `2024-03-18` / `regional_outbreak`.
- `EvidenceQuery` garde exactement quatre champs : date, scénario, identifiant et hash. Il n'existe ni recherche par date seule, ni repli « latest », ni scénario implicite. Une lecture ne charge pas de credentials et ne contacte pas le réseau.
- Les états (`pending`, `submitted`, `verified`, `failed`, `mismatch`, `simulated`) restent séparés de la provenance. Celle-ci indique comment l'affirmation a été obtenue : preuve capturée, re-vérification live, import non vérifié, préparation hors ligne, désaccord autoritaire ou vérification live non concluante.
- Le fichier doré contient les valeurs attendues et reste `not_published`. La commande `prepare` recalcule tout et refuse toute différence. Elle ne crée pas de store, ne lit pas de clé et ne publie rien. Exemple :
  ```bash
  PYTHONPATH="$PWD" .venv/bin/python scripts/hedera_command_center_publication.py prepare
  ```
- La publication réelle nécessite une autorisation distincte et explicite. Un reçu `submitted` n'est pas une vérification indépendante.

### 5) Nouveaux concepts appris
- Une identité logique stable ne doit pas changer quand une preuve est corrigée ; sinon la même évaluation paraît être deux incidents différents.
- Un `assessment_id` est un discriminateur fourni par la source. Le module ne doit jamais inventer d'UUID pour séparer deux évaluations du même jour.
- `upstream_evidence_hash` peut être ancré sans faire partie de l'identité : c'est une donnée mutable capable de changer le hash sans changer l'incident logique.
- La provenance évite de confondre « vérifié autrefois », « vérifié maintenant », « importé », « préparé hors ligne » et « échec temporaire ».
- Un fichier doré avec empreintes attendues permet de détecter toute dérive du format canonique avant une publication autorisée.

### 6) Erreurs rencontrées et causes réelles
- **Erreur 1** : `NameError: name 'scenario' is not defined` dans la construction v2. Cause réelle : variable locale omise. Correction : utiliser explicitement le scénario validé.
- **Erreur 2** : les anciennes évaluations minimales du Sprint 02 échouaient quand on exigeait les neuf champs. Cause réelle : application de v2 à un ancêtre incomplet. Correction : chemin v1 réservé aux évaluations incomplètes, jamais repli depuis une évaluation complète.
- **Erreur 3** : `ImportError: cannot import name 'DEFAULT_PROOF_PATH' from 'hedera_hcs'`. Cause réelle : constante définie dans `hedera_hcs.portable`, pas exportée à la racine. Correction : importer depuis `hedera_hcs.portable`.
- **Erreur 4** : `parse_envelope` manquait dans les imports du nouveau test. Cause réelle : oubli dans la liste d'import. Correction : ajout de l'import.
- **Erreur 5** : un test appelait `canonical_incident` sur un dictionnaire encore au format évaluation. Cause réelle : ce dictionnaire n'avait pas encore été normalisé, donc le dispatch prenait v1 et refusait les champs supplémentaires. Correction : appeler d'abord `incident_from_assessment`.
- **Erreur 6** : une commande de test a utilisé un chemin de worktree dupliqué `/home/firas/2 FIRAS/2 FIRAS/...`. Cause réelle : faute de frappe dans l'appel. Correction : chemin exact `/home/firas/2 FIRAS/ISIMM/Projects/MONITUS/.worktrees/hedera-hcs`.
- **Erreur 7** : la suite complète dans le `.venv` du worktree a affiché 1 échec, `ModuleNotFoundError: No module named 'pandas'`. Cause réelle : cet environnement contient seulement le SDK Hedera. Correction : aucun paquet installé ; suite relancée avec le `.venv` du projet qui possède les dépendances du dashboard.
- Aucune erreur réseau n'a été rencontrée pendant la re-vérification live autorisée en lecture seule.

### 7) Comment nous les avons corrigées et pourquoi
Chaque correction a été couverte par un test de non-régression dans `tests/test_hedera_sprint03.py` ou `tests/test_hedera_sprint04.py`. Les tests vérifient notamment l'ordre exact des champs v2, les hash attendus, l'absence de repli faible, les deux extensions publiques, les six provenances, le refus de publication sans autorisation et la détection d'une falsification du fichier doré.

### 8) Résultats réels des commandes et tests exécutés
- Avant implémentation : suite Hedera combinée `Ran 106 tests`, `OK (skipped=1)` ; suite complète `Ran 244 tests`, `OK (skipped=1)`.
- Module Sprint 04 : `Ran 33 tests`, `OK` — 33 réussis, 0 échec, 0 erreur, 0 ignoré.
- Suite Hedera combinée après changements : `Ran 139 tests`, `OK (skipped=1)` — 138 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Suite complète avec le `.venv` du projet : `Ran 277 tests`, `OK (skipped=1)` — 276 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Dry run réel : `mode="dry_run"`, `published=false`, `status="not_published"`, `guard="expected_hashes_match"`. Aucun fichier `data/hedera/evidence-sprint04.json` n'a été créé.
- Valeurs attendues et observées : identifiant `INC-62910CA8065DE496CA113941`, payload SHA-256 `5ec620d017e42d3f39e7b2e64740ec8dd8b15480b723f4a1d848710476a66617`, envelope SHA-256 `69901a966aceb8746703c51bff47b67671206ef3371db03742fe1b80f757e2bf`.
- Re-vérification live réelle de la preuve historique inchangée : `status="verified"`, `verified=true`, `verified_at="2026-11-29T17:00:41Z"`, topic `0.0.11662667`, séquence `1`, timestamp `1795960689.289430104`, provenance `live_reverification`.
- Preuve historique conservée : payload SHA-256 `814052a9744f80e7ad848d613c476d6a505b24be55c1623dc2c2aff88c312611` et envelope SHA-256 `409ce8a5f1f3f130778aa89db998d4fd900d19c96cd7ba2b88384016aee46d23`.

### 9) Incertitude et état réel
- Aucune nouvelle écriture Hedera : aucun topic, message HCS, contrat, portefeuille, mainnet, previewnet ou déploiement. Aucune clé ni credential n'a été ajoutée aux fichiers suivis.
- Aucune donnée patient réelle n'a été utilisée ; la fixture est entièrement synthétique et non identifiante.
- Aucune PR créée ou fusionnée, aucune modification de branche protégée, aucun force-push et aucune modification du dashboard.
- La preuve Sprint 02 reste un incident synthétique autonome. La re-vérification live confirme cette preuve historique ; elle ne prouve pas qu'une évaluation du Command Center est vérifiée.
- Le contrat partagé reste **PROPOSED**. L'intégration de bout en bout n'est pas déclarée terminée.
- Incertitude restante : la publication v2 réelle n'a pas été exécutée. Elle demande une autorisation explicite, des credentials configurés, une vérification Mirror séparée après publication et l'acceptation du contrat par l'équipe Command Center.

### 10) Ce qu'il reste à faire
- Examiner le diff complet, vérifier l'absence de secrets et de branches protégées modifiées.
- Commiter puis pousser uniquement `feature/hedera-hcs`, sans force-push, PR ni fusion.
- Attendre l'autorisation séparée avant d'exécuter la commande `publish --allow-testnet-publish`.

### 11) Vérification finale relancée avant commit
- Suite Hedera combinée relancée après la documentation : `Ran 139 tests in 0.185s`, `OK (skipped=1)` — 138 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Suite complète relancée avec le `.venv` du projet : `Ran 277 tests in 2.900s`, `OK (skipped=1)` — 276 réussis, 0 échec, 0 erreur, 1 ignoré volontairement.
- Les trois CSV synthétiques modifiés par les tests ont été restaurés avec `git checkout --` ; ils ne font pas partie du changement.
- Aucune erreur rencontrée pendant cette dernière exécution.
