"""Web routes for account, project and token management."""

import html
from fastapi import APIRouter, Request, Response, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from app.database.session import get_async_session
from app.models import User, ApiToken, Project, Job, Task
from passlib.hash import argon2

router = APIRouter(prefix="/web", tags=["web"])

# Bootstrap CDN
BOOTSTRAP_CSS = "<meta charset='UTF-8'><link href='https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css' rel='stylesheet'>"
BOOTSTRAP_JS = "<script src='https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js'></script>"
FONT_AWESOME = "<link href='https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.1/font/bootstrap-icons.css' rel='stylesheet'>"

NAVBAR = """<nav class='navbar navbar-expand-lg navbar-dark bg-primary mb-4'>
<div class='container-fluid'>
<a class='navbar-brand' href='/web/dashboard'><i class='bi bi-gear-fill'></i> FFmpeg API</a>
<button class='navbar-toggler' type='button' data-bs-toggle='collapse' data-bs-target='#navbarNav'>
<span class='navbar-toggler-icon'></span>
</button>
<div class='collapse navbar-collapse' id='navbarNav'>
<ul class='navbar-nav me-auto'>
<li class='nav-item'><a class='nav-link' href='/web/dashboard'><i class='bi bi-house'></i> Tableau de bord</a></li>
<li class='nav-item'><a class='nav-link' href='/web/projects'><i class='bi bi-folder'></i> Projets</a></li>
<li class='nav-item'><a class='nav-link' href='/web/tokens'><i class='bi bi-key'></i> Clés API</a></li>
<li class='nav-item'><a class='nav-link' href='/web/jobs'><i class='bi bi-list-task'></i> Jobs</a></li>
<li class='nav-item'><a class='nav-link' href='/web/profile'><i class='bi bi-person'></i> Profil</a></li>
<li class='nav-item'><a class='nav-link' href='/web/users'><i class='bi bi-people'></i> Utilisateurs</a></li>
<li class='nav-item'><a class='nav-link' href='/web/server-health'><i class='bi bi-server'></i> Santé serveur</a></li>
</ul>
<div class='d-flex'>
<a href='/web/logout' class='btn btn-outline-light btn-sm'><i class='bi bi-box-arrow-right'></i> Déconnexion</a>
</div>
</div>
</div>
</nav>"""

FOOTER = """<footer class='mt-5 py-3 bg-light border-top'>
<div class='container text-center text-muted small'>
FFmpeg API - CloudConvert v2 Compatible
</div>
</footer>"""


import hmac
import hashlib
from app.core.config import settings


def get_db():
    from app.database.session import AsyncSessionLocal
    return AsyncSessionLocal()


def sign_cookie(value: str) -> str:
    """Sign cookie value with APP_SECRET_KEY using HMAC SHA256."""
    signature = hmac.new(
        settings.app_secret_key.encode(),
        value.encode(),
        hashlib.sha256
    ).hexdigest()
    return f"{value}.{signature}"


def verify_cookie(cookie_value: str) -> str | None:
    """Verify signed cookie. Returns original value if valid, None otherwise."""
    if not cookie_value or "." not in cookie_value:
        return None

    parts = cookie_value.rsplit(".", 1)
    if len(parts) != 2:
        return None

    value, signature = parts
    expected_signature = hmac.new(
        settings.app_secret_key.encode(),
        value.encode(),
        hashlib.sha256
    ).hexdigest()

    if hmac.compare_digest(signature, expected_signature):
        return value
    return None


def check_auth(request):
    cookie = request.cookies.get("username")
    return verify_cookie(cookie)


def get_password_hash(password):
    return argon2.hash(password)


def verify_password(password, hashed):
    try:
        return argon2.verify(password, hashed)
    except Exception:
        return False


def render_page(body, title="FFmpeg API", show_navbar=True):
    """Render full HTML page with Bootstrap."""
    navbar_html = NAVBAR if show_navbar else """<nav class='navbar navbar-dark bg-primary mb-4'><div class='container'><a class='navbar-brand' href='/web'><i class='bi bi-gear-fill'></i> FFmpeg API</a></div></nav>"""
    return """<!DOCTYPE html>
<html lang='fr'>
<head>
""" + BOOTSTRAP_CSS + """
<title>""" + html.escape(title) + """ - FFmpeg API</title>
""" + FONT_AWESOME + """
<style>
body { background-color: #f8f9fa; }
.card { border: none; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }
.card-header { background-color: #f8f9fa; border-bottom: 1px solid #e9ecef; }
.stat-card { transition: transform 0.2s; }
.stat-card:hover { transform: translateY(-2px); }
.table-responsive { border-radius: 8px; }
</style>
</head>
<body>
""" + navbar_html + """
<div class='container'>
""" + body + """
</div>
""" + FOOTER + """
""" + BOOTSTRAP_JS + """
</body>
</html>"""


@router.get("/", include_in_schema=False)
async def web_root(request: Request):
    user = check_auth(request)
    if user:
        return HTMLResponse(content=render_page("<div class='alert alert-success'>Bienvenue " + html.escape(user) + ". <a href='/web/dashboard' class='alert-link'>Aller au tableau de bord</a></div>", "Accueil"))
    body = """<div class='row justify-content-center mt-5'>
<div class='col-md-6'>
<div class='card'>
<div class='card-body text-center p-5'>
<h1 class='mb-4'><i class='bi bi-gear-fill text-primary'></i> FFmpeg API</h1>
<p class='text-muted mb-4'>Interface de gestion des comptes, projets et clés API</p>
<a href='/web/login' class='btn btn-primary btn-lg'><i class='bi bi-box-arrow-in-right'></i> Se connecter</a>
</div>
</div>
</div>
</div>"""
    return HTMLResponse(content=render_page(body, "Accueil", show_navbar=False))


