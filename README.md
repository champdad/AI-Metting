# AI Meeting Assistant

Analysez une transcription de réunion en français ou en anglais. L’application génère un résumé, relève les décisions et les actions, et conserve les extraits associés. Vous pouvez corriger le compte rendu, suivre les tâches et télécharger le document en PDF, Word, Markdown ou JSON. Les espaces d’équipe permettent aussi de collaborer sur les réunions et d’attribuer les actions aux membres. Un module audio permet de transcrire la parole localement avec Faster-Whisper.

## Démarrer sous Windows

Le projet a été vérifié avec Python 3.12 et Node.js 20.

Pour installer les dépendances, télécharger le modèle local et exécuter toutes les vérifications en une commande, ouvrez un terminal PowerShell avec accès à Internet à la racine du projet et lancez `.\INSTALLER_TOUT.cmd`. Ce script réutilise ou crée `.venv`, charge Whisper, vérifie les quatre formats audio, lance les tests et compile l’interface. Il utilise un échantillon vocal synthétique produit par une voix Windows française ou anglaise. Si votre ordinateur ne dispose pas de voix système, fournissez un court échantillon de parole à l’aide de `.\INSTALLER_TOUT.cmd --audio "C:\chemin\exemple.wav"`.

Dans PowerShell, à la racine du projet, démarrez l’API.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-audio.txt
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

Dans un deuxième terminal PowerShell, à la racine du projet, compilez puis ouvrez l’interface locale.

```powershell
cd frontend
npm.cmd install
npm.cmd run build
npm.cmd run preview
```

