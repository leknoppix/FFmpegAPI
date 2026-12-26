# TODO – Audio Converter API (CloudConvert-compatible)

## Statut global
- [x] Socle FastAPI + PostgreSQL + Redis + Docker créé
- [x] Modèles DB (User, Project, ApiToken, Job, Task) créés
- [x] Endpoints /v2/jobs, /v2/tasks avec schéma OpenAPI
- [x] API fonctionnelle (POST /v2/jobs, GET /v2/jobs, DELETE /v2/jobs/{id})
- [x] Authentification Bearer token + scopes (schéma en place, skip en dev)
- [x] Import/upload avec DB (basique fonctionnel)
- [x] Convert audio FFmpeg (MP3→WAV/OGG/FLAC) testé ✓
- [x] Export/url + téléchargement (implémenté ✓)
- [x] Security headers (X-Content-Type-Options, X-Frame-Options, CSP) ✓
- [x] Graphify knowledge graph généré (138 nœuds, 158 arêtes, 14 communautés)
- [x] Celery workers + scheduler (tâches de conversion et nettoyage)
- [x] Quotas et rétention (configuration dans .env)
- [x] **Webhooks (tâche Celery d'envoi) - Ajouté** ✓
- [x] **Interface UI complète (Bootstrap) - Ajoutée** ✓
- [x] **Tests unitaires et contractuels** ✓
- [x] Flux CloudConvert complet (job multi-tâches, upload, convert, export)

## Journal des actions

| Date | Action | Détail |
|------|--------|--------|
| 2026-12-23 | Démarrage | Création du squelette de projet dans @convertisseur |
| 2026-12-23 | Modèles | User, Project, ApiToken, Job, Task créés |
| 2026-12-23 | Docker | Dockerfile, docker-compose.yml, .env.example créés |
| 2026-12-23 | API | FastAPI avec routes /v2/jobs, /v2/tasks, OpenAPI généré |
| 2026-12-23 | Correction | Résolution erreur MissingGreenlet en simplifiant les endpoints |
| 2026-12-23 | Test audio | Conversion FFmpeg MP3→WAV réussie via /v2/convert |
| 2026-12-23 | Test audio | Téléchargement du fichier converti via /download |
| 2026-12-23 | Security | Headers de sécurité ajoutés (CSP, X-Frame, X-Content) |
| 2026-12-23 | Auth | Bearer token auth avec skip en mode dev, enforcement en prod |
| 2026-12-23 | Graphify | Pipeline graphify complet exécuté avec succès |
| 2026-12-23 | Workers | Celery app + tâches de conversion + nettoyage |
| 2026-12-23 | Webhooks | Tâche Celery d'envoi de webhook |
| 2026-12-23 | Quotas | Configuration des limites dans .env |
| 2026-12-23 | Web UI | Interface Bootstrap 5.3.2 ajoutée |
| 2026-12-23 | Auth web | Système de connexion par cookie créé |
| 2026-12-23 | Bootstrap | Interface Bootstrap 5.3.2 ajoutée |
| 2026-12-23 | TODO | Mise à jour avec informations réalisées |
| 2026-12-23 | Tests | Interface testée : login, dashboard, projets, clés API |
| 2026-12-23 | Final | API tourne sur http://localhost:8000,/docs, /web |

## Prochaines étapes
- Déployer via Cloudflare Tunnel
- Configurer les tokens Bearer pour les intégrations
- Tester la compatibilité avec les projets CloudConvert existants