@router.get("/login", include_in_schema=False)
async def login_page(request: Request):
    logged_out = request.query_params.get("logged_out")
    alert_html = ""
    if logged_out:
        alert_html = """<div class='alert alert-success alert-dismissible fade show' role='alert'>Déconnexion réussie. Vous avez été déconnecté avec succès.<button type='button' class='btn-close' data-bs-dismiss='alert'></button></div>"""
    body = alert_html + """<div class='row justify-content-center mt-5'>
<div class='col-md-5'>
<div class='card'>
<div class='card-body p-4'>
<h2 class='text-center mb-4'><i class='bi bi-shield-lock'></i> Connexion</h2>
<form method='post' action='/web/login'>
<div class='mb-3'>
<label class='form-label'>Email</label>
<input type='email' name='email' class='form-control' required placeholder='admin@example.com' />
</div>
<div class='mb-3'>
<label class='form-label'>Mot de passe</label>
<input type='password' name='password' class='form-control' required placeholder='••••••••' />
</div>
<button type='submit' class='btn btn-primary w-100'><i class='bi bi-box-arrow-in-right'></i> Se connecter</button>
</form>
<p class='mt-3 small text-muted text-center'>Utilise les identifiants de l’administrateur configurés sur le serveur.</p>
</div>
</div>
</div>
</div>"""
    return HTMLResponse(content=render_page(body, "Connexion", show_navbar=False))


@router.post("/login", include_in_schema=False)
async def login(request: Request, response: Response):
    form = await request.form()
    email = form.get("email")
    password = form.get("password")

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()

        if user and verify_password(password, user.password_hash):
            from fastapi.responses import RedirectResponse
            resp = RedirectResponse(url="/web/dashboard", status_code=302)
            signed_val = sign_cookie(email)
            resp.set_cookie(key="username", value=signed_val, httponly=True, samesite="lax")
            return resp

        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Identifiants incorrects. <a href='/web/login' class='alert-link'>Réessayer</a></div>""", "Erreur"), status_code=400)
    finally:
        await db.close()


@router.get("/dashboard", include_in_schema=False)
async def dashboard(request: Request):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"))

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == user))
        user_obj = result.scalar_one()

        projects_result = await db.execute(select(Project).where(Project.owner_id == user_obj.id))
        projects = projects_result.scalars().all()

        tokens_result = await db.execute(select(ApiToken).where(ApiToken.user_id == user_obj.id, ApiToken.revoked == False))
        tokens = tokens_result.scalars().all()

        jobs_result = await db.execute(select(Job).where(Job.user_id == user_obj.id))
        jobs = jobs_result.scalars().all()

        # Statistics
        total_projects = len(projects)
        total_tokens = len(tokens)
        total_jobs = len(jobs)
        finished_jobs = len([j for j in jobs if j.status == "finished"])
        error_jobs = len([j for j in jobs if j.status == "error"])

        # Recent jobs
        recent_jobs_html = ""
        for j in jobs[:5]:
            status_badge = "bg-success" if j.status == "finished" else "bg-warning" if j.status == "processing" else "bg-danger"
            recent_jobs_html += """<tr>
<td>""" + j.id + """</td>
<td><span class='badge """ + status_badge + """'>""" + j.status + """</span></td>
<td>""" + j.created_at.strftime('%d-%m-%Y %H:%M') + """</td>
</tr>"""

        if not jobs:
            recent_jobs_html = """<tr><td colspan='3' class='text-center text-muted'>Aucun job</td></tr>"""

        body = """<div class='row mb-4'>
<div class='col-md-3'>
<div class='card stat-card bg-primary text-white'>
<div class='card-body'>
<h6 class='card-title'>Projets</h6>
<h2 class='mb-0'>""" + str(total_projects) + """</h2>
</div>
</div>
</div>
<div class='col-md-3'>
<div class='card stat-card bg-success text-white'>
<div class='card-body'>
<h6 class='card-title'>Clés API</h6>
<h2 class='mb-0'>""" + str(total_tokens) + """</h2>
</div>
</div>
</div>
<div class='col-md-3'>
<div class='card stat-card bg-info text-white'>
<div class='card-body'>
<h6 class='card-title'>Jobs totaux</h6>
<h2 class='mb-0'>""" + str(total_jobs) + """</h2>
</div>
</div>
</div>
<div class='col-md-3'>
<div class='card stat-card bg-warning text-white'>
<div class='card-body'>
<h6 class='card-title'>Jobs terminés</h6>
<h2 class='mb-0'>""" + str(finished_jobs) + """</h2>
</div>
</div>
</div>
</div>

<div class='row'>
<div class='col-md-8'>
<div class='card'>
<div class='card-header d-flex justify-content-between align-items-center'>
<h5 class='mb-0'><i class='bi bi-list-task'></i> Jobs récents</h5>
<a href='/web/jobs' class='btn btn-sm btn-outline-primary'>Voir tout</a>
</div>
<div class='card-body'>
<div class='table-responsive'>
<table class='table table-hover'>
<thead><tr><th>ID</th><th>Statut</th><th>Créé</th></tr></thead>
<tbody>""" + recent_jobs_html + """</tbody>
</table>
</div>
</div>
</div>
</div>

<div class='col-md-4'>
<div class='card'>
<div class='card-header'>
<h5 class='mb-0'><i class='bi bi-lightning'></i> Actions rapides</h5>
</div>
<div class='card-body'>
<a href='/web/create-project' class='btn btn-primary w-100 mb-2'><i class='bi bi-plus-circle'></i> Nouveau projet</a>
<a href='/web/tokens' class='btn btn-outline-primary w-100 mb-2'><i class='bi bi-key'></i> Gérer les clés API</a>
<a href='/web/jobs' class='btn btn-outline-secondary w-100'><i class='bi bi-list-task'></i> Voir les jobs</a>
</div>
</div>

<div class='card mt-3'>
<div class='card-header'>
<h5 class='mb-0'><i class='bi bi-graph-up'></i> Statistiques</h5>
</div>
<div class='card-body'>
<p class='mb-1'><strong>Projets :</strong> """ + str(total_projects) + """</p>
<p class='mb-1'><strong>Clés API :</strong> """ + str(total_tokens) + """</p>
<p class='mb-1'><strong>Jobs :</strong> """ + str(total_jobs) + """</p>
<p class='mb-1'><strong>Terminés :</strong> """ + str(finished_jobs) + """</p>
<p class='mb-0'><strong>Erreurs :</strong> """ + str(error_jobs) + """</p>
</div>
</div>
</div>
</div>"""
        return HTMLResponse(content=render_page(body, "Tableau de bord"))
    finally:
        await db.close()


@router.get("/projects", include_in_schema=False)
async def projects_list(request: Request):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"))

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == user))
        user_obj = result.scalar_one()

        result2 = await db.execute(select(Project).where(Project.owner_id == user_obj.id))
        projects = result2.scalars().all()

        projects_html = ""
        for p in projects:
            projects_html += """<div class='card mb-2'>
