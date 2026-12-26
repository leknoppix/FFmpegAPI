# Cahier des charges technique et fonctionnel
## Audio Converter API compatible CloudConvert — Version 1.3

**Date :** 23 décembre 2026  
**Statut :** spécification de référence pour le développement, alignée sur le service Laravel fourni

---

## 1. Présentation et objectif

Développer une plateforme auto-hébergée de conversion multimédia, d'abord dédiée à l'audio, avec une API REST qui reprend au maximum les conventions de **CloudConvert API v2**.

L'objectif prioritaire est de pouvoir réutiliser un projet applicatif existant qui utilise CloudConvert en limitant les changements au strict minimum : idéalement, remplacer uniquement l'URL de base de l'API et la clé API, puis conserver la création de jobs, la définition des tasks, le suivi des jobs, les webhooks et la récupération des fichiers.

La compatibilité visée est une **compatibilité de protocole et de schéma sur le périmètre implémenté**, pas une affirmation de compatibilité totale avec toutes les fonctionnalités CloudConvert. Les opérations non prises en charge devront être documentées et renvoyer une erreur explicite.

La première version prend en charge les conversions audio via FFmpeg/FFprobe. L'architecture doit permettre l'ajout ultérieur de la vidéo et d'un stockage S3/MinIO sans refonte du socle.

### Principes directeurs

- API sous le préfixe `/v2`, comme CloudConvert.
- Création d'un job composé d'une ou plusieurs tasks.
- Opérations de type `import/*`, `convert` et `export/*`.
- Réponses JSON enveloppées dans `data`, avec des `links` et `meta` lorsque pertinent.
- Authentification `Authorization: Bearer ...` et scopes `task.read` / `task.write`.
- Traitement asynchrone par défaut.
- Webhooks de fin et d'échec de job.
- Interface Web de gestion des comptes, projets et clés API.
- Stockage local initial, rétention configurable dans `.env`.
- Déploiement Docker Compose sur poste local puis serveur Debian, éventuellement exposé par Cloudflare Tunnel.

---

## 2. Périmètre et limites de compatibilité

### Compatibilité prioritaire

Le socle doit reproduire les éléments suivants de CloudConvert API v2 :

1. `POST /v2/jobs` avec un objet `tasks`.
2. Tasks nommées par le client et reliées entre elles par `input`.
3. Opérations `import/upload`, `import/url` et `import/base64` (si activée).
4. Opération `convert` avec `input_format`, `output_format` et options de conversion.
5. Opération `export/url`.
6. `GET /v2/jobs`, `GET /v2/jobs/{id}` et `DELETE /v2/jobs/{id}`.
7. `GET /v2/tasks` et `GET /v2/tasks/{id}`.
8. Statuts et structures JSON proches de CloudConvert.
9. `tag`, `webhook_url`, filtres, pagination et inclusion des tasks.
10. Téléchargement via URL d'export ou redirection `?redirect=true`.
11. Auth Bearer et scopes.
12. Webhooks de fin et d'échec.

### Compatibilité non garantie en V1

Les fonctions suivantes ne sont pas promises dans la première version :

- Toutes les opérations CloudConvert autres que import, convert et export.
- Conversion de documents, images, archives, ebooks, tableurs ou présentations.
- Toutes les options propres à chaque moteur CloudConvert.
- Les intégrations natives CloudConvert S3, Azure, Google Cloud et OpenStack.
- Les moteurs propriétaires ou versions de moteurs CloudConvert.
- Les SDK CloudConvert sans aucun écart de comportement.

L'API doit annoncer les capacités prises en charge et répondre avec une erreur structurée pour toute opération inconnue ou non supportée. Il ne faut jamais accepter silencieusement une option qui ne peut pas être appliquée.

---

## 3. Architecture technique

| Composant | Technologie | Rôle |
|---|---|---|
| API | Python, FastAPI | API REST compatible v2 |
| Interface Web | FastAPI + templates HTML/CSS/JS légers | Comptes, projets, tokens et historique |
| Base de données | PostgreSQL | Utilisateurs, projets, tokens, jobs, tasks, quotas |
| ORM / migrations | SQLAlchemy, Alembic | Persistance et évolution du schéma |
| File de tâches | Redis | Broker et coordination |
| Workers | Celery | Exécution asynchrone |
| Moteur multimédia | FFmpeg / FFprobe | Analyse et conversion audio |
| Conteneurisation | Docker, Docker Compose | Déploiement |
| Stockage | Interface `StorageBackend` | Local initial, S3 ultérieur |

### Services Docker

