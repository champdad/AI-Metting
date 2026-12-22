# Synthèse de l’extension AI Meeting Assistant

**Date de vérification** — 20 décembre 2026

## 1. Projet et point de restauration

L’extension a été réalisée dans le projet existant `C:\Users\Dell\Documents\AI-Meeting-Assistant`. L’architecture d’origine est constituée de FastAPI, SQLAlchemy 2, SQLite, React 18, TypeScript, Vite et des modèles bilingues de résumé extractif et de classification des actions et décisions.

Le dossier n’était pas un dépôt Git. Une copie de restauration des sources, des modèles et de la base SQLite a donc été créée avant modification.

```text
C:\Users\Dell\Documents\AI-Meeting-Assistant-restauration-20261220-195338
```

La copie de la base a été réalisée par l’API de sauvegarde SQLite et vérifiée par `PRAGMA integrity_check`. Les fichiers de modèles et d’entraînement correspondent exactement à la copie de restauration (comparaison SHA-256).

Les nouvelles tables ont été créées dans la base actuelle. Le contrôle après migration confirme que les définitions SQL et toutes les lignes des tables historiques sont identiques à celles de la sauvegarde.

| Table historique | Nombre de lignes conservées |
| --- | ---: |
| meetings | 2 |
| transcripts | 2 |
| summaries | 2 |
| participants | 6 |
| decisions | 3 |
| action_items | 6 |

Vérification d’intégrité SQLite réussie, aucune erreur de clé étrangère. Aucun compte d’essai n’a été créé dans la base réelle. Le premier compte inscrit par la propriétaire de l’application récupérera les réunions historiques dans son espace personnel.

## 2. Fichiers créés

| Fichier | Contenu |
| --- | --- |
| `backend/app/collaboration_models.py` | Modèles SQLAlchemy des comptes, équipes, invitations, droits et informations complémentaires des tâches et des audios |
| `backend/app/collaboration.py` | Authentification, profils, invitations, permissions, propositions de responsables, attribution et commentaires |
| `backend/app/audio.py` | Import sécurisé, stockage privé, limites audio, file de transcription, Faster-Whisper, validation et analyse |
| `backend/requirements-audio.txt` | Installation des dépendances historiques et audio |
| `backend/tests/test_collaboration.py` | Tests d’intégration API, permissions, conservation des données, workflow audio et migration |
| `frontend/src/collaboration.tsx` | Connexion, profil professionnel, équipes, invitations et détails de tâches |
| `frontend/src/audio.tsx` | Capture MediaRecorder, contrôle du microphone, import, lecture, suivi et correction de la transcription |
| `frontend/tests/browser_smoke.py` | Test de bout en bout dans Chrome avec microphone simulé |
| `SYNTHESE_EXTENSION.md` | Présent rapport |

Le dossier `private_audio/` est créé au démarrage pour le stockage des fichiers audio privés.

## 3. Fichiers modifiés

| Fichier | Modification |
| --- | --- |
| `backend/app/main.py` | Intégration des routes, sessions, permissions, portée des réunions, partage, filtres et progression des tâches, cycle de vie du worker audio |
| `backend/app/schemas.py` | Identifiant d’équipe facultatif, partage, quatrième statut de tâche |
| `backend/app/store.py` | Enregistrement transactionnel avec association d’équipe, compatibilité du statut d’attente, contrôle de version |
| `frontend/src/main.tsx` | Écran de connexion et nouvelles entrées dans la navigation |
| `frontend/src/api.ts` | Gestion de l’expiration de la session |
| `frontend/src/types.ts` | Types des profils, équipes, invitations, attributions et audios |
| `frontend/src/logic.mjs` | Libellés des quatre statuts de tâche |
| `frontend/src/pages.tsx` | Sélection d’équipe sur les réunions, filtres de tâches, progression, attribution et commentaires |
| `frontend/src/meeting.tsx` | Affichage des propositions, permissions d’édition, partage d’un compte rendu et accès à l’audio |
| `frontend/src/ui.tsx` | Icônes des membres, profils et du microphone |
| `frontend/src/styles.css` | Styles additionnels reprenant les variables de couleur, composants, thème sombre et responsive existants |
| `README.md` | Documentation d’installation, fonctionnalités, pipeline, API, structure des données et tests |
| `.gitignore` | Exclusion du stockage audio privé |
| `meetings.db` | Création additive des neuf nouvelles tables |

Les fichiers générés dans `frontend/dist/` ont été recompilés avec Vite.

## 4. Fonctionnalités ajoutées

