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

The API is available at http://127.0.0.1:8000 and interactive docs at http://127.0.0.1:8000/docs. The development database defaults to SQLite. Database tables are created and updated only through Alembic migrations; run `alembic upgrade head` from `backend/` before starting the API. For deployment, set `DATABASE_URL` to a PostgreSQL connection string and run the same migration command as a release step before starting the service.

### Configure credentials

Set these environment variables in your shell or hosting provider:

- `SECRET_KEY`: long, random secret used to sign JWTs.
- `ADMIN_EMAIL` and `ADMIN_PASSWORD`: the single CMS administrator login.
- `DATABASE_URL`: PostgreSQL URL in production (SQLite is for local development only).
- `CORS_ORIGINS`: comma-separated exact frontend origins.
- `UPLOAD_DIR`: local development upload directory. Production uploads should use S3-compatible object storage.

Never deploy with the example/default credentials or the development JWT secret. Keep `.env` out of Git.

Admin authentication is throttled to five failed attempts per client-IP/username pair in a rolling 15-minute window. Public contact submissions are separately limited to five attempts per client IP in a rolling 15-minute window. Both limiters are stored in PostgreSQL, so they are shared across API workers and survive restarts. They store only keyed IP fingerprints, not raw IP addresses or submitted passwords. Configure `LOGIN_RATE_LIMIT` / `LOGIN_RATE_WINDOW_MINUTES` and `INQUIRY_RATE_LIMIT` / `INQUIRY_RATE_WINDOW_MINUTES` if you need different limits.

### Add starter CMS content

On Render, the Docker startup command runs `python seed_data.py` automatically after database migrations and before the API starts, so no Render Shell access is required. For local development, run the command below from `backend/` when you want to populate a fresh database:

```bash
python seed_data.py
```

The seeder inserts missing starter records for Services, How We Work, Home and About content, plus Sections and Contact Settings. It is safe to rerun: existing records and administrator edits are preserved, and missing starter records are added. Contact Settings remain a single record and are not duplicated. Replace all sample copy and contact details with verified company information before publishing.

## Admin dashboard

Open `admin.html` through a local static server or your deployed frontend. Enter the API base URL (for example `http://127.0.0.1:8000`) and sign in using `ADMIN_EMAIL` / `ADMIN_PASSWORD`. The dashboard uses structured forms for Services, How We Work, Team, Sections, Content Blocks, Contact Settings, Projects and General Settings (site identity, logo, favicon and SEO defaults). It supports creating, editing, publishing/unpublishing, ordering and deleting content records. Image fields accept a URL or an uploaded JPG, PNG, WEBP or GIF. Inquiries are listed separately and their status can be updated without editing raw data.

## API overview

- `POST /api/v1/auth/login`: JWT login (OAuth2 form fields: username, password).
- `GET /api/v1/public/{resource}`: published public content.
- `GET /api/v1/public/services/{slug}`: one published service.
- `GET /api/v1/public/settings`: public contact settings.\n- `GET /api/v1/public/general-settings`: published site identity and SEO defaults.
- `POST /api/v1/cms/inquiries`: public inquiry submission.
- `GET /api/v1/cms/admin/{resource}`: protected collection listing.
- `POST /api/v1/cms/admin/{resource}`: create content.
- `PATCH /api/v1/cms/admin/{resource}/{id}`: update content / inquiry status.
- `DELETE /api/v1/cms/admin/{resource}/{id}`: delete content.
- `POST /api/v1/cms/admin/uploads`: authenticated image upload (JPG, PNG, WEBP, GIF).

Supported CMS collections: `sections`, `blocks`, `services`, `process-steps`, `team`, `contact-settings`, `projects`, and `general-settings`. Content records are JSON-backed to keep the content schema flexible while preserving a consistent API.

## Deployment notes