- `api` : API et interface Web.
- `worker` : workers Celery.
- `scheduler` : nettoyage, tâches planifiées et réconciliation.
- `postgres` : base de données.
- `redis` : broker.

Cloudflare Tunnel peut rester externe au projet ou être ajouté en service optionnel. Aucun reverse proxy Nginx/Traefik n'est requis par défaut.

### Principes d'architecture

- L'API et les workers sont indépendants et redimensionnables séparément.
- PostgreSQL est la source de vérité des jobs et tasks.
- Redis ne constitue pas l'historique définitif.
- Prévoir une outbox transactionnelle ou un mécanisme de réconciliation pour éviter les jobs enregistrés mais jamais publiés dans Redis.
- Séparer les files audio et vidéo lorsque la vidéo sera ajoutée.
- Les routes métier utilisent une abstraction de stockage et ne dépendent pas du stockage local.

---

## 4. API compatible CloudConvert v2

### URL de base

L'API locale expose :

```text
https://convert.example.com/v2
```

La configuration du client existant doit pouvoir être ramenée à :

- Base URL : remplacer `https://api.cloudconvert.com/v2` par l'URL du serveur auto-hébergé suivie de `/v2`.
- API key : utiliser un token créé dans l'interface Web locale.
- Authentification : conserver `Authorization: Bearer API_KEY`.

Les SDK CloudConvert officiels pourront être testés contre cette URL personnalisée. Certains SDK imposent toutefois une URL fixe ou un transport spécifique : dans ce cas, un transport HTTP configurable ou un petit adaptateur dans le projet client pourra être nécessaire. Le but est de ne pas réécrire la logique métier qui construit les jobs.

### 4.1 Créer un job

`POST /v2/jobs`

Requête JSON inspirée de CloudConvert :

```json
{
  "tasks": {
    "import-audio": {
      "operation": "import/upload"
    },
    "convert-audio": {
      "operation": "convert",
      "input": "import-audio",
      "input_format": "mp3",
      "output_format": "ogg",
      "audio_codec": "libvorbis",
      "audio_bitrate": "192k",
      "sample_rate": 44100,
      "channels": 2
    },
    "export-audio": {
      "operation": "export/url",
      "input": "convert-audio"
    }
  },
  "tag": "commande-123",
  "webhook_url": "https://mon-app.example.com/webhooks/conversion"
}
```

Réponse `201 Created` ou `202 Accepted` (le code retenu doit être documenté et stable), avec une enveloppe CloudConvert-like :

```json
{
  "data": {
    "id": "job_uuid",
    "tag": "commande-123",
    "status": "processing",
    "created_at": "2026-12-23T13:00:00+00:00",
    "started_at": null,
    "ended_at": null,
    "tasks": [
      {
        "id": "task_uuid_1",
        "name": "import-audio",
        "operation": "import/upload",
        "status": "waiting"
      },
      {
        "id": "task_uuid_2",
        "name": "convert-audio",
        "operation": "convert",
        "status": "waiting"
      },
      {
        "id": "task_uuid_3",
        "name": "export-audio",
        "operation": "export/url",
        "status": "waiting"
      }
    ],
    "links": {
      "self": "https://convert.example.com/v2/jobs/job_uuid"
    }
  }
}
```

Les champs non encore disponibles peuvent être `null`. Les structures doivent rester stables.

### 4.2 Import de fichiers

Opérations initiales :

- `import/upload` : création d'une task d'import avec formulaire d'upload retourné dans la réponse. C'est le mode recommandé pour remplacer le téléversement CloudConvert.
- `import/url` : le serveur télécharge un fichier depuis une URL fournie.
- `import/base64` : import du contenu encodé en Base64, optionnel et soumis aux mêmes limites de taille.

Pour `import/upload`, la réponse de création du job doit inclure, dans le résultat de la task d'import, une structure `form` avec une URL d'upload et les champs/paramètres requis. Le client envoie ensuite le fichier au formulaire fourni. Le nom et le format du formulaire seront documentés et testés avec les SDK ciblés.

Exemple conceptuel :

```json
{
  "data": {
    "id": "job_uuid",
    "status": "processing",
    "tasks": [
      {
        "id": "task_uuid_1",
        "name": "import-audio",
        "operation": "import/upload",
        "status": "waiting",
        "result": {
          "form": {
            "url": "https://convert.example.com/upload/upload_token",
            "parameters": {
              "token": "upload_token"
            }
          }
        }
      }
    ]
  }
}
```

L'URL et le token d'upload doivent être aléatoires, à durée limitée, à usage contrôlé et associés au job et au propriétaire. Ils ne doivent pas permettre de téléverser au-delà des quotas.