- Comptes et sessions avec mots de passe hachés, profil professionnel modifiable, suggestions de métiers et option libre **Autre**, départements libres, compétences et photo.
- Équipes collaboratives, création, modification, archivage, invitations à durée limitée, codes d’acceptation, liste de membres, retrait et attribution de rôles.
- Rôles Administrateur, Manager et Membre propres à chaque équipe, contrôlés par le backend. Une équipe peut avoir plusieurs administrateurs et managers.
- Création d’une réunion personnelle ou d’équipe, partage d’un compte rendu personnel, accès authentifié aux résumés, décisions, documents, tâches et enregistrements.
- Propositions de responsables basées sur les identités explicites et les profils. Les correspondances ambiguës restent « Responsable à confirmer ». Validation, modification ou refus par le manager.
- Gestion des tâches avec identifiant du responsable, titre, description existante, priorité, échéance, date de création, statut, réunion d’origine et commentaires. Filtres et suivi des retards et de la progression.
- Enregistrement dans le navigateur avec demande de microphone, consentement explicite, durée, niveau sonore, pause, reprise, arrêt, lecteur audio et import de WAV, MP3, M4A ou WEBM.
- Transcription locale asynchrone avec états, progression, détection ou choix de langue, segments, horodatages et intervenants corrigibles manuellement.
- Corrections de transcription et validation avant réutilisation du pipeline existant.

Le parcours d’analyse reçoit le texte validé et utilise les modèles existants pour produire résumé, points importants, décisions et tâches. Les actions sont proposées aux membres à partir des données réelles des profils et validées par un manager ou administrateur.

## 5. Technologies

| Domaine | Technologie |
| --- | --- |
| Backend | FastAPI, Pydantic, Uvicorn |
| Base actuelle | SQLite, SQLAlchemy 2, création additive de tables |
| Frontend | React 18, TypeScript, Vite, CSS existant |
| Microphone | getUserMedia, MediaRecorder, Web Audio API |
| Reconnaissance vocale | Faster-Whisper, CTranslate2, PyAV, modèle multilingue préentraîné base, CPU INT8 |
| Analyse des réunions | Modèles linéaires déjà fournis dans ml/checkpoints et règles existantes du pipeline |
| Authentification | PBKDF2-HMAC-SHA256, jeton de session haché, cookie HTTP-only et SameSite |
| Traitement asynchrone | ThreadPoolExecutor à un worker par serveur, état sauvegardé dans SQLite |

Les neuf tables créées sont `users`, `login_sessions`, `teams`, `team_members`, `invitations`, `meeting_access`, `task_details`, `task_comments` et `audio_recordings`. Le README présente les routes API et les relations de ces entités.

## 6. Tests exécutés

| Vérification | Résultat réel |
| --- | --- |
| `python -m unittest discover -s backend/tests -v` | **8/8 réussis** |
| `python -m unittest discover -s ml/tests -v` | **3/3 réussis** |
| `npm.cmd test` | **2/2 réussis** |
| `npm.cmd run build` | **Réussi**, vérification TypeScript et compilation Vite |
| `python -m frontend.tests.browser_smoke` | **Réussi**, 7 vérifications de parcours dans Chrome |
| Base SQLite actuelle | **Réussie**, intégrité, clés étrangères, comparaison des tables et des données anciennes |
| Comparaison SHA-256 des fichiers ML | **Réussie** |
| `GET /api/v1/health` sur la base actuelle | **200**, modèles d’origine chargés |
| Installation de Faster-Whisper et PyAV | **Vérifiée**, Faster-Whisper 1.2.1, PyAV 18.1.1, CTranslate2 4.9.4 |
| Chargement du modèle vocal | **Réussi hors ligne**, modèle base en CPU INT8 |
| Reconnaissance vocale réelle | **Réussie** sur un court échantillon anglais en WAV, MP3, M4A et WEBM |
| Détection automatique et choix de langue | **Vérifiés**, détection anglaise et transcription en anglais sélectionné manuellement |
| Transcription réelle, validation et analyse par les modèles d’origine | **Réussies** |
| Compatibilité des dépendances Python et npm | **Vérifiée**, toutes les dépendances déclarées sont installées |

Les tests API ont vérifié les accès anonymes et les sessions, la séparation des comptes, les quatre formats d’export historiques, l’import textuel, les résumés et l’extraction, la création des équipes, les invitations acceptées/refusées/expirées, les codes erronés, les profils libres, les restrictions de rôles, l’attribution explicite et par compétences, les refus de proposition, les filtres, les commentaires, la protection des fichiers audio et la suppression/expiration des enregistrements.

Le test navigateur a traversé l’inscription, le tableau de bord, la personnalisation du profil, la création d’équipe, l’analyse et la validation d’une réunion existante, son partage, l’attribution d’une tâche et ses commentaires. Il a également exécuté MediaRecorder avec un microphone simulé, la pause, la reprise, l’arrêt, la prévisualisation, l’import WAV et la validation de transcription suivie de l’analyse.