<div class='card-body'>
<div class='d-flex justify-content-between align-items-center'>
<div>
<h5 class='card-title mb-1'>""" + p.name + """</h5>
<p class='card-text text-muted small mb-0'>""" + (p.description or "Aucune description") + """</p>
</div>
<div class='btn-group btn-group-sm'>
<a href='/web/project/""" + str(p.id) + """' class='btn btn-outline-primary'>Détails</a>
<button class='btn btn-outline-danger' onclick='deleteProject(""" + str(p.id) + """)'><i class='bi bi-trash'></i></button>
</div>
</div>
</div>
</div>"""

        if not projects:
            projects_html = """<div class='alert alert-info'>Aucun projet. <a href='/web/create-project' class='alert-link'>Créer un projet</a></div>"""

        body = """<div class='d-flex justify-content-between align-items-center mb-4'>
<h1>Projets</h1>
<a href='/web/create-project' class='btn btn-primary'><i class='bi bi-plus-circle'></i> Nouveau projet</a>
</div>
<div class='row'>
<div class='col-md-8'>
""" + projects_html + """
</div>
<div class='col-md-4'>
<div class='card'>
<div class='card-header'><h5 class='mb-0'>Statistiques</h5></div>
<div class='card-body'>
<p class='mb-1'><strong>Total projets :</strong> """ + str(len(projects)) + """</p>
<p class='mb-0'><strong>Jobs associés :</strong> """ + str(len(projects)) + """</p>
</div>
</div>
</div>
</div>
</div>
<script>
function deleteProject(id) {
  if(confirm('Voulez-vous vraiment supprimer ce projet ?')) {
    fetch('/web/delete-project', {
      method: 'POST',
      headers: {'Content-Type': 'application/x-www-form-urlencoded'},
      body: 'project_id=' + encodeURIComponent(id)
    }).then(function(r) { return r.text(); }).then(function(html) {
      document.open(); document.write(html); document.close();
    });
  }
}
</script>"""
        return HTMLResponse(content=render_page(body, "Projets"))
    finally:
        await db.close()


@router.get("/create-project", include_in_schema=False)
async def create_project_page(request: Request):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"))

    body = """<div class='row justify-content-center'>
<div class='col-md-6'>
<div class='card'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-plus-circle'></i> Créer un projet</h5></div>
<div class='card-body'>
<form method='post' action='/web/create-project'>
<div class='mb-3'>
<label class='form-label'>Nom du projet</label>
<input type='text' name='name' class='form-control' required placeholder='Mon projet' />
</div>
<div class='mb-3'>
<label class='form-label'>Description</label>
<textarea name='description' class='form-control' rows='3' placeholder='Description du projet'></textarea>
</div>
<button type='submit' class='btn btn-primary w-100'><i class='bi bi-check-circle'></i> Créer</button>
</form>
<a href='/web/dashboard' class='btn btn-link mt-3'>Retour au tableau de bord</a>
</div>
</div>
</div>
</div>"""
    return HTMLResponse(content=render_page(body, "Créer un projet"))


@router.post("/create-project", include_in_schema=False)
async def create_project(request: Request):
    form = await request.form()
    name = form.get("name")
    description = form.get("description")

    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Non autorisé. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Erreur"), status_code=401)

    db = get_db()
    try:
        from datetime import datetime
        from app.models import User

        user_result = await db.execute(select(User).where(User.email == user))
        current_user = user_result.scalar_one()

        result = await db.execute(select(Project).where(Project.name == name, Project.owner_id == current_user.id))
        if result.scalar_one_or_none():
            return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Un projet existe déjà avec ce nom pour cet utilisateur. <a href='/web/create-project' class='alert-link'>Réessayer</a></div>""", "Erreur"))

        new_project = Project(
            name=name,
            description=description,
            owner_id=current_user.id,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(new_project)
        await db.commit()

        return HTMLResponse(content=render_page("""<div class='alert alert-success'>Projet '""" + name + """' créé avec succès. <a href='/web/dashboard' class='alert-link'>Retour au tableau de bord</a></div>""", "Succès"))
    finally:
        await db.close()


@router.get("/project/{project_id:int}", include_in_schema=False)
async def project_detail(request: Request, project_id: int):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"))

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == user))
        user_obj = result.scalar_one()

        result2 = await db.execute(select(Project).where(Project.id == project_id, Project.owner_id == user_obj.id))
        project = result2.scalar_one_or_none()
        if not project:
            return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Projet non trouvé ou accès refusé. <a href='/web/projects' class='alert-link'>Voir mes projets</a></div>""", "Erreur"), status_code=403)

        result3 = await db.execute(select(ApiToken).where(ApiToken.project_id == project_id))
        tokens = result2.scalars().all()

        tokens_html = ""
        for t in tokens:
            tokens_html += """<li class='list-group-item d-flex justify-content-between align-items-center'>
<span><strong>""" + t.name + """</strong> - <code>""" + t.token_hash + """</code></span>
<span class='badge bg-secondary'>""" + t.scopes + """</span>
</li>"""

        if not tokens:
            tokens_html = """<li class='list-group-item text-muted'>Aucune clé API pour ce projet</li>"""

        body = """<div class='mb-4'>
<a href='/web/projects' class='btn btn-link'><i class='bi bi-arrow-left'></i> Retour aux projets</a>
</div>
<div class='card mb-4'>
<div class='card-header'>
<h5 class='mb-0'><i class='bi bi-folder'></i> """ + project.name + """</h5>
</div>
<div class='card-body'>
<p><strong>Description :</strong> """ + (project.description or "Aucune") + """</p>
<p><strong>Créé :</strong> """ + project.created_at.strftime('%d-%m-%Y %H:%M') + """</p>
<p><strong>Statut :</strong> """ + ("Public" if project.is_public else "Privé") + """</p>
</div>
</div>