Pour `import/url`, prévenir les attaques SSRF : bloquer les adresses privées, loopback, link-local et les destinations internes, contrôler les redirections, les protocoles et la taille téléchargée. Ne jamais permettre d'atteindre les services Docker internes.

### 4.3 Conversion

`operation: "convert"`

Paramètres génériques :

- `input` : nom de la task source.
- `input_format`.
- `output_format`.

Paramètres audio reconnus selon le codec et le conteneur :

- `audio_codec`.
- `audio_bitrate`.
- `sample_rate`.
- `channels`.
- `audio_quality` ou paramètre VBR correspondant.
- `volume`.
- `normalize`.
- `metadata` / tags.
- paramètres de couverture lorsque le conteneur le permet.

La compatibilité exacte des noms d'options CloudConvert devra être vérifiée à partir de la documentation et des exemples du projet client. Les alias connus seront acceptés pour limiter les modifications applicatives. Les paramètres non pris en charge seront rejetés avec une erreur explicite.

### 4.4 Export de fichiers

Opération initiale :

- `export/url` : rend disponible une URL de téléchargement temporaire pour le résultat.

Le résultat de la task doit contenir une liste `files` avec au minimum :

- `filename`
- `size`
- `url`

La route de téléchargement vérifie le token d'export, le propriétaire du job et l'expiration. L'URL n'est pas un accès public permanent.

La durée de validité de l'URL d'export est liée à la rétention configurée dans `.env`. Elle pourra donc être de 12 heures par défaut, contrairement à la durée standard annoncée par CloudConvert. Cette différence doit être clairement documentée pour éviter qu'un client suppose une disponibilité plus longue.

### 4.5 Consulter et lister les jobs

- `GET /v2/jobs` : liste paginée.
- `GET /v2/jobs/{id}` : détail du job et de ses tasks.
- `DELETE /v2/jobs/{id}` : suppression logique/annulation selon l'état, avec comportement documenté.

Filtres compatibles à prévoir :

- `filter[status]`
- `filter[tag]`
- `filter[task]` ou filtre équivalent si nécessaire
- `per_page`
- `page`
- `include=tasks`

Réponse de liste avec `data`, `links` et `meta`, sur le modèle CloudConvert.

Statuts de job exposés dans la couche de compatibilité :

- `processing`
- `finished`
- `error`

Les états internes supplémentaires (`queued`, `cancelled`, `expired`) seront mappés de façon cohérente vers le modèle public et documentés. Une annulation ne doit pas être présentée comme une réussite.

### 4.6 Consulter et lister les tasks

- `GET /v2/tasks`
- `GET /v2/tasks/{id}`

Filtres à prévoir :

- `filter[job_id]`
- `filter[status]`
- `filter[operation]`
- `per_page`
- `page`
- `include=retries,depends_on_tasks,job`

Statuts publics de task :

- `waiting`
- `processing`
- `finished`
- `error`

Les réponses incluent les informations de task, son opération, son nom, ses dates, son job parent et son résultat lorsqu'il est disponible.

### 4.7 Webhooks

Accepter `webhook_url` au niveau du job. Émettre au minimum les événements :

- `job.finished`
- `job.failed`

Le payload doit contenir un objet `data` décrivant le job et ses tasks, avec une forme proche de celle retournée par `GET /v2/jobs/{id}`.

Exigences :

- Envoi uniquement après commit de l'état en base.
- Tentatives de livraison bornées avec backoff.
- Timeout réseau configurable.
- Journalisation du statut de livraison sans exposer de secrets.
- Signature HMAC du payload avec un secret propre au webhook (extension documentée par rapport à CloudConvert).
- Le client doit pouvoir vérifier la signature et dédupliquer les événements.
- Les webhooks ne remplacent pas le polling : `GET /v2/jobs/{id}` reste disponible.

### 4.8 Authentification et scopes

Toutes les routes privées utilisent :

```http
Authorization: Bearer API_KEY
```

Scopes inspirés de CloudConvert :

- `task.read` : lire jobs et tasks.
- `task.write` : créer, annuler ou supprimer jobs/tasks selon les droits.
- `user.read` : lire les informations de compte et quotas (optionnel).
- `webhook.read` et `webhook.write` : réservés à une éventuelle gestion globale des webhooks.

Les clés sont créées dans l'interface Web, affichées une seule fois, puis stockées sous forme de hash. Chaque clé est liée à un utilisateur et à un projet, avec expiration, révocation, quotas et date de dernière utilisation.

---

## 5. Modèle de jobs et tasks

Un job est un graphe de tasks nommées. Une task peut dépendre d'une ou plusieurs tasks précédentes via `input`. L'ordre d'exécution est déterminé par les dépendances, et non par l'ordre des propriétés JSON.

