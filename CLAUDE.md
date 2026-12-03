# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Django 5.2 site for a music school ("escola de música"): public landing page with a photo gallery, student area showing only the courses a student is enrolled in, and a coordinator panel for managing students, courses, modules, materials and gallery photos. Code, UI text, URLs and model/field names are in Portuguese — keep new code consistent with that.

Single project `escola_de_musica/` (settings, root URLs) with a single app `cursos/` holding all models, views, forms, templates and static files.

## Commands

```bash
.venv\Scripts\activate                 # Windows venv (already present in repo root)
pip install -r requirements.txt
python manage.py runserver
python manage.py makemigrations cursos && python manage.py migrate
python manage.py test cursos           # cursos/tests.py is currently empty
python manage.py test cursos.tests.SomeTestCase.test_method   # single test
python manage.py collectstatic --noinput
```

Production runs `gunicorn escola_de_musica.wsgi` (see `Procfile`), deployed on Render.

## Environment / settings gotchas

- `settings.py` reads everything with `os.getenv` and does **not** call `load_dotenv`, so the `.env` file is not loaded automatically — variables must be exported in the shell (or loaded some other way) before running `manage.py`.
- `SECRET_KEY` is mandatory; settings raise `ValueError` without it.
- The database comes only from `DATABASE_URL` (via `dj_database_url`, PostgreSQL in production). There is no SQLite fallback configured even though a `db.sqlite3` file exists; to use it locally set `DATABASE_URL=sqlite:///db.sqlite3`.
- Uploaded media (`FileField`/`ImageField`) always goes to **Backblaze B2** through `django-storages` S3 backend (`STORAGES["default"]`), even in DEBUG. Needs `B2_KEY_ID`, `B2_APP_KEY`, optionally `B2_BUCKET_NAME`, `B2_ENDPOINT`. URLs are pre-signed (`AWS_QUERYSTRING_AUTH=True`, 1h expiry). Static files are served by WhiteNoise.
- Other env vars: `DEBUG` (string `'True'` to enable), `ALLOWED_HOSTS` (comma-separated), `CSRF_TRUSTED_ORIGIN`.
- The README is outdated: it describes Railway + MySQL + Cloudinary. The project has since moved to Render + PostgreSQL + Backblaze B2. Cloudinary packages and comments mentioning Cloudinary are leftovers.
- `requirements.txt` is UTF-16 encoded (pip reads it fine). Don't append to it with `echo >>`; edit it preserving the encoding or regenerate it.

## Architecture

**Content hierarchy** (`cursos/models.py`): `Curso` → `Modulo` → (`Aula`, `Material`). `Curso.slug` is auto-generated and de-duplicated in `save()`. `Material` has either an uploaded `arquivo` or a `link_externo`; `tipo` drives how it's rendered, and `embed_url` converts YouTube/Google Drive links to embeddable URLs. `Galeria` is standalone (home page photos).

**Users and permissions** — there is no custom user model:
- Students are `django.contrib.auth.User` + a one-to-one `Aluno` profile with `cursos_matriculados` (M2M to `Curso`). Created through `CadastroAlunoForm` in the coordinator panel, which creates both objects.
- Coordinator views are guarded with `@user_passes_test(_is_staff)`; `upload_material` requires superuser.
- Course access (`index`, `detalhe_curso`, `servir_material`) bypasses enrollment checks only for **superusers**, not staff. Any new view exposing course content must repeat the enrollment check (`curso in request.user.aluno.cursos_matriculados.all()`).
- After login, `login_sucesso` routes superusers to `painel_coordenador` and everyone else to `index`.

**Serving materials**: `servir_material` (`cursos/material/<id>/ver/`) is a server-side proxy — it checks enrollment, fetches the pre-signed storage URL with `requests`, and returns the bytes so files can be shown in an iframe on the site (`X_FRAME_OPTIONS = 'SAMEORIGIN'`).

**URLs**: root `''` → `views.home`; `cursos/` → app URLs; `accounts/` → Django auth views (template at `cursos/templates/registration/login.html`). In `cursos/urls.py` the catch-all `<str:instrumento_slug>/` route must stay **last**, or it swallows the other paths.

**Templates** all extend `cursos/templates/cursos/base.html` (glassmorphism styling; form widgets use the `input-glass` CSS class, set in `cursos/forms.py`).
