# SympoLab CMS API

FastAPI API for the existing static React/Babel website and admin console.

## Local setup

1. Create a virtual environment and install `requirements.txt`.
2. Copy `.env.example` to `.env`, set a long random `SECRET_KEY`, and set a private admin email/password.
3. Load environment variables, then run `uvicorn app.main:app --reload` from this directory.
4. Open `http://127.0.0.1:8000/docs` to inspect the API.

The first startup creates tables and seeds the admin account only when `ADMIN_EMAIL` and `ADMIN_PASSWORD` are set. Do not use the example password or development secret in production.

## CMS resources

Admin API supports sections, blocks, services, process-steps, team, contact-settings and inquiries. Content records are JSON documents to support flexible Option B blocks and future layout fields. Set `is_published: false` to keep a record draft. The public read endpoint is `GET /api/v1/cms/public/{resource}`.

## Deployment

Deploy this folder as a Docker service on a Python host and attach managed PostgreSQL. Set `DATABASE_URL`, `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, and comma-separated `CORS_ORIGINS` as platform environment variables. Never commit real credentials. Configure the admin console API URL and website `window.SYMPOLAB_API` to the deployed HTTPS API URL.

## Current limitations

This is the first backend foundation. Production hardening still required before launch: database migrations, rate limiting, password reset/admin management, audit logs, upload storage integration, stricter per-resource schemas, backups, and end-to-end tests. The existing admin UI edits JSON records; field-specific forms and drag/drop ordering are follow-up frontend work.