Chaque task comprend au minimum :

- `id`
- `name`
- `operation`
- `status`
- `job_id`
- `created_at`
- `started_at`
- `ended_at`
- `input` / dépendances
- `result` en cas de réussite
- `message` ou `code` en cas d'erreur

Le moteur doit valider le graphe avant d'accepter le job : noms uniques, opérations connues, références existantes, absence de cycle, nombre maximal de tasks et permissions suffisantes.

En V1, les jobs multi-tasks sont pris en charge pour les chaînes import → convert → export. Les branches multiples et conversions parallèles pourront être ajoutées ensuite.

---

## 6. Formats et paramètres audio

La liste des formats est construite à partir de la compilation FFmpeg installée et d'une allowlist applicative.

Formats envisagés selon disponibilité : MP3, WAV, FLAC, OGG, OPUS, AAC, M4A, WMA, AIFF, ALAC, AC3, AMR, AU, CAF, DTS et Musepack.

Les codecs et formats effectivement pris en charge doivent être exposés via une route de capacités locale documentée (par exemple `GET /v2/formats` en extension, ou un endpoint de capacités propre au service).

Paramètres possibles :

- codec audio ;
- bitrate ;
- fréquence d'échantillonnage ;
- nombre de canaux ;
- qualité/VBR ;
- normalisation loudness ;
- volume ;
- métadonnées et tags ;
- couverture si le conteneur le permet.

Les options propres à CloudConvert ne doivent pas être supposées universelles : chaque option est validée selon le format cible et la version de FFmpeg. Les options inconnues ou incompatibles renvoient une erreur explicite.

Aucune ligne de commande FFmpeg arbitraire n'est acceptée depuis l'API. Les arguments sont construits côté serveur à partir d'options validées.

---

## 7. Comptes et interface Web

L'interface Web permet :

- inscription (si activée), connexion et déconnexion ;
- tableau de bord ;
- création et gestion de projets ;
- création et révocation des API keys ;
- affichage unique de la clé au moment de sa création ;
- consultation des jobs et tasks ;
- suivi des quotas et de la consommation.

Rôles initiaux : `admin` et `user`. L'inscription publique est désactivée par défaut.

Sécurité Web :

- mots de passe hachés avec Argon2id ;
- cookies `HttpOnly`, `Secure` en HTTPS, `SameSite` adapté ;
- protection CSRF ;
- expiration des sessions et limitation des tentatives ;
- aucune clé API affichée à nouveau après sa création.

---

## 8. Quotas et limites

Les limites sont appliquées aux niveaux utilisateur, projet et token. La plus restrictive des limites applicables prévaut.

Limites configurables :

- taille maximale d'upload ;
- durée maximale audio ;
- conversions quotidiennes/mensuelles ;
- tâches simultanées ;
- tâches en attente ;
- volume total traité si activé.

Valeurs initiales :

| Paramètre | Valeur |
|---|---:|
| Taille maximale d'un upload | 100 Mo |
| Durée audio maximale | 3 600 secondes |
| Concurrence workers initiale | 2 |
| Tentatives maximum | 3 |
| Jobs en attente maximum | 100 |
| Conversions simultanées globales indicatives | 5 |
| Tasks avant recyclage worker | 50 |

Les valeurs doivent être modifiables dans `.env` ou par politique de quota en base selon le niveau concerné.

---

## 9. Stockage et rétention configurable

### Abstraction

Le code métier utilise `StorageBackend`.

- V1 : `LocalStorageBackend`, volume Docker persistant.
- Évolution : `S3StorageBackend`, compatible S3/MinIO.

Arborescence indicative :

```text
/data/
├── incoming/
├── processing/
├── completed/
└── temporary/
```

Les fichiers ne sont jamais servis comme ressources statiques publiques. L'accès passe par une URL d'export temporaire ou une route authentifiée.

### Durées de conservation

Les durées sont indépendantes et modifiables dans `.env` :

- fichiers temporaires/entrants : 12 heures par défaut ;
- résultats finaux : 12 heures par défaut ;
- fichiers liés aux erreurs : 12 heures par défaut ;
- historique des jobs/tasks : 90 jours par défaut, indépendant des fichiers.

Exemple :

```dotenv
# Backend de stockage
STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=/data

# Rétention (heures)
DEFAULT_FILE_RETENTION_HOURS=12
TEMP_FILE_RETENTION_HOURS=12
FAILED_FILE_RETENTION_HOURS=12

# Nettoyage
CLEANUP_INTERVAL_MINUTES=15

# Historique (jours)
JOB_HISTORY_RETENTION_DAYS=90
```