Ouvrez [AI Meeting Assistant](http://localhost:4173). L’API écoute sur le port 8000 et crée la base SQLite `meetings.db` à la racine au premier démarrage.

Le fichier `backend/requirements-audio.txt` inclut les dépendances historiques et les bibliothèques de transcription. Pour utiliser uniquement les fonctionnalités textuelles et collaboratives hors ligne, `backend/requirements.txt` suffit. Au premier lancement de Faster-Whisper, le modèle préentraîné est téléchargé depuis Hugging Face si son cache est vide.

### Première connexion et données existantes

Créez votre compte depuis l’écran de connexion. Lors d’une mise à jour d’une installation antérieure, **le premier compte créé récupère les réunions et tâches déjà présentes dans la base**, dans son espace personnel. Créez donc ce compte avec l’adresse du propriétaire de l’installation locale avant d’inviter d’autres personnes. Les comptes suivants disposent de leur propre espace et des équipes qu’ils rejoignent.

L’API conserve les tables SQLite historiques. Les tables de collaboration et d’audio sont créées automatiquement au démarrage par SQLAlchemy, sans réinitialisation. Une installation existante peut être relancée directement avec les commandes ci-dessus.

## Analyser une réunion

1. Cliquez sur **Nouvelle réunion**, puis renseignez le titre, la date et la langue.
2. Collez la transcription, importez un fichier TXT, DOCX ou PDF avec une couche texte, ou cliquez sur **Charger un exemple**.
3. Cliquez sur **Analyser la réunion**. Relisez et corrigez le brouillon, puis validez-le et téléchargez-le depuis le menu **Exporter**.

Les deux modèles bilingues livrés dans `ml/checkpoints` sont chargés automatiquement par l’API. Le premier classe les phrases à retenir dans le résumé. Le second classe les actions et les décisions et complète les règles de l’application. Les responsables et les échéances sont extraits avec des règles. Le menu **Modèles** affiche les méthodes actives et leurs rapports d’évaluation.

Depuis `frontend`, lancez `npm.cmd test` pour les tests de la logique de l’éditeur. En développement, `npm.cmd run dev` active le rechargement automatique sur le port 5173.

## Équipes et profils professionnels

1. Dans **Mon profil**, renseignez votre prénom, nom, e-mail, poste, département, compétences et éventuellement une photo (PNG, JPEG, WEBP, 500 Kio maximum). Le choix **Autre** permet de saisir un intitulé de métier librement. Le département est également libre.
2. Dans **Équipes**, créez votre espace. Le créateur devient administrateur de cette équipe.
3. Invitez un membre à l’aide de son e-mail et du rôle d’accès souhaité. Communiquez-lui le code affiché à la création de l’invitation. Le destinataire utilise la même adresse sur son compte, puis saisit le code dans **Mes invitations**. Les codes expirent après sept jours et les invitations peuvent être acceptées, refusées, expirées ou annulées. L’application locale ne dépend pas d’un serveur de messagerie.
4. Les administrateurs peuvent modifier les informations, gérer les invitations, changer les rôles, retirer des membres et archiver une équipe. L’archivage conserve les données. Une équipe conserve toujours au moins un administrateur.
5. Une réunion peut être créée dans un espace personnel ou dans une équipe où vous êtes administrateur ou manager. Pour collaborer sur un compte rendu personnel existant, ouvrez-le et utilisez **Partager cette réunion avec une équipe**.

Le poste professionnel (métier, compétences) est indépendant du rôle d’accès (permissions de sécurité). Un développeur Backend peut être membre ou administrateur selon les droits attribués par son équipe. Un compte peut appartenir à plusieurs équipes avec des rôles différents.

| Permission | Administrateur | Manager | Membre |
| --- | --- | --- | --- |
| Consulter les réunions de l’équipe, transcriptions, décisions et membres | Oui | Oui | Oui |
| Analyser, modifier, valider les réunions et gérer les tâches | Oui | Oui | Consultation |
| Attribuer les tâches, modifier les priorités et échéances | Oui | Oui | |
| Mettre à jour les tâches attribuées et commenter | Oui | Oui | Ses tâches |
| Modifier l’équipe, les membres, les rôles et invitations | Oui | | |
| Archiver l’équipe | Oui | | |

Les autorisations sont contrôlées par FastAPI pour chaque ressource. L’authentification utilise un mot de passe haché par PBKDF2-SHA256 avec sel individuel et un cookie de session HTTP-only, valable sept jours. Sur un déploiement réseau, utilisez HTTPS.

## Attribution intelligente et suivi des tâches

Les modèles existants extraient les actions et décisions, les responsables mentionnés, les échéances et les extraits justificatifs. Pour une réunion d’équipe, chaque tâche reçoit une proposition. Le système recherche d’abord une correspondance unique entre le responsable explicitement identifié dans le texte et les membres. Il peut ensuite rapprocher les mots de l’action des postes, départements et compétences (par exemple API et Backend). Une correspondance absente ou ambiguë laisse le responsable à confirmer. Les décisions dont le contexte contient explicitement une action sont associées à cette tâche.

Dans **Tâches**, les managers et administrateurs consultent les propositions, modifient le titre, le responsable, la priorité et l’échéance, puis valident ou refusent l’attribution. Les actions manuelles ajoutées dans l’éditeur de compte rendu suivent le même parcours. Les membres voient leurs tâches acceptées, peuvent actualiser les statuts (À faire, En cours, En attente, Terminée) et ajouter des commentaires.

Les filtres permettent de sélectionner l’équipe, le responsable, le statut, la priorité, une date limite ou les actions en retard. La progression indique les tâches acceptées terminées et celles restant à valider. Les échéances relatives reconnues sont converties à partir de la date de réunion. Les dates incertaines restent modifiables par le manager.

## Enregistrement audio et transcription locale

Depuis **Enregistrements** ou **Nouvelle réunion**, sélectionnez l’espace et la langue de reconnaissance (automatique, français, anglais ou arabe).

1. Confirmez que les participants ont été informés et ont consenti.
2. Cliquez sur **Enregistrer une réunion**, puis autorisez le microphone. MediaRecorder propose un chronomètre, un indicateur de niveau, la pause, la reprise et l’arrêt. Le navigateur nécessite localhost ou HTTPS.
3. Vous pouvez écouter l’enregistrement avant son envoi, ou importer un WAV, MP3, M4A ou WEBM de 100 Mio maximum, d’une durée maximale de 120 minutes. Le backend vérifie le format, le contenu, la taille et la durée.
4. Cliquez sur **Lancer la transcription**. FastAPI place le traitement dans une file locale à un seul worker, afin de limiter la consommation mémoire et de maintenir l’interface disponible. La progression, les erreurs et les horodatages sont enregistrés.
5. Corrigez le texte complet et les segments. Lorsque vous corrigez les segments ou les noms, cliquez sur **Reporter les segments dans le texte complet**. Whisper ne fournit pas automatiquement l’identité des personnes. Le champ intervenant reste vide jusqu’à une correction manuelle.
6. Validez la transcription, renseignez le titre, la date et la langue d’analyse, puis lancez **Analyser la réunion**. Le compte rendu et les tâches utilisent exactement les modèles d’analyse présents dans `ml/checkpoints`, comme l’analyse textuelle existante. Les modèles d’analyse sont destinés au français et à l’anglais. Pour un texte arabe, une traduction ou correction en français/anglais est nécessaire pour obtenir une analyse fiable.

L’option installée est Faster-Whisper, une exécution locale de Whisper préentraîné avec CTranslate2 et PyAV. Par défaut, le modèle multilingue `base` est utilisé sur CPU en précision INT8. Le premier téléchargement demande une connexion Internet. Les audios sont ensuite traités sur le backend local. Pour un ordinateur moins puissant, changez le modèle avant de lancer le serveur.

```powershell
$env:WHISPER_MODEL = "tiny"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

Les paramètres facultatifs `WHISPER_MODEL`, `AUDIO_DIRECTORY` (dossier de stockage privé) et `AUDIO_RETENTION_DAYS` (30 jours par défaut) sont lus au démarrage. Une erreur ou un redémarrage peut interrompre une transcription. Le traitement peut alors être relancé depuis son enregistrement. Les enregistrements sont conservés dans `private_audio/`, accessible par les routes authentifiées. À expiration, les fichiers audio sont supprimés au démarrage, lors d’un accès au module et toutes les heures pendant le fonctionnement du backend. Un administrateur ou manager habilité peut également supprimer un fichier, tout en conservant sa transcription et le compte rendu validé. Les fichiers personnels sont réservés au propriétaire, même si celui-ci partage ensuite le compte rendu avec une équipe.

Documentation technique de [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper).

## Routes API ajoutées

Toutes les routes ont le préfixe `/api/v1`. FastAPI expose leur détail interactif sur [Swagger UI](http://localhost:8000/docs).

| Méthode | Route | Fonction |
| --- | --- | --- |
| POST | `/auth/register`, `/auth/login`, `/auth/logout` | Comptes et sessions |
| GET, PUT | `/users/profile` | Profil professionnel |
| GET, POST | `/teams` | Équipes accessibles, création |
| PUT, DELETE | `/teams/{team_id}` | Modifier ou archiver |
| GET | `/teams/{team_id}/members` | Liste des membres |
| PUT, DELETE | `/teams/{team_id}/members/{member_id}` | Rôle ou retrait |
| GET, POST | `/teams/{team_id}/invitations` | Liste et création des invitations |
| DELETE | `/teams/{team_id}/invitations/{invitation_id}` | Annuler une invitation |
| GET | `/invitations` | Invitations reçues |
| POST | `/invitations/{invitation_id}/respond` | Accepter/refuser avec le code |
| POST | `/meetings/{meeting_id}/share` | Partager une réunion personnelle |
| GET | `/tasks/progress` | Progression accessible |
| PUT | `/tasks/{task_id}/assign` | Valider, modifier ou refuser une proposition |
| PATCH | `/tasks/{task_id}/status` | Statut et contrôle de version |
| GET, POST | `/tasks/{task_id}/comments` | Commentaires |
| GET | `/audio` | Enregistrements accessibles |
| POST | `/audio/upload` | Import audio avec consentement |
| GET, DELETE | `/audio/{audio_id}` | Informations ou suppression du fichier |
| GET | `/audio/{audio_id}/file` | Écoute authentifiée |
| POST | `/audio/{audio_id}/transcribe` | Démarrer le worker de transcription |
| PUT | `/audio/{audio_id}/transcription` | Corriger et valider |
| POST | `/audio/{audio_id}/analyze` | Analyse de la transcription validée |

Les routes historiques restent disponibles. Les routes de réunions, documents, tâches et tableau de bord utilisent désormais la session et la portée de l’utilisateur. `POST /meetings/analyze` accepte en plus un champ facultatif `team_id`. `GET /meetings` et `GET /tasks` acceptent les nouveaux filtres.

## Base de données

Le schéma historique reste celui de SQLite avec SQLAlchemy 2. Les nouvelles tables sont additives.

| Table | Responsabilité |
| --- | --- |
| `users` | Compte et profil libre (poste, département, compétences, photo) |
| `login_sessions` | Sessions authentifiées avec expiration |
| `teams`, `team_members` | Équipes et rôles d’accès par membre |
| `invitations` | Adresse destinataire, rôle, code haché, expiration, statut |
| `meeting_access` | Propriétaire et équipe éventuelle d’une réunion existante |
| `task_details` | Titre, création, date résolue, responsable, proposition, attente |
| `task_comments` | Historique de commentaires signé par l’utilisateur |
| `audio_recordings` | Stockage privé, consentement confirmé, durée, taille, état, segments, texte corrigé, lien vers la réunion |

Les tables `meetings`, `transcripts`, `summaries`, `participants`, `decisions` et `action_items` conservent leurs colonnes et relations. Le statut d’attente supplémentaire est enregistré dans `task_details` pour préserver la contrainte historique SQLite. La transcription audio est validée avant de produire un enregistrement dans le modèle de réunion d’origine. Le projet n’utilisait pas Alembic. La création additive des tables est effectuée par SQLAlchemy.

## Tests de l’extension

Lancez les commandes suivantes depuis la racine après l’installation des dépendances.

```powershell
.\.venv\Scripts\python.exe -m pip install httpx websocket-client
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
.\.venv\Scripts\python.exe -m unittest discover -s ml/tests -v
cd frontend
npm.cmd test
npm.cmd run build
cd ..
.\.venv\Scripts\python.exe -m frontend.tests.browser_smoke
```

Le test navigateur utilise Chrome installé localement (ou `CHROME_PATH`), un microphone simulé et une base temporaire. Le test d’intégration audio injecte une transcription de test pour contrôler le parcours jusqu’aux modèles d’analyse réels. Une vérification acoustique du modèle Whisper doit être effectuée avec les dépendances audio et un modèle téléchargé.

Le test acoustique explicite utilise une base temporaire et le véritable moteur Faster-Whisper. Il convertit l’échantillon de parole en WAV, MP3, M4A et WEBM, vérifie l’importation et la reconnaissance pour chaque format, puis valide la transcription et lance l’analyse d’origine si la langue est française ou anglaise.

```powershell
.\.venv\Scripts\python.exe -m backend.tests.verify_whisper
# Ou avec votre propre fichier de test non confidentiel :
.\.venv\Scripts\python.exe -m backend.tests.verify_whisper --audio "C:\chemin\exemple.wav" --language fr
```

## Entraîner et évaluer les modèles

Depuis la racine du projet, exécutez les commandes suivantes. L’API utilise les fichiers générés à son prochain démarrage.

```powershell
.\.venv\Scripts\python.exe -m pip install -r ml/requirements-train.txt
.\.venv\Scripts\python.exe -m ml.train
.\.venv\Scripts\python.exe -m unittest discover -s ml/tests
```

Le corpus fourni comprend 64 réunions fictives pour l’entraînement, 12 pour le choix des seuils et 16 pour le test. Les sujets, les intervenants et les formulations sont distincts entre les partitions. Les rapports dans `ml/experiments` comparent chaque modèle à la méthode précédente, globalement et par langue. Ces scores mesurent les résultats sur le corpus fictif. Une évaluation sur des réunions réelles reste à faire.

Pour utiliser vos annotations, lancez `python -m ml.train --corpus chemin/vers/corpus.json`. Le fichier contient trois listes `train`, `validation` et `test`, avec des réunions distinctes et les deux langues dans chaque liste. Chaque réunion suit ce format.

```json
{
  "id": "meeting-001",
  "language": "fr",
  "sentences": [
    {
      "speaker": "Léa",
      "text": "Léa doit envoyer le planning avant vendredi.",
      "category": "action",
      "summary": true
    }
  ]
}
```

Les catégories disponibles sont `other`, `action` et `decision`. Le champ `summary` indique si la phrase doit figurer dans le résumé de référence. Le champ `speaker` est facultatif. Utilisez `--output` pour conserver une nouvelle expérience séparément.