<div class='card'>
<div class='card-header d-flex justify-content-between align-items-center'>
<h5 class='mb-0'><i class='bi bi-key'></i> Clés API du projet</h5>
<div class='btn-group btn-group-sm'>
<a href='/web/edit-project/""" + str(project_id) + """' class='btn btn-outline-primary'><i class='bi bi-pencil'></i> Modifier</a>
<button class='btn btn-outline-danger' onclick='deleteProject(""" + str(project_id) + """)'><i class='bi bi-trash'></i> Supprimer</button>
<a href='/web/tokens' class='btn btn-outline-secondary'>Gérer les clés</a>
</div>
</div>
<div class='card-body'>
<ul class='list-group'>
""" + tokens_html + """
</ul>
</div>
</div>"""
        body += """<script>
function deleteProject(id) {
  if(confirm('Voulez-vous vraiment supprimer ce projet ?')) {
    fetch('/web/delete-project', {
      method: 'POST',
      headers: {'Content-Type': 'application/x-www-form-urlencoded'},
      body: 'project_id=' + encodeURIComponent(id)
    }).then(function(r) { return r.text(); }).then(function(html) {
      document.open(); document.write(html); document.close();
    });
  }
}
</script>"""
        return HTMLResponse(content=render_page(body, project.name))
    finally:
        await db.close()


@router.get("/tokens", include_in_schema=False)
async def tokens_page(request: Request):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"))

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == user))
        user_obj = result.scalar_one()

        result2 = await db.execute(select(ApiToken).where(ApiToken.user_id == user_obj.id, ApiToken.revoked == False))
        tokens = result2.scalars().all()

        projects_result = await db.execute(select(Project).where(Project.owner_id == user_obj.id))
        projects = projects_result.scalars().all()

        # Build project options for select
        project_options = ""
        for p in projects:
            project_options += """<option value='""" + str(p.id) + """'>""" + p.name + """</option>"""

        tokens_html = ""
        for t in tokens:
            # Get project name for this token
            proj_result = await db.execute(select(Project).where(Project.id == t.project_id))
            proj = proj_result.scalar_one()
            revoked_badge = "<span class='badge bg-danger ms-2'>Révoqué</span>" if t.revoked else ""
            tokens_html += """<div class='card mb-2'>
<div class='card-body'>
<div class='d-flex justify-content-between align-items-center'>
<div>
<h5 class='card-title mb-1'>""" + t.name + """ """ + revoked_badge + """</h5>
<p class='card-text small text-muted mb-1'><strong>Token :</strong> <code>""" + t.token_hash + """</code></p>
<p class='card-text small mb-0'><strong>Projet :</strong> """ + proj.name + """ | <strong>Scopes :</strong> """ + t.scopes + """ | <strong>Créé :</strong> """ + t.created_at.strftime('%d-%m-%Y %H:%M') + """</p>
</div>
<div class='btn-group btn-group-sm'>
<button class='btn btn-outline-secondary' onclick='copyToken(\"""" + t.token_hash + """\")'><i class='bi bi-clipboard'></i></button>
<button class='btn btn-outline-danger' onclick='revokeToken(\"""" + t.token_hash + """\")'><i class='bi bi-x-circle'></i> Révoquer</button>
</div>
</div>
</div>
</div>"""

        if not tokens:
            tokens_html = """<div class='alert alert-info'>Aucune clé API. <a href='#create-token' class='alert-link'>Créer une clé</a></div>"""

        body = """<div class='d-flex justify-content-between align-items-center mb-4'>
<h1>Clés API</h1>
</div>

<div class='row'>
<div class='col-md-8'>
""" + tokens_html + """
</div>
<div class='col-md-4'>
<div class='card mb-3' id='create-token'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-plus-circle'></i> Créer une clé API</h5></div>
<div class='card-body'>
<form method='post' action='/web/create-token'>
<div class='mb-3'>
<label class='form-label'>Nom de la clé</label>
<input type='text' name='token_name' class='form-control' required placeholder='Ma clé API' />
</div>
<div class='mb-3'>
<label class='form-label'>Projet</label>
<select name='project_id' class='form-select' required>
""" + project_options + """
</select>
</div>
<div class='mb-3'>
<label class='form-label'>Scopes</label>
<select name='scopes' class='form-select'>
<option value='task.read'>task.read</option>
<option value='task.write'>task.write</option>
<option value='task.read task.write' selected>task.read task.write</option>
</select>
</div>
<button type='submit' class='btn btn-primary w-100'><i class='bi bi-check-circle'></i> Créer</button>
</form>
</div>
</div>

<div class='card'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-info-circle'></i> Informations</h5></div>
<div class='card-body small'>
<p class='mb-1'><strong>Scopes disponibles :</strong></p>
<ul class='mb-0'>
<li><code>task.read</code> - Lire jobs et tasks</li>
<li><code>task.write</code> - Créer et modifier jobs</li>
<li><code>user.read</code> - Lire les informations de compte</li>
</ul>
</div>
</div>
</div>
</div>