Le nettoyage s'appuie sur les dates d'expiration persistées. Il ne supprime jamais un fichier encore utilisé par une task active. Les fichiers sources peuvent être supprimés dès qu'ils ne sont plus nécessaires, dans le respect de la politique temporaire.

Les URLs d'export expirent avec le fichier associé. Une requête après expiration doit renvoyer une erreur explicite (par exemple `404` ou `410 Gone`, selon la convention retenue et documentée).

---

## 10. Configuration `.env`

Exemple de configuration :

```dotenv
# Application
APP_ENV=development
APP_SECRET_KEY=change-me
APP_BASE_URL=http://localhost:8000
WEB_UI_ENABLED=true
PUBLIC_REGISTRATION_ENABLED=false
SWAGGER_ENABLED=true

# Base de données
POSTGRES_DB=audio_converter
POSTGRES_USER=audio_converter
POSTGRES_PASSWORD=change-me
DATABASE_URL=postgresql+psycopg://audio_converter:change-me@postgres:5432/audio_converter

# Redis / Celery
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1
CELERY_RESULT_BACKEND=redis://redis:6379/2

# Workers
WORKER_CONCURRENCY=2
WORKER_MAX_TASKS_PER_CHILD=50
MAX_RETRIES=3
QUEUE_MAX_PENDING=100
MAX_CONCURRENT_JOBS=5

# Limites média
MAX_UPLOAD_SIZE_MB=100
MAX_AUDIO_DURATION_SECONDS=3600

# Stockage
STORAGE_BACKEND=local
LOCAL_STORAGE_PATH=/data

# Rétention des fichiers
DEFAULT_FILE_RETENTION_HOURS=12
TEMP_FILE_RETENTION_HOURS=12
FAILED_FILE_RETENTION_HOURS=12
CLEANUP_INTERVAL_MINUTES=15
JOB_HISTORY_RETENTION_DAYS=90

# API
API_COMPATIBILITY_MODE=cloudconvert_v2
API_BASE_PATH=/v2
SWAGGER_ENABLED=true
```

Les secrets doivent être forts et uniques en production, conservés hors du dépôt et de l'image Docker. La configuration est validée au démarrage.

---

## 11. Sécurité

- Authentification Bearer sur les routes privées.
- Vérification des scopes sur chaque endpoint.
- Isolation stricte des utilisateurs et projets.
- Hash cryptographique des tokens et Argon2id pour les mots de passe.
- Validation du graphe jobs/tasks et de chaque option.
- Validation du type réel de fichier via FFprobe.
- Protection SSRF pour `import/url`.
- Uploads signés, temporaires et limités pour `import/upload`.
- Pas de commande FFmpeg arbitraire.
- Workers non-root, répertoires isolés, limites CPU/mémoire/temps.
- PostgreSQL et Redis non exposés publiquement.
- CORS limité et proxies de confiance explicitement configurés.
- Journalisation sans tokens, secrets ou données sensibles.
- Vérification du propriétaire avant lecture, annulation et téléchargement.

---

## 12. Docker, Debian et Cloudflare Tunnel

Services : `api`, `worker`, `scheduler`, `postgres`, `redis`.

Exigences :

- Dockerfile et `docker-compose.yml`.
- `.env.example`.
- Volumes persistants.
- Réseau interne pour PostgreSQL et Redis.
- Aucun port DB/Redis exposé publiquement.
- Healthchecks, restart policies.
- Exécution non-root lorsque possible.
- Limites CPU/mémoire configurables.
- Migrations Alembic contrôlées.
- Sauvegarde/restauration documentées.

Commandes usuelles :

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f
```

Cloudflare Tunnel pointe vers le service API (par exemple `http://api:8000`). Le tunnel ne remplace jamais l'authentification applicative. Vérifier les limites de transfert pour les gros fichiers. Ne pas faire confiance aux en-têtes `X-Forwarded-*` sans proxy explicitement déclaré comme fiable.

---

## 13. Structure indicative du projet

