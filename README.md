# SympoLab CMS

Dynamic company website and admin CMS. The repository currently contains the static website frontend plus a FastAPI backend foundation.

## Repository layout

- `index.html`, `app.js`, `style.css`: public website (GitHub Pages-compatible static frontend).
- `admin.html`, `admin.js`, `admin.css`: admin dashboard.
- `backend/`: FastAPI API, database models, image uploads, seed content and Dockerfile.

## Run the backend locally

Requires Python 3.11+.

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Set ADMIN_EMAIL and ADMIN_PASSWORD in your environment before exposing the API.
uvicorn main:app --reload
```

The API is available at http://127.0.0.1:8000 and interactive docs at http://127.0.0.1:8000/docs. The development database defaults to SQLite. For deployment, set `DATABASE_URL` to a PostgreSQL connection string.

### Configure credentials

Set these environment variables in your shell or hosting provider:

- `SECRET_KEY`: long, random secret used to sign JWTs.
- `ADMIN_EMAIL` and `ADMIN_PASSWORD`: the single CMS administrator login.
- `DATABASE_URL`: PostgreSQL URL in production (SQLite is for local development only).
- `CORS_ORIGINS`: comma-separated exact frontend origins.
- `UPLOAD_DIR`: local development upload directory. Production uploads should use S3-compatible object storage.

Never deploy with the example/default credentials or the development JWT secret. Keep `.env` out of Git.

### Add starter CMS content

With the backend environment active:

```bash
python seed_data.py
```

This creates starter Services, How We Work steps, Contact Settings and section records only when those collections are empty. Replace all sample copy and contact details with verified company information before publishing.

## Admin dashboard

Open `admin.html` through a local static server or your deployed frontend. Enter the API base URL (for example `http://127.0.0.1:8000`) and sign in using `ADMIN_EMAIL` / `ADMIN_PASSWORD`. The dashboard uses structured forms for Services, How We Work, Team, Sections, Content Blocks and Contact Settings. It supports creating, editing, publishing/unpublishing, ordering and deleting content records. Image fields accept a URL or an uploaded JPG, PNG, WEBP or GIF. Inquiries are listed separately and their status can be updated without editing raw data.

## API overview

- `POST /api/v1/auth/login`: JWT login (OAuth2 form fields: username, password).
- `GET /api/v1/public/{resource}`: published public content.
- `GET /api/v1/public/services/{slug}`: one published service.
- `GET /api/v1/public/settings`: public contact settings.
- `POST /api/v1/cms/inquiries`: public inquiry submission.
- `GET /api/v1/cms/admin/{resource}`: protected collection listing.
- `POST /api/v1/cms/admin/{resource}`: create content.
- `PATCH /api/v1/cms/admin/{resource}/{id}`: update content / inquiry status.
- `DELETE /api/v1/cms/admin/{resource}/{id}`: delete content.
- `POST /api/v1/cms/admin/uploads`: authenticated image upload (JPG, PNG, WEBP, GIF).

Supported CMS collections: `sections`, `blocks`, `services`, `process-steps`, `team`, `contact-settings`, and `projects`. Content records are JSON-backed to keep the content schema flexible while preserving a consistent API.

## Deployment notes

1. Deploy `backend/` as a Python web service (Dockerfile included).
2. Attach a managed PostgreSQL database and configure `APP_ENV=production`, a unique `SECRET_KEY` (at least 32 characters), a unique `ADMIN_PASSWORD` (at least 14 characters), `ADMIN_EMAIL`, and `DATABASE_URL`. Production startup rejects the default JWT secret, weak/default admin password, SQLite, and wildcard CORS.
3. Configure S3-compatible object storage for production uploads. Set `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL` (for S3-compatible providers), `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, and `S3_PUBLIC_BASE_URL` (the public CDN/custom-domain base URL). The API validates image signatures and enforces `MAX_UPLOAD_BYTES` (8 MB by default). Local filesystem uploads are development-only in production mode.
4. Set `CORS_ORIGINS` to the exact public website and admin origins (comma-separated; no wildcard in production).
5. Set `window.SYMPOLAB_API` to the deployed API base URL before loading `app.js` and use the same URL in the admin login screen.
6. Deploy the static frontend and admin files to GitHub Pages or another static host.

GitHub Pages hosts only the static frontend. It does not run FastAPI or PostgreSQL.