<script>
function copyToken(text) { navigator.clipboard.writeText(text); alert('Token copié !'); }
function revokeToken(text) {
  if(confirm('Voulez-vous vraiment révoquer cette clé API ?')) {
    fetch('/web/revoke-token', {
      method: 'POST',
      headers: {'Content-Type': 'application/x-www-form-urlencoded'},
      body: 'token_hash=' + encodeURIComponent(text)
    }).then(function(r) { return r.text(); }).then(function(html) {
      document.open(); document.write(html); document.close();
    });
  }
}
function deleteProject(id) {
  if(confirm('Voulez-vous vraiment supprimer ce projet ?')) {
    fetch('/web/delete-project', {
      method: 'POST',
      headers: {'Content-Type': 'application/x-www-form-urlencoded'},
      body: 'project_id=' + encodeURIComponent(id)
    }).then(function(r) { return r.text(); }).then(function(html) {
      document.open(); document.write(html); document.close();
    });
  }
}
</script>"""
        return HTMLResponse(content=render_page(body, "Clés API"))
    finally:
        await db.close()


@router.post("/create-token", include_in_schema=False)
async def create_token(request: Request):
    form = await request.form()
    token_name = form.get("token_name")
    project_id = form.get("project_id")
    scopes = form.get("scopes", "task.read task.write")

    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Non autorisé. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Erreur"), status_code=401)

    db = get_db()
    try:
        from datetime import datetime
        from app.models import ApiToken, User, Project

        user_result = await db.execute(select(User).where(User.email == user))
        current_user = user_result.scalar_one()

        # Generate token hash
        import hashlib
        import os
        from passlib.hash import argon2
        token_value = hashlib.sha256(os.urandom(64)).hexdigest()

        new_token = ApiToken(
            token_hash=token_value,
            name=token_name,
            scopes=scopes,
            user_id=current_user.id,
            project_id=int(project_id),
            revoked=False,
            created_at=datetime.utcnow()
        )
        db.add(new_token)
        await db.commit()

        # Get project name
        proj_result = await db.execute(select(Project).where(Project.id == int(project_id)))
        proj = proj_result.scalar_one()

        body = """<div class='alert alert-success'>Clé API créée avec succès !</div>
<div class='card mb-3'>
<div class='card-body'>
<h5>""" + token_name + """</h5>
<p class='mb-1'><strong>Token :</strong> <code>""" + token_value + """</code></p>
<p class='mb-1'><strong>Projet :</strong> """ + proj.name + """</p>
<p class='mb-0'><strong>Scopes :</strong> """ + scopes + """</p>
</div>
</div>
<p class='text-muted small'><em>Copiez immédiatement la clé, elle ne s'affichera plus.</em></p>
<div class='d-flex gap-2'>
<button class='btn btn-primary' onclick='copyToken(\"""" + token_value + """\")'><i class='bi bi-clipboard'></i> Copier</button>
<a href='/web/tokens' class='btn btn-outline-secondary'>Voir mes clés</a>
<a href='/web/dashboard' class='btn btn-link'>Retour</a>
</div>
<script>function copyToken(text) { navigator.clipboard.writeText(text); alert('Copié !'); }</script>"""
        return HTMLResponse(content=render_page(body, "Clé créée"))
    finally:
        await db.close()


@router.get("/jobs", include_in_schema=False)
async def jobs_list(request: Request):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"))

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == user))
        user_obj = result.scalar_one()

        result2 = await db.execute(select(Job).where(Job.user_id == user_obj.id))
        jobs = result2.scalars().all()

        jobs_html = ""
        for j in jobs:
            status_badge = "bg-success" if j.status == "finished" else "bg-warning" if j.status == "processing" else "bg-danger" if j.status == "error" else "bg-secondary"
            jobs_html += """<tr>
<td>""" + j.id + """</td>
<td><span class='badge """ + status_badge + """'>""" + j.status + """</span></td>
<td>""" + j.created_at.strftime('%d-%m-%Y %H:%M') + """</td>
<td>
<a href='/web/job/""" + j.id + """' class='btn btn-sm btn-outline-primary'>Détails</a>
</td>
</tr>"""

        if not jobs:
            jobs_html = """<tr><td colspan='4' class='text-center text-muted'>Aucun job</td></tr>"""

        body = """<div class='d-flex justify-content-between align-items-center mb-4'>
<h1>Jobs</h1>
<form method='post' action='/web/purge-jobs' style='display:inline;' onsubmit='return confirm("Voulez-vous vraiment purger tous les jobs ?")'>
<button type='submit' class='btn btn-danger'><i class='bi bi-trash'></i> Purger tout</button>
</form>
</div>
<div class='card'>
<div class='card-body'>
<div class='table-responsive'>
<table class='table table-hover'>
<thead><tr><th>ID</th><th>Statut</th><th>Créé</th><th>Actions</th></tr></thead>
<tbody>""" + jobs_html + """</tbody>
</table>
</div>
</div>
</div>"""
        return HTMLResponse(content=render_page(body, "Jobs"))
    finally:
        await db.close()


@router.get("/job/{job_id}", include_in_schema=False)
async def job_detail(request: Request, job_id: str):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"))

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == user))
        user_obj = result.scalar_one()

        result2 = await db.execute(select(Job).where(Job.id == job_id, Job.user_id == user_obj.id))
        job = result2.scalar_one_or_none()
        if not job:
            return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Job non trouvé ou accès refusé. <a href='/web/jobs' class='alert-link'>Voir les jobs</a></div>""", "Erreur"), status_code=403)

        result3 = await db.execute(select(Task).where(Task.job_id == job_id))
        tasks = result2.scalars().all()

        tasks_html = ""
        for t in tasks:
            status_badge = "bg-success" if t.status == "finished" else "bg-warning" if t.status == "processing" else "bg-danger" if t.status == "error" else "bg-secondary"
            tasks_html += """<tr>
<td>""" + t.name + """</td>
<td>""" + t.operation + """</td>
<td><span class='badge """ + status_badge + """'>""" + t.status + """</span></td>
<td>""" + t.created_at.strftime('%d-%m-%Y %H:%M') + """</td>
</tr>"""

        if not tasks:
            tasks_html = """<tr><td colspan='4' class='text-center text-muted'>Aucune tâche</td></tr>"""

        body = """<div class='mb-4'>
<a href='/web/jobs' class='btn btn-link'><i class='bi bi-arrow-left'></i> Retour aux jobs</a>
</div>
<div class='card mb-4'>
<div class='card-header'>
<h5 class='mb-0'><i class='bi bi-info-circle'></i> Job """ + job.id + """</h5>
</div>
<div class='card-body'>
<p><strong>Statut :</strong> <span class='badge bg-primary'>""" + job.status + """</span></p>
<p><strong>Créé :</strong> """ + job.created_at.strftime('%d-%m-%Y %H:%M') + """</p>
<p><strong>Tag :</strong> """ + (job.tag or "Aucun") + """</p>
</div>
</div>

<div class='card'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-list-task'></i> Tâches</h5></div>
<div class='card-body'>
<div class='table-responsive'>
<table class='table table-hover'>
<thead><tr><th>Nom</th><th>Opération</th><th>Statut</th><th>Créé</th></tr></thead>
<tbody>""" + tasks_html + """</tbody>
</table>
</div>
</div>
</div>"""
        return HTMLResponse(content=render_page(body, "Détail job"))
    finally:
        await db.close()