```text
audio-converter/
├── docker-compose.yml
├── Dockerfile
├── .dockerignore
├── .env.example
├── README.md
├── pyproject.toml
├── app/
│   ├── main.py
│   ├── api/
│   │   └── v2/
│   │       ├── jobs.py
│   │       ├── tasks.py
│   │       ├── uploads.py
│   │       ├── downloads.py
│   │       ├── formats.py
│   │       └── webhooks.py
│   ├── web/
│   │   ├── routes.py
│   │   ├── templates/
│   │   └── static/
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── permissions.py
│   │   └── exceptions.py
│   ├── models/
│   │   ├── user.py
│   │   ├── project.py
│   │   ├── api_token.py
│   │   ├── job.py
│   │   └── task.py
│   ├── schemas/
│   ├── services/
│   │   ├── job_service.py
│   │   ├── task_service.py
│   │   ├── quota_service.py
│   │   ├── webhook_service.py
│   │   └── storage/
│   │       ├── base.py
│   │       ├── local.py
│   │       └── s3.py
│   ├── workers/
│   │   ├── celery_app.py
│   │   ├── tasks.py
│   │   └── scheduler.py
│   ├── media/
│   │   ├── registry.py
│   │   └── audio/
│   │       ├── converter.py
│   │       ├── inspector.py
│   │       └── validators.py
│   └── database/
│       ├── session.py
│       └── base.py
├── migrations/
└── tests/
    ├── unit/
    ├── integration/
    └── security/
```

---

## 14. Tests et critères d'acceptation

### Compatibilité API

Créer une suite de tests de contrat comparant les requêtes/réponses attendues au comportement CloudConvert v2 sur le périmètre annoncé.

Tests prioritaires :

- création de job avec `tasks` ;
- import/upload et soumission du fichier ;
- import/url avec protection SSRF ;
- convert audio ;
- export/url et téléchargement ;
- lecture job et task ;
- liste, filtres et pagination ;
- statuts et enveloppes `data`, `links`, `meta` ;
- scopes `task.read` et `task.write` ;
- `tag` et `webhook_url` ;
- annulation et erreurs ;
- expiration d'URL et rétention configurable.

### Tests audio

- MP3 vers OGG.
- MP3 vers WAV.
- WAV vers MP3.
- FLAC vers MP3.
- OGG vers OPUS.
- AAC vers M4A.
- bitrate, sample rate, channels, normalisation et métadonnées.

### Sécurité et résilience

- fichier invalide et extension trompeuse ;
- dépassement de taille/durée ;
- token invalide/révoqué et scope insuffisant ;
- accès cross-user/cross-project ;
- SSRF et redirections malveillantes ;
- injection d'options FFmpeg ;
- arrêt worker, redémarrage Redis/PostgreSQL ;
- disque plein ;
- nettoyage pendant une task active ;
- expiration du fichier avec conservation de l'historique.

### Critère central de compatibilité

Un projet de test utilisant le même payload JSON, les mêmes noms d'opérations et le même enchaînement jobs/tasks que son intégration CloudConvert doit pouvoir fonctionner en changeant principalement :

1. la base URL ;
2. la clé Bearer ;
3. éventuellement le transport ou l'URL d'upload si le SDK CloudConvert ne permet pas de configurer l'hôte.

Toute différence restante doit être documentée comme écart de compatibilité, avec un exemple de migration minimal.

---

## 15. Phasage du développement

1. **Socle** : Docker, FastAPI, PostgreSQL, Redis, configuration et migrations.
2. **Comptes et interface Web** : utilisateurs, projets, tokens, scopes.
3. **Contrat CloudConvert v2** : jobs, tasks, enveloppes JSON, pagination, erreurs et statuts.
4. **Import/export** : import/upload, import/url, export/url, liens temporaires.
5. **Moteur audio** : FFmpeg, FFprobe, formats, options et validation.
6. **Asynchronisme** : Celery, dépendances de tasks, retries, reprise et webhooks.
7. **Quotas et stockage** : limites, rétention `.env`, nettoyage.
8. **Tests de compatibilité et sécurité** : tests de contrat, charge et isolation.
9. **Livraison** : documentation locale/Debian, Cloudflare Tunnel, sauvegarde et restauration.

---

## 16. Références CloudConvert utilisées

La conception de compatibilité s'appuie sur la documentation officielle CloudConvert API v2 :