1. Deploy `backend/` as a Python web service (Dockerfile included).
2. Attach a managed PostgreSQL database and configure `APP_ENV=production`, a unique `SECRET_KEY` (at least 32 characters), a unique `ADMIN_PASSWORD` (at least 14 characters), `ADMIN_EMAIL`, and `DATABASE_URL`. Production startup rejects the default JWT secret, weak/default admin password, SQLite, and wildcard CORS.
3. Configure S3-compatible object storage for production uploads. Set `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL` (for S3-compatible providers), `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, and `S3_PUBLIC_BASE_URL` (the public CDN/custom-domain base URL). The API validates image signatures and enforces `MAX_UPLOAD_BYTES` (8 MB by default). Local filesystem uploads are development-only in production mode.
4. Set `CORS_ORIGINS` to the exact public website and admin origins (comma-separated; no wildcard in production).
5. Set `window.SYMPOLAB_API` to the deployed API base URL before loading `app.js` and use the same URL in the admin login screen.
6. Deploy the static frontend and admin files to GitHub Pages or another static host.

GitHub Pages hosts only the static frontend. It does not run FastAPI or PostgreSQL.


## Render deployment blueprint

A starter Render Blueprint is included at `render.yaml`. It defines the Docker-based FastAPI web service, health check, production-mode guardrails and secret environment-variable prompts. It does **not** create a database or object-storage bucket, and it does not deploy anything until you import the blueprint in your Render account.

1. Push/merge this repository branch, then in Render choose **New → Blueprint** and connect this repository. Review the blueprint before creating resources. The API service is configured for Render's free web-service tier; availability and sleep/cold-start limits are controlled by Render.
2. Create or select a managed PostgreSQL database in Render. Copy its **internal** connection URL into the API service's `DATABASE_URL` environment variable. The API normalizes Render's `postgres://` / `postgresql://` URL to the installed psycopg v3 driver.
3. Set `ADMIN_PASSWORD` to a unique password with at least 14 characters. Keep the generated `SECRET_KEY`; do not share either secret or commit them to Git.
4. Set `CORS_ORIGINS` to the exact origin serving the website/admin, for example `https://farhan-soft-engg.github.io` (origin only; do not include `/sympolab_cms/`). Add any custom domain origin if you use one.
5. Configure S3-compatible storage before relying on image uploads: set `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT_URL` when required, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, and `S3_PUBLIC_BASE_URL`. Keep the bucket's public/CDN access policy appropriately restricted and verify the public base URL serves uploaded images. The API intentionally returns an error for uploads in production when object storage is not configured.
6. After Render provisions the API, copy its HTTPS service URL into `config.js` as `window.SYMPOLAB_API`. Use that same API URL in the admin dashboard login screen. Then deploy the static frontend files to GitHub Pages or another static host.
7. The API container automatically runs database migrations and then the safe starter-content seeder before accepting traffic. No paid Render Shell access or manual seed command is required. Replace all sample text and contact details before publishing.

**Cost and account note:** review Render's current pricing and database retention limits before provisioning. This repository change only prepares deployment configuration; it does not create Render resources, purchase a plan, configure your secrets, or publish a live API.


## GitHub Pages frontend deployment

The workflow at `.github/workflows/pages.yml` publishes the static website and admin dashboard from the repository root after changes reach `main` (or when manually triggered). It deliberately refuses to deploy until a production API URL is configured, so the published site is not silently left pointing at localhost.

After the API is deployed:

1. In GitHub, open **Settings → Secrets and variables → Actions → Variables** for this repository.
2. Create a repository variable named `SYMPOLAB_API_URL` with the API's HTTPS origin only, for example `https://your-api-service.onrender.com` (no trailing path required).
3. Open **Settings → Pages** and set the build/deployment source to **GitHub Actions**.
4. Merge the deployment workflow to `main`. Each subsequent push to `main` deploys the website; you can also run **Deploy SympoLab website to GitHub Pages** manually from the Actions tab.
5. Set the backend `CORS_ORIGINS` to the exact Pages origin, such as `https://farhan-soft-engg.github.io`. CORS origins do not include the repository path.

The workflow publishes the frontend/admin files only; the FastAPI API, PostgreSQL database and image object storage remain separate services. The first Pages deployment requires the API URL variable and GitHub Pages Actions source to be configured.


The public contact form also includes a visually hidden honeypot field. Ordinary visitors leave it empty; submissions that fill it receive the same success response but are not stored as inquiries. This is a lightweight spam filter, not a replacement for infrastructure-level abuse protection.


### API response security headers

The API adds baseline browser security headers (X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy, and X-Permitted-Cross-Domain-Policies) to responses. Authentication and admin API responses are marked Cache-Control: no-store and Pragma: no-cache so browsers and intermediary caches do not retain sensitive CMS data. In production, HTTPS requests also receive an HSTS header. The static frontend is hosted separately, so these API headers do not replace configuring suitable security headers on the frontend host.


### Admin audit log

Authenticated administrators can review a paginated, newest-first audit trail at `GET /api/v1/cms/admin/audit-log`. The API records create, update and delete actions for CMS content and status changes to inquiries, including the admin email, resource and record ID. It intentionally stores change metadata only, not submitted content, passwords, tokens or inquiry message bodies. Audit entries are retained in the application database; apply the Alembic migrations before starting the updated API.