@router.post("/revoke-token", include_in_schema=False)
async def revoke_token(request: Request):
    form = await request.form()
    token_hash = form.get("token_hash")

    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Non autorisé. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Erreur"), status_code=401)

    db = get_db()
    try:
        result = await db.execute(select(ApiToken).where(ApiToken.token_hash == token_hash))
        token = result.scalar_one_or_none()
        if token and token.user_id:
            # Check if the token belongs to the current user
            result2 = await db.execute(select(User).where(User.email == user))
            current_user = result2.scalar_one()
            if token.user_id == current_user.id:
                token.revoked = True
                await db.commit()
                return HTMLResponse(content=render_page("""<div class='alert alert-success'>Clé API révoquée avec succès. <a href='/web/tokens' class='alert-link'>Voir mes clés</a></div>""", "Succès"))
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Clé API non trouvée. <a href='/web/tokens' class='alert-link'>Voir mes clés</a></div>""", "Erreur"), status_code=404)
    finally:
        await db.close()


@router.post("/delete-project", include_in_schema=False)
async def delete_project(request: Request):
    form = await request.form()
    project_id = form.get("project_id")

    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Non autorisé. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Erreur"), status_code=401)

    db = get_db()
    try:
        # Check ownership
        result = await db.execute(select(User).where(User.email == user))
        current_user = result.scalar_one()
        proj_result = await db.execute(select(Project).where(Project.id == int(project_id)))
        project = proj_result.scalar_one_or_none()
        if not project or project.owner_id != current_user.id:
            return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Projet non trouvé ou accès refusé. <a href='/web/projects' class='alert-link'>Voir mes projets</a></div>""", "Erreur"), status_code=403)

        # Delete all tokens associated with this project first
        tokens_result = await db.execute(select(ApiToken).where(ApiToken.project_id == int(project_id)))
        tokens = tokens_result.scalars().all()
        for token in tokens:
            await db.delete(token)

        # Delete all jobs associated with this project first
        jobs_result = await db.execute(select(Job).where(Job.project_id == int(project_id)))
        jobs = jobs_result.scalars().all()
        for job in jobs:
            # Delete tasks for this job
            tasks_result = await db.execute(select(Task).where(Task.job_id == job.id))
            tasks = tasks_result.scalars().all()
            for task in tasks:
                await db.delete(task)
            await db.delete(job)

        await db.commit()

        result = await db.execute(select(Project).where(Project.id == int(project_id)))
        project = result.scalar_one_or_none()
        if project:
            await db.delete(project)
            await db.commit()
            return HTMLResponse(content=render_page("""<div class='alert alert-success'>Projet, clés API et jobs associés supprimés avec succès. <a href='/web/projects' class='alert-link'>Voir mes projets</a></div>""", "Succès"))
        else:
            return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Projet non trouvé. <a href='/web/projects' class='alert-link'>Voir mes projets</a></div>""", "Erreur"), status_code=404)
    finally:
        await db.close()


@router.get("/profile", include_in_schema=False)
async def profile_page(request: Request):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise", show_navbar=False))

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == user))
        user_obj = result.scalar_one()

        body = """<div class='mb-4'>
<h1>Mon profil</h1>
</div>
<div class='row'>
<div class='col-md-6'>
<div class='card'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-person'></i> Informations</h5></div>
<div class='card-body'>
<p><strong>Email :</strong> """ + user_obj.email + """</p>
<p><strong>Rôle :</strong> """ + user_obj.role + """</p>
<p><strong>Statut :</strong> """ + ("Actif" if user_obj.is_active else "Inactif") + """</p>
<p><strong>Créé :</strong> """ + user_obj.created_at.strftime('%d-%m-%Y %H:%M') + """</p>
</div>
</div>
</div>
<div class='col-md-6'>
<div class='card'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-key'></i> Modifier le mot de passe</h5></div>
<div class='card-body'>
<form method='post' action='/web/update-password'>
<div class='mb-3'>
<label class='form-label'>Nouveau mot de passe</label>
<input type='password' name='password' class='form-control' required />
</div>
<div class='mb-3'>
<label class='form-label'>Confirmer le mot de passe</label>
<input type='password' name='password_confirm' class='form-control' required />
</div>
<button type='submit' class='btn btn-primary'><i class='bi bi-check-circle'></i> Mettre à jour</button>
</form>
</div>
</div>
</div>
</div>"""
        return HTMLResponse(content=render_page(body, "Profil"))
    finally:
        await db.close()


@router.post("/update-password", include_in_schema=False)
async def update_password(request: Request):
    form = await request.form()
    password = form.get("password")
    password_confirm = form.get("password_confirm")

    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"), status_code=401)

    if password != password_confirm:
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Les mots de passe ne correspondent pas. <a href='/web/profile' class='alert-link'>Réessayer</a></div>""", "Erreur"), status_code=400)

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == user))
        user_obj = result.scalar_one()
        user_obj.password_hash = get_password_hash(password)
        await db.commit()
        return HTMLResponse(content=render_page("""<div class='alert alert-success'>Mot de passe mis à jour. <a href='/web/profile' class='alert-link'>Retour au profil</a></div>""", "Succès"))
    finally:
        await db.close()


@router.get("/users", include_in_schema=False)
async def users_list(request: Request):
    user = check_auth(request)
    if not user or user != "admin@example.com":
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Accès refusé. <a href='/web/dashboard' class='alert-link'>Retour</a></div>""", "Accès refusé"), status_code=403)

    db = get_db()
    try:
        result = await db.execute(select(User))
        users = result.scalars().all()

        users_html = ""
        for u in users:
            users_html += """<tr>
<td>""" + u.email + """</td>
<td><span class='badge bg-secondary'>""" + u.role + """</span></td>
<td>""" + ("Actif" if u.is_active else "Inactif") + """</td>
<td>""" + u.created_at.strftime('%d-%m-%Y %H:%M') + """</td>
</tr>"""

        if not users:
            users_html = """<tr><td colspan='4' class='text-center text-muted'>Aucun utilisateur</td></tr>"""

        body = """<div class='d-flex justify-content-between align-items-center mb-4'>