- [Introduction API v2](https://cloudconvert.com/docs/getting-started/introduction)
- [Quickstart](https://cloudconvert.com/docs/getting-started/quickstart-guide)
- [Jobs API](https://cloudconvert.com/docs/api-reference/jobs)
- [Tasks API](https://cloudconvert.com/docs/api-reference/tasks)
- [Import files](https://cloudconvert.com/docs/import-export/import-files)
- [Convert files](https://cloudconvert.com/docs/operations/convert-files)

Ces références servent à aligner les conventions et payloads. Elles ne signifient pas que le service auto-hébergé implémente toutes les opérations de CloudConvert.

---

## 17. Résultat attendu

Le résultat sera une API de conversion audio auto-hébergée dont l'interface HTTP reprend les conventions essentielles de CloudConvert v2 : jobs, tasks, imports, conversions, exports, Bearer tokens, statuts, pagination et webhooks.

L'intégration existante devra pouvoir être adaptée principalement par remplacement de la base URL et de la clé API, sous réserve des limites du SDK utilisé et des opérations réellement implémentées.

**Rétention par défaut :** 12 heures pour les fichiers temporaires, finaux et en échec, configurables indépendamment dans `.env`. **Historique :** 90 jours par défaut, indépendamment de la présence des fichiers.


---

## 18. Profil de compatibilité validé sur le service Laravel existant

Le service Laravel `CloudConvertService` fourni comme référence utilise directement CloudConvert API v2 via le client HTTP Laravel, sans SDK officiel. La compatibilité doit donc être testée prioritairement sur les requêtes HTTP réellement émises par ce service.

### 18.1 Flux réel à préserver

1. `POST /v2/jobs` avec les tasks d'import, de conversion et d'export.
2. Lire immédiatement `data.id`, l'identifiant de la task `import/upload` et `data.tasks[].result.form`.
3. Envoyer le fichier source en `multipart/form-data` vers `form.url`, en incluant les champs de `form.parameters` puis le champ fichier nommé `file`.
4. Interroger `GET /v2/jobs/{job_id}?include=tasks`.
5. Si nécessaire, interroger `GET /v2/tasks/{task_id}` pour connaître le statut de l'import et récupérer le formulaire.
6. En cas d'échec d'upload, permettre `POST /v2/tasks/{task_id}/cancel`.
7. À la fin du job, parcourir les tasks `export/url` et lire `task.result.files`.
8. Télécharger chaque résultat via `file.url`.

**Exigence forte :** le formulaire d'upload doit être fourni dans la réponse initiale de création du job, dans `data.tasks[].result.form`, lorsque la task est `import/upload`.

### 18.2 Payload représentatif

Le service Laravel construit une task d'import, une task `convert` par format demandé et une task `export/url` par conversion.

```json
{
  "tasks": {
    "upload-source": {
      "operation": "import/upload"
    },
    "convert-mp3": {
      "operation": "convert",
      "input": "upload-source",
      "output_format": "mp3"
    },
    "export-mp3": {
      "operation": "export/url",
      "input": "convert-mp3"
    },
    "convert-aac": {
      "operation": "convert",
      "input": "upload-source",
      "output_format": "m4a",
      "audio_codec": "aac"
    },
    "export-aac": {
      "operation": "export/url",
      "input": "convert-aac"
    }
  }
}
```

Le nom `convert-aac` est un nom de task choisi par le client : il ne détermine pas l'extension finale. Dans le service fourni, la task nommée `convert-aac` cible `m4a` avec le codec `aac`. Le serveur doit respecter `output_format` et `audio_codec`, et ne pas déduire le format cible du nom de la task.

Le service actuel ne demande que `mp3` et `aac`, avec MP3 et AAC/M4A par défaut si la liste est vide. Cette restriction appartient au client Laravel et ne doit pas limiter l'API auto-hébergée, qui doit accepter tous les formats audio de son catalogue autorisé.

### 18.3 Réponse de création

Le service lit les chemins JSON suivants :

- `data.id` : identifiant du job.
- `data.tasks[]` : liste des tasks.
- `data.tasks[].id` : identifiant de la task d'import.
- `data.tasks[].operation` : identification de `import/upload`.
- `data.tasks[].result.form` : formulaire signé d'upload.
- `data.tasks[].result.form.url` : destination de l'upload.
- `data.tasks[].result.form.parameters` : champs multipart à transmettre.

La réponse initiale doit inclure ces champs dans le cas nominal, sans second appel. Le formulaire doit être limité dans le temps, associé au job, à l'utilisateur et au projet, et protégé contre la réutilisation abusive.

### 18.4 Upload multipart

Le client Laravel :

- reprend chaque entrée de `form.parameters` comme champ multipart ;
- ajoute ensuite un champ fichier nommé exactement `file` ;
- transmet le contenu du fichier et son nom d'origine ;
- effectue le POST sur `form.url`, sans ajouter le Bearer token à cette destination signée.

L'API doit accepter ce flux et répondre en HTTP 2xx lorsque le fichier est effectivement enregistré. Le service Laravel utilise un timeout d'upload pouvant atteindre 600 secondes ; le déploiement doit donc tenir compte des transferts longs et des limites de taille, notamment derrière Cloudflare Tunnel.

### 18.5 Lecture des statuts

Le service appelle :

```http
GET /v2/jobs/{job_id}?include=tasks
Authorization: Bearer API_KEY
```

Il lit `data.status`, `data.tasks[]`, `operation`, `status`, `message` et `code`. Les statuts de job `finished` et `error` sont traités explicitement ; les autres sont considérés comme intermédiaires.

Le service identifie l'import par `operation === "import/upload"` et les exports par `operation === "export/url"`, puis lit le premier élément de `result.files`.

L'API doit exposer les statuts publics `processing`, `finished` et `error`, et les statuts de task `waiting`, `processing`, `finished` et `error`. Les états internes `queued`, `cancelled` et `expired` doivent être mappés de manière stable et documentée. En cas d'échec, la task fautive doit contenir un `message` ou un `code` exploitable, sans exposer de chemins système ou de secrets.

### 18.6 Annulation d'une task

Le service Laravel appelle :

```http
POST /v2/tasks/{task_id}/cancel
Authorization: Bearer API_KEY
```

Cette route doit être prise en charge. Elle doit être idempotente autant que possible et renvoyer un résultat cohérent si la task est déjà terminée ou ne peut plus être annulée. Une task terminée ne doit jamais être présentée comme annulée.

### 18.7 Fichiers exportés

Le service parcourt les tasks `export/url` puis lit :

```json
{
  "result": {
    "files": [
      {
        "filename": "audio.mp3",
        "size": 123456,
        "url": "https://convert.example.com/..."
      }
    ]
  }
}
```

Chaque élément `files[]` doit fournir au minimum `filename`, `size` et `url`. Le client télécharge ensuite `file.url` par une requête HTTP GET distincte. L'URL doit donc être directement téléchargeable sans Bearer token supplémentaire, mais rester opaque, imprévisible, limitée au fichier concerné et expirer avec sa rétention.

Le client actuel télécharge le corps de la réponse avant de l'écrire dans un fichier temporaire. Pour les gros fichiers, une amélioration ultérieure du client pourra utiliser un téléchargement en streaming ; le serveur doit néanmoins supporter les réponses de fichiers volumineux.

### 18.8 Rotation des tokens

Le service Laravel prend en charge plusieurs tokens CloudConvert (`CLOUDCONVERT_TOKEN_0..n-1`) et choisit un token à la création du job. Il conserve l'index du token pour que les lectures et annulations suivantes réutilisent le même compte.

Cette rotation est une logique de répartition de comptes côté client ; elle n'est pas nécessaire au fonctionnement d'une clé unique de notre API. Pour préserver la souplesse de l'application :

- plusieurs API keys locales peuvent être créées ;
- chaque clé est liée à un utilisateur et un projet ;
- chaque clé conserve ses permissions, quotas, expiration et révocation ;
- le client Laravel peut continuer à choisir une clé et mémoriser son index ;
- les quotas de clés différentes ne sont pas fusionnés implicitement.

Le serveur n'a pas besoin de reproduire le round-robin du client.

### 18.9 Configuration Laravel visée

Le client actuel configure une base URI par configuration Laravel. La migration souhaitée consiste à utiliser par exemple :

```dotenv
CLOUDCONVERT_BASE_URI=https://convert.example.com/v2/
CLOUDCONVERT_TOKEN=ac_live_votre_cle_locale
```

Les noms de configuration Laravel peuvent rester inchangés afin de limiter les modifications. Il faudra vérifier la construction des URLs, les slashs finaux et les chemins d'upload.

### 18.10 Tests de contrat spécifiques

Avant de considérer l'API compatible, exécuter un test reprenant le flux réel :

1. Créer un job avec `import/upload`, `convert` MP3, `convert` M4A/AAC et deux `export/url`.
2. Vérifier `data.id`, la task d'import et `result.form` dans la réponse initiale.
3. Envoyer un vrai fichier via le formulaire multipart avec le champ `file`.
4. Lire `GET /v2/tasks/{id}` et vérifier le statut d'import.
5. Lire le job avec `?include=tasks`.
6. Vérifier que les statuts intermédiaires sont acceptés par le client.
7. Vérifier `result.files[0].url`, `filename` et `size` pour chaque export.
8. Télécharger les deux résultats sans Bearer token supplémentaire sur les URLs signées.
9. Vérifier `POST /v2/tasks/{id}/cancel` sur un upload abandonné.
10. Vérifier les erreurs pour token invalide, quota dépassé, upload trop volumineux, format non pris en charge et job inexistant.
11. Rejouer le test avec chacune des clés locales utilisées par la rotation Laravel.

**Critère de livraison :** le service Laravel fourni doit pouvoir exécuter ce scénario en ne modifiant que sa configuration d'URL de base et ses clés API, ou avec des changements localisés explicitement documentés si une différence du protocole est incontournable.