Les tests de workflow utilisent une transcription de test injectée dans le worker. Les véritables modèles de résumé et d’extraction ont été exécutés. La capture navigateur a produit un audio avec le périphérique simulé. En complément, le test acoustique réel a utilisé un WAV de 4,1 secondes du dossier local de tests audio, converti en MP3, M4A et WEBM. Les quatre formats ont été transcrits avec succès par Whisper en mode hors ligne. La transcription WAV a été validée et envoyée au pipeline d’analyse d’origine dans une base temporaire.

Deux adaptations ont été nécessaires pour les tests locaux. Node a utilisé `NODE_OPTIONS=--preserve-symlinks-main --preserve-symlinks` à cause des permissions sur le dossier parent Windows. Chrome headless a utilisé `CHROME_TEST_NO_SANDBOX=1` dans un profil temporaire isolé sur localhost après un échec de son processus GPU dans l’environnement de test. Ces options concernent uniquement les tests exécutés dans cet environnement.

## 7. Limitations et décisions d’intégration

- Le modèle Whisper préentraîné base est installé et testé avec le réglage CPU INT8. Le modèle tiny est une option plus légère qui nécessite son propre téléchargement.
- Le modèle base installé indique la prise en charge du français, de l’anglais et de l’arabe. La reconnaissance acoustique a été testée sur un court échantillon anglais. Une évaluation de la qualité sur des réunions réelles multilingues reste à réaliser. Les modèles d’analyse d’origine ont été entraînés en français et en anglais. La qualité d’une analyse arabe nécessite une traduction ou correction préalable vers l’une de ces langues.
- Les horodatages viennent du moteur vocal. Le nom des intervenants est corrigé par l’utilisateur lorsque son identité est connue. Une diarisation automatique n’a pas été installée.
- Les invitations sont internes à l’application avec un code à communiquer au destinataire. L’installation locale ne comprend pas de service SMTP.
- Les fichiers audio restent accessibles pendant la période de conservation (30 jours par défaut) sous réserve des permissions. La suppression du fichier conserve la transcription et le rapport. La suppression d’une équipe archive ses données.
- Le premier compte de cette installation locale reçoit les deux réunions existantes. Les autres utilisateurs accèdent ensuite aux réunions personnelles ou aux espaces auxquels ils appartiennent.

## 8. Lancement

Dans un premier terminal PowerShell, depuis la racine du projet.

```powershell
cd C:\Users\Dell\Documents\AI-Meeting-Assistant
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-audio.txt
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

Dans un deuxième terminal.

```powershell
cd C:\Users\Dell\Documents\AI-Meeting-Assistant\frontend
npm.cmd install
npm.cmd run build
npm.cmd run preview
```

Ouvrir `http://localhost:4173`. L’API et sa documentation interactive sont disponibles sur `http://localhost:8000/docs`.

Pour démarrer les fonctionnalités textuelles et collaboratives avant de disposer des dépendances audio, remplacer la commande d’installation par celle-ci.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
```

Pour utiliser le modèle vocal le plus léger.

```powershell
$env:WHISPER_MODEL = "tiny"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

Le README contient le détail du parcours audio et des tests reproductibles.

## 9. Reprise de l’installation

Un environnement `.venv` a été créé avec accès aux paquets Python déjà présents sur l’ordinateur. L’installation hors ligne de `backend/requirements.txt` a confirmé la disponibilité des dépendances historiques. Les huit tests backend, les trois tests ML, les deux tests frontend et la compilation ont été exécutés à nouveau avec succès.

La première tentative de téléchargement depuis la session avait échoué en raison des permissions réseau Windows (`WinError 10013`). La vérification ultérieure du 20 décembre 2026 confirme que cette difficulté d’installation est résolue sur l’ordinateur. Toutes les dépendances Python sont satisfaites, les versions npm correspondent au manifeste (y compris `@types/react-dom@18.0.11`), et le modèle base est disponible dans le cache Hugging Face local.

Deux fichiers complémentaires préparent la reprise de l’installation dans un terminal Windows disposant d'un accès réseau.

- `INSTALLER_TOUT.cmd` automatise l’installation Python et npm, le téléchargement/chargement du modèle, les vérifications acoustiques, les tests historiques et la compilation.
- `backend/tests/verify_whisper.py` vérifie le véritable moteur sur les quatre formats et le pipeline d’analyse à l’aide d’un échantillon vocal court. Son exécution a réussi en mode hors ligne avec le modèle installé. La synthèse vocale Windows n’était pas accessible dans la session de test, donc un échantillon du dossier local de tests audio a été utilisé.

```powershell
cd C:\Users\Dell\Documents\AI-Meeting-Assistant
.\INSTALLER_TOUT.cmd
```

Si une voix de synthèse Windows n’est pas disponible, passez un fichier de parole au script avec `--audio "C:\chemin\exemple.wav"`.

La base réelle a été contrôlée après ces tests, avec deux réunions, six tâches, une intégrité SQLite correcte et aucune erreur de clé étrangère. Les tests utilisent des bases temporaires et les fichiers audio de test ont été traités localement.