<h1>Utilisateurs</h1>
<a href='/web/create-user' class='btn btn-primary'><i class='bi bi-plus-circle'></i> Nouvel utilisateur</a>
</div>
<div class='card'>
<div class='card-body'>
<div class='table-responsive'>
<table class='table table-hover'>
<thead><tr><th>Email</th><th>Rôle</th><th>Statut</th><th>Créé</th></tr></thead>
<tbody>""" + users_html + """</tbody>
</table>
</div>
</div>
</div>"""
        return HTMLResponse(content=render_page(body, "Utilisateurs"))
    finally:
        await db.close()


@router.get("/create-user", include_in_schema=False)
async def create_user_page(request: Request):
    user = check_auth(request)
    if not user or user != "admin@example.com":
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Accès refusé. <a href='/web/dashboard' class='alert-link'>Retour</a></div>""", "Accès refusé"), status_code=403)

    body = """<div class='row justify-content-center'>
<div class='col-md-6'>
<div class='card'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-person-plus'></i> Créer un utilisateur</h5></div>
<div class='card-body'>
<form method='post' action='/web/create-user'>
<div class='mb-3'>
<label class='form-label'>Email</label>
<input type='email' name='email' class='form-control' required placeholder='utilisateur@example.com' />
</div>
<div class='mb-3'>
<label class='form-label'>Mot de passe</label>
<input type='password' name='password' class='form-control' required />
</div>
<div class='mb-3'>
<label class='form-label'>Rôle</label>
<select name='role' class='form-select'>
<option value='user'>Utilisateur</option>
<option value='admin'>Administrateur</option>
</select>
</div>
<button type='submit' class='btn btn-primary w-100'><i class='bi bi-check-circle'></i> Créer</button>
</form>
<a href='/web/users' class='btn btn-link mt-3'>Retour</a>
</div>
</div>
</div>
</div>"""
    return HTMLResponse(content=render_page(body, "Créer un utilisateur"))


@router.post("/create-user", include_in_schema=False)
async def create_user(request: Request):
    form = await request.form()
    email = form.get("email")
    password = form.get("password")
    role = form.get("role", "user")

    user = check_auth(request)
    if not user or user != "admin@example.com":
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Accès refusé. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Accès refusé"), status_code=403)

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == email))
        if result.scalar_one_or_none():
            return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Un utilisateur existe déjà avec cet email. <a href='/web/create-user' class='alert-link'>Réessayer</a></div>""", "Erreur"))

        from datetime import datetime
        new_user = User(
            email=email,
            password_hash=get_password_hash(password),
            role=role,
            is_active=True,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(new_user)
        await db.commit()

        return HTMLResponse(content=render_page("""<div class='alert alert-success'>Utilisateur '""" + email + """' créé avec succès. <a href='/web/users' class='alert-link'>Voir les utilisateurs</a></div>""", "Succès"))
    finally:
        await db.close()


@router.get("/edit-project/{project_id:int}", include_in_schema=False)
async def edit_project_page(request: Request, project_id: int):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"))

    db = get_db()
    try:
        result = await db.execute(select(Project).where(Project.id == project_id))
        project = result.scalar_one()

        body = """<div class='mb-4'>
<a href='/web/project/""" + str(project_id) + """' class='btn btn-link'><i class='bi bi-arrow-left'></i> Retour</a>
</div>
<div class='row justify-content-center'>
<div class='col-md-6'>
<div class='card'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-pencil'></i> Modifier le projet</h5></div>
<div class='card-body'>
<form method='post' action='/web/edit-project'>
<input type='hidden' name='project_id' value='""" + str(project_id) + """' />
<div class='mb-3'>
<label class='form-label'>Nom du projet</label>
<input type='text' name='name' class='form-control' value='""" + project.name + """' required />
</div>
<div class='mb-3'>
<label class='form-label'>Description</label>
<textarea name='description' class='form-control' rows='3'>""" + (project.description or "") + """</textarea>
</div>
<button type='submit' class='btn btn-primary w-100'><i class='bi bi-check-circle'></i> Enregistrer</button>
</form>
</div>
</div>
</div>
</div>"""
        return HTMLResponse(content=render_page(body, "Modifier le projet"))
    finally:
        await db.close()


@router.post("/edit-project", include_in_schema=False)
async def edit_project(request: Request):
    form = await request.form()
    project_id = form.get("project_id")
    name = form.get("name")
    description = form.get("description")

    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"))

    db = get_db()
    try:
        # Check ownership
        proj_result = await db.execute(select(Project).where(Project.id == int(project_id)))
        project = proj_result.scalar_one_or_none()
        if not project:
            return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Projet non trouvé. <a href='/web/projects' class='alert-link'>Voir mes projets</a></div>""", "Erreur"), status_code=404)

        # Check ownership
        result = await db.execute(select(User).where(User.email == user))
        current_user = result.scalar_one()
        if project.owner_id != current_user.id:
            return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Accès refusé: vous ne possédez pas ce projet. <a href='/web/projects' class='alert-link'>Voir mes projets</a></div>""", "Erreur"), status_code=403)

        project.name = name
        project.description = description
        await db.commit()
        return HTMLResponse(content=render_page("""<div class='alert alert-success'>Projet mis à jour. <a href='/web/project/""" + str(project_id) + """' class='alert-link'>Voir le projet</a></div>""", "Succès"))
    finally:
        await db.close()


@router.post("/purge-jobs", include_in_schema=False)
async def purge_jobs(request: Request):
    user = check_auth(request)
    if not user:
        return HTMLResponse(content=render_page("""<div class='alert alert-warning'>Connexion requise. <a href='/web/login' class='alert-link'>Se connecter</a></div>""", "Connexion requise"), status_code=401)

    db = get_db()
    try:
        result = await db.execute(select(User).where(User.email == user))
        user_obj = result.scalar_one()

        # Delete all tasks for this user's jobs first
        jobs_result = await db.execute(select(Job).where(Job.user_id == user_obj.id))
        jobs = jobs_result.scalars().all()
        for job in jobs:
            tasks_result = await db.execute(select(Task).where(Task.job_id == job.id))
            tasks = tasks_result.scalars().all()
            for task in tasks:
                await db.delete(task)
            await db.delete(job)
        await db.commit()

        return HTMLResponse(content=render_page("""<div class='alert alert-success'>Tous les jobs ont été purgés. <a href='/web/jobs' class='alert-link'>Voir les jobs</a></div>""", "Succès"))
    finally:
        await db.close()


@router.get("/server-health", include_in_schema=False)
async def server_health(request: Request):
    user = check_auth(request)
    if not user or user != "admin@example.com":
        return HTMLResponse(content=render_page("""<div class='alert alert-danger'>Accès refusé. <a href='/web/dashboard' class='alert-link'>Retour</a></div>""", "Accès refusé"), status_code=403)

    # Read /proc files for system info
    def read_file(path):
        try:
            with open(path) as f:
                return f.read().strip()
        except Exception:
            return None

    meminfo = {}
    content = read_file("/proc/meminfo")
    if content:
        for line in content.split("\n"):
            parts = line.split(":")
            if len(parts) == 2:
                key = parts[0].strip()
                val = parts[1].strip().split()[0]
                meminfo[key] = int(val)

    mem_total = meminfo.get("MemTotal", 0) // 1024
    mem_available = meminfo.get("MemAvailable", 0) // 1024
    mem_used = mem_total - mem_available
    mem_percent = round(mem_used / mem_total * 100, 1) if mem_total > 0 else 0

    loadavg = read_file("/proc/loadavg")
    load = loadavg.split()[:3] if loadavg else ["N/A", "N/A", "N/A"]

    import os
    stat = os.statvfs("/data")
    disk_total = (stat.f_blocks * stat.f_frsize) // (1024 * 1024 * 1024)
    disk_free = (stat.f_bavail * stat.f_frsize) // (1024 * 1024 * 1024)
    disk_used = disk_total - disk_free
    disk_percent = round(disk_used / disk_total * 100, 1) if disk_total > 0 else 0

    uptime_content = read_file("/proc/uptime")
    uptime = float(uptime_content.split()[0]) if uptime_content else 0
    uptime_str = f"{int(uptime // 3600)}h {int((uptime % 3600) // 60)}m"

    proc_count = len([d for d in os.listdir("/proc") if d.isdigit()])

    # Color for progress bar based on percentage
    def progress_color(pct):
        if pct < 50:
            return "bg-success"
        elif pct < 80:
            return "bg-warning"
        else:
            return "bg-danger"

    body = """<div class='mb-4'>
<h1><i class='bi bi-server'></i> Santé du serveur</h1>
</div>
<div class='row mb-4'>
<div class='col-md-6'>
<div class='card stat-card bg-primary text-white'>
<div class='card-body'>
<h6 class='card-title'>Statut</h6>
<h2 class='mb-0'><i class='bi bi-check-circle'></i> Healthy</h2>
</div>
</div>
</div>
<div class='col-md-3'>
<div class='card stat-card bg-info text-white'>
<div class='card-body'>
<h6 class='card-title'>Uptime</h6>
<h2 class='mb-0'>""" + uptime_str + """</h2>
</div>
</div>
</div>
<div class='col-md-3'>
<div class='card stat-card bg-secondary text-white'>
<div class='card-body'>
<h6 class='card-title'>Processus</h6>
<h2 class='mb-0'>""" + str(proc_count) + """</h2>
</div>
</div>
</div>
</div>

<div class='row'>
<div class='col-md-6'>
<div class='card mb-4'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-cpu'></i> Charge CPU</h5></div>
<div class='card-body'>
<p><strong>Charge 1 min :</strong> """ + str(load[0]) + """</p>
<p><strong>Charge 5 min :</strong> """ + str(load[1]) + """</p>
<p><strong>Charge 15 min :</strong> """ + str(load[2]) + """</p>
</div>
</div>
</div>

<div class='col-md-6'>
<div class='card mb-4'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-memory'></i> Mémoire</h5></div>
<div class='card-body'>
<p><strong>Total :</strong> """ + str(mem_total) + """ MB</p>
<p><strong>Utilisée :</strong> """ + str(mem_used) + """ MB</p>
<p><strong>Disponible :</strong> """ + str(mem_available) + """ MB</p>
<div class='progress mt-2' style='height: 20px;'>
<div class='progress-bar """ + progress_color(mem_percent) + """' role='progressbar' style='width: """ + str(mem_percent) + """%' aria-valuenow='""" + str(mem_percent) + """' aria-valuemin='0' aria-valuemax='100'>""" + str(mem_percent) + """%</div>
</div>
</div>
</div>
</div>
</div>

<div class='row'>
<div class='col-md-12'>
<div class='card mb-4'>
<div class='card-header'><h5 class='mb-0'><i class='bi bi-hdd'></i> Disque (/data)</h5></div>
<div class='card-body'>
<div class='row'>
<div class='col-md-4'>
<p><strong>Total :</strong> """ + str(disk_total) + """ GB</p>
</div>
<div class='col-md-4'>
<p><strong>Utilisé :</strong> """ + str(disk_used) + """ GB</p>
</div>
<div class='col-md-4'>
<p><strong>Libre :</strong> """ + str(disk_free) + """ GB</p>
</div>
</div>
<div class='progress mt-2' style='height: 20px;'>
<div class='progress-bar """ + progress_color(disk_percent) + """' role='progressbar' style='width: """ + str(disk_percent) + """%' aria-valuenow='""" + str(disk_percent) + """' aria-valuemin='0' aria-valuemax='100'>""" + str(disk_percent) + """%</div>
</div>
</div>
</div>
</div>
</div>"""
    return HTMLResponse(content=render_page(body, "Santé du serveur"))


@router.get("/logout", include_in_schema=False)
async def logout(request: Request, response: Response):
    from fastapi.responses import RedirectResponse
    resp = RedirectResponse(url="/web/login?logged_out=1", status_code=302)
    resp.delete_cookie(key="username")
    return resp