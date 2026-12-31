import os, re, shutil, uuid, hmac, hashlib, csv, io, json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import boto3
from PIL import Image, ImageSequence, UnidentifiedImageError
from typing import Any
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Request, status, Response, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import jwt, JWTError
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, String, Integer, DateTime, JSON, select, func, or_, case
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./sympolab.db").strip()
# Render and many managed PostgreSQL providers expose postgres:// or postgresql:// URLs.
# Pin SQLAlchemy to the installed psycopg v3 driver for consistent production startup.
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgres://"):]
elif DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len("postgresql://"): ]
SECRET_KEY = os.getenv("SECRET_KEY", "CHANGE-ME-BEFORE-DEPLOYMENT")
ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "720"))
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@sympolab.com")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "ChangeMe123!")
APP_ENV = os.getenv("APP_ENV", "development").lower()
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", "8388608"))
MAX_IMAGE_PIXELS = 16_777_216
S3_BUCKET = os.getenv("S3_BUCKET", "").strip()
S3_REGION = os.getenv("S3_REGION", "us-east-1").strip()
S3_ENDPOINT_URL = os.getenv("S3_ENDPOINT_URL", "").strip() or None
S3_ACCESS_KEY_ID = os.getenv("S3_ACCESS_KEY_ID", "").strip()
S3_SECRET_ACCESS_KEY = os.getenv("S3_SECRET_ACCESS_KEY", "").strip()
S3_PUBLIC_BASE_URL = os.getenv("S3_PUBLIC_BASE_URL", "").strip().rstrip("/")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class Base(DeclarativeBase): pass
class CMSItem(Base):
    __tablename__ = "cms_items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    resource: Mapped[str] = mapped_column(String(50), index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
class Inquiry(Base):
    __tablename__ = "inquiries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    service: Mapped[str] = mapped_column(String(160), default="")
    project_details: Mapped[str] = mapped_column(String(10000))
    status: Mapped[str] = mapped_column(String(30), default="new")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
class InquiryAttempt(Base):
    __tablename__ = "inquiry_attempts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    attempted_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    actor: Mapped[str] = mapped_column(String(254), nullable=False)
    action: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    record_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


# Database schema is managed by Alembic migrations; do not create tables at import time.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
app = FastAPI(title="SympoLab CMS API", version="1.0.0", description="Content management API for the SympoLab website.")
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "*").split(",") if x.strip()]
if APP_ENV == "production":
    if len(SECRET_KEY) < 32 or SECRET_KEY == "CHANGE-ME-BEFORE-DEPLOYMENT":
        raise RuntimeError("Production requires a unique SECRET_KEY of at least 32 characters.")
    if ADMIN_PASSWORD == "ChangeMe123!" or len(ADMIN_PASSWORD) < 14:
        raise RuntimeError("Production requires a unique ADMIN_PASSWORD of at least 14 characters.")
    if DATABASE_URL.startswith("sqlite"):
        raise RuntimeError("Production requires PostgreSQL; SQLite is development-only.")
    if not origins or "*" in origins:
        raise RuntimeError("Production CORS_ORIGINS must list exact trusted frontend origins.")
if S3_BUCKET and (not S3_ACCESS_KEY_ID or not S3_SECRET_ACCESS_KEY or not S3_PUBLIC_BASE_URL):
    raise RuntimeError("S3 storage requires access keys and S3_PUBLIC_BASE_URL.")
s3_client = boto3.client("s3", region_name=S3_REGION, endpoint_url=S3_ENDPOINT_URL, aws_access_key_id=S3_ACCESS_KEY_ID or None, aws_secret_access_key=S3_SECRET_ACCESS_KEY or None) if S3_BUCKET else None
app.add_middleware(CORSMiddleware, allow_origins=["*"] if "*" in origins else origins, allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

@app.middleware("http")
async def security_response_headers(request: Request, call_next):
    """Apply baseline browser security headers to API responses."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("X-Permitted-Cross-Domain-Policies", "none")
    # Never allow browsers or intermediary caches to retain authentication or CMS data.
    if request.url.path.startswith("/api/v1/auth/") or request.url.path.startswith("/api/v1/cms/admin/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    if APP_ENV == "production" and request.url.scheme == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return response


def db():
    session = SessionLocal()
    try: yield session
    finally: session.close()

def create_token(subject: str):
    return jwt.encode({"sub": subject, "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_MINUTES)}, SECRET_KEY, algorithm=ALGORITHM)

def current_admin(token: str = Depends(oauth2_scheme)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        subject = payload.get("sub")
        if subject != ADMIN_EMAIL: raise ValueError("invalid subject")
        return subject
    except (JWTError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired admin session", headers={"WWW-Authenticate":"Bearer"})

class InquiryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    service: str = Field(default="", max_length=160)
    project_details: str = Field(min_length=5, max_length=10000)
    website: str = Field(default="", max_length=200)
class InquiryUpdate(BaseModel):
    status: str = Field(pattern="^(new|in_progress|completed|spam)$")

@app.get("/api/health")
def health(session: Session = Depends(db)):
    """Report readiness only when the configured database can execute a query."""
    try:
        session.execute(select(1))
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Database is unavailable")
    return {"status": "ok", "service": "SympoLab CMS API", "database": "connected"}

LOGIN_RATE_LIMIT = int(os.getenv("LOGIN_RATE_LIMIT", "5"))
LOGIN_RATE_WINDOW_MINUTES = int(os.getenv("LOGIN_RATE_WINDOW_MINUTES", "15"))
INQUIRY_RATE_LIMIT = int(os.getenv("INQUIRY_RATE_LIMIT", "5"))
INQUIRY_RATE_WINDOW_MINUTES = int(os.getenv("INQUIRY_RATE_WINDOW_MINUTES", "15"))


def login_fingerprint(client_ip: str, username: str) -> str:
    """Hash the client/username pair so raw IP addresses are never stored."""
    value = f"{client_ip}|{username.strip().lower()}".encode("utf-8")
    return hmac.new(SECRET_KEY.encode("utf-8"), value, hashlib.sha256).hexdigest()


@app.post("/api/v1/auth/login")
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), session: Session = Depends(db)):
    # Rate limits are database-backed so they apply across API workers and restarts.
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(minutes=LOGIN_RATE_WINDOW_MINUTES)
    client_ip = request.client.host if request.client else "unknown"
    fingerprint = login_fingerprint(client_ip, form.username)
    session.execute(
        LoginAttempt.__table__.delete().where(LoginAttempt.attempted_at < window_start)
    )
    attempts = session.scalars(
        select(LoginAttempt).where(
            LoginAttempt.fingerprint == fingerprint,
            LoginAttempt.attempted_at >= window_start,
        ).order_by(LoginAttempt.attempted_at.asc())
    ).all()
    if len(attempts) >= LOGIN_RATE_LIMIT:
        retry_after = max(1, int((attempts[0].attempted_at.replace(tzinfo=timezone.utc) + timedelta(minutes=LOGIN_RATE_WINDOW_MINUTES) - now).total_seconds()))
        session.commit()
        raise HTTPException(
            status_code=429,
            detail="Too many login attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    # Compare against the configured password without storing credentials in the database.
    if form.username.lower() != ADMIN_EMAIL.lower() or not hmac.compare_digest(form.password, ADMIN_PASSWORD):
        session.add(LoginAttempt(fingerprint=fingerprint, attempted_at=now))
        session.commit()
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    session.execute(LoginAttempt.__table__.delete().where(LoginAttempt.fingerprint == fingerprint))
    session.commit()
    return {"access_token":create_token(ADMIN_EMAIL),"token_type":"bearer"}

def utc_isoformat(value: datetime):
    """Serialize database timestamps with an explicit UTC offset."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def serialize(item: CMSItem):
    return {"id":item.id, **(item.data or {}), "created_at":utc_isoformat(item.created_at), "updated_at":utc_isoformat(item.updated_at)}

def record_audit(session: Session, actor: str, action: str, resource: str, record_id: int | None = None):
    """Record metadata about an admin change; never copy submitted content or credentials."""
    session.add(AuditLog(actor=actor, action=action, resource=resource, record_id=record_id))


@app.get("/api/v1/cms/admin/audit-log")
def admin_audit_log(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    action: str | None = Query(default=None, max_length=32),
    resource: str | None = Query(default=None, max_length=64),
    search: str | None = Query(default=None, max_length=200),
    _: str = Depends(current_admin),
    session: Session = Depends(db),
):
    statement = select(AuditLog)
    if action:
        statement = statement.where(AuditLog.action == action.strip().lower())
    if resource:
        statement = statement.where(AuditLog.resource == resource.strip().lower())
    if search and search.strip():
        term = "%" + search.strip().replace("%", "\\%").replace("_", "\\_") + "%"
        statement = statement.where(
            AuditLog.actor.ilike(term) | AuditLog.action.ilike(term) | AuditLog.resource.ilike(term)
        )
    total = session.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = session.scalars(
        statement.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * per_page).limit(per_page)
    ).all()
    return {
        "items": [
            {"id": row.id, "actor": row.actor, "action": row.action,
             "resource": row.resource, "record_id": row.record_id,
             "created_at": utc_isoformat(row.created_at)}
            for row in rows
        ],
        "total": total, "page": page, "per_page": per_page,
        "pages": (total + per_page - 1) // per_page,
    }


RESOURCE_ALIASES = {"process-steps":"process_steps", "contact-settings":"contact_settings"}
def normalize_resource(resource: str):
    key = RESOURCE_ALIASES.get(resource, resource.replace("-", "_"))
    allowed = {"sections","blocks","services","process_steps","team","contact_settings","projects","general_settings"}
    if key not in allowed: raise HTTPException(status_code=404, detail="Unknown CMS resource")
    return key

def published_content_clause():
    # Missing is_published keeps the historical default of published=True.
    published = CMSItem.data["is_published"].as_boolean()
    return or_(published.is_(None), published.is_(True))


@app.get("/api/v1/public/settings")
def public_settings(session: Session = Depends(db)):
    row = session.scalars(
        select(CMSItem)
        .where(CMSItem.resource == "contact_settings", published_content_clause())
        .order_by(CMSItem.id)
        .limit(1)
    ).first()
    return serialize(row) if row else {}


@app.get("/api/v1/public/{resource}")
def public_list(resource: str, session: Session = Depends(db)):
    key = normalize_resource(resource)
    rows = session.scalars(
        select(CMSItem)
        .where(CMSItem.resource == key, published_content_clause())
        .order_by(
            CMSItem.data["sort_order"].as_integer().asc().nullslast(),
            CMSItem.id.asc(),
        )
    ).all()
    return [serialize(row) for row in rows]


@app.get("/api/v1/public/services/{slug}")
def public_service(slug: str, session: Session = Depends(db)):
    row = session.scalars(
        select(CMSItem).where(
            CMSItem.resource == "services",
            CMSItem.data["slug"].as_string() == slug,
            published_content_clause(),
        ).limit(1)
    ).first()
    if row:
        return serialize(row)
    raise HTTPException(status_code=404, detail="Service not found")

@app.post("/api/v1/cms/inquiries", status_code=201)
def create_inquiry(request: Request, payload: InquiryCreate, session: Session = Depends(db)):
    # Rate-limit by a keyed client-IP fingerprint; raw IP addresses are never persisted.
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(minutes=INQUIRY_RATE_WINDOW_MINUTES)
    client_ip = request.client.host if request.client else "unknown"
    fingerprint = login_fingerprint(client_ip, "public-contact-form")
    session.execute(
        InquiryAttempt.__table__.delete().where(InquiryAttempt.attempted_at < window_start)
    )
    attempts = session.scalars(
        select(InquiryAttempt).where(
            InquiryAttempt.fingerprint == fingerprint,
            InquiryAttempt.attempted_at >= window_start,
        ).order_by(InquiryAttempt.attempted_at.asc())
    ).all()
    if len(attempts) >= INQUIRY_RATE_LIMIT:
        first_attempt = attempts[0].attempted_at
        if first_attempt.tzinfo is None:
            first_attempt = first_attempt.replace(tzinfo=timezone.utc)
        retry_after = max(1, int((first_attempt + timedelta(minutes=INQUIRY_RATE_WINDOW_MINUTES) - now).total_seconds()))
        session.commit()
        raise HTTPException(
            status_code=429,
            detail="Too many inquiries. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    session.add(InquiryAttempt(fingerprint=fingerprint, attempted_at=now))
    # The frontend's visually hidden website field catches basic automated form fillers.
    # Return the normal success response without storing submissions that fill it.
    if payload.website.strip():
        session.commit()
        return {"message": "Inquiry received"}
    data = payload.model_dump(exclude={"website"})
    row = Inquiry(**data)
    session.add(row)
    session.commit()
    session.refresh(row)
    return {"id":row.id,"message":"Inquiry received"}

@app.post("/api/v1/cms/admin/uploads", status_code=201)
def upload_image(request: Request, file: UploadFile = File(...), _: str = Depends(current_admin)):
    allowed = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }
    if file.content_type not in allowed:
        raise HTTPException(415, "Only JPG, PNG, WEBP and GIF images are allowed")
    extension = allowed[file.content_type]
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(400, "The uploaded image is empty")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image exceeds the configured upload size limit")
    try:
        with Image.open(io.BytesIO(content)) as image:
            detected_format = image.format
            expected_format = {
                "image/jpeg": "JPEG",
                "image/png": "PNG",
                "image/webp": "WEBP",
                "image/gif": "GIF",
            }[file.content_type]
            if detected_format != expected_format:
                raise HTTPException(415, "The file contents do not match the declared image type")
            # Decode every frame (not just container headers) and cap pixel
            # dimensions to protect the API from decompression-bomb images.
            for frame in ImageSequence.Iterator(image):
                if frame.width * frame.height > MAX_IMAGE_PIXELS:
                    raise HTTPException(415, "The uploaded image dimensions are too large")
                frame.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(415, "The uploaded file is not a valid image")
    name = uuid.uuid4().hex + extension
    if s3_client:
        key = f"uploads/{name}"
        try:
            s3_client.put_object(Bucket=S3_BUCKET, Key=key, Body=content, ContentType=file.content_type, CacheControl="public, max-age=31536000, immutable")
        except Exception:
            raise HTTPException(502, "Image storage is temporarily unavailable")
        url = f"{S3_PUBLIC_BASE_URL}/{key}"
    else:
        if APP_ENV == "production":
            raise HTTPException(503, "Production image storage is not configured")
        target = UPLOAD_DIR / name
        target.write_bytes(content)
        url = str(request.base_url).rstrip("/") + "/uploads/" + name
    return {"url": url, "filename": name, "size": len(content)}

@app.get("/api/v1/cms/admin/inquiries/export.csv")
def export_inquiries(
    status_filter: str | None = None,
    search: str | None = Query(default=None, max_length=200),
    _: str = Depends(current_admin),
    session: Session = Depends(db),
):
    if status_filter and status_filter not in {"new", "in_progress", "completed", "spam"}:
        raise HTTPException(422, "Invalid inquiry status filter")
    query = select(Inquiry)
    if status_filter:
        query = query.where(Inquiry.status == status_filter)
    search_term = (search or "").strip()
    if search_term:
        pattern = f"%{search_term}%"
        query = query.where(or_(
            Inquiry.name.ilike(pattern),
            Inquiry.email.ilike(pattern),
            Inquiry.phone.ilike(pattern),
            Inquiry.service.ilike(pattern),
            Inquiry.project_details.ilike(pattern),
        ))
    rows = session.scalars(query.order_by(Inquiry.created_at.desc(), Inquiry.id.desc())).all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["ID", "Name", "Email", "Phone", "Service", "Project details", "Status", "Received at"])

    def safe_cell(value):
        text = "" if value is None else str(value)
        # Prevent spreadsheet formula execution when staff open the export.
        if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
            return "'" + text
        return text

    for row in rows:
        writer.writerow([
            row.id, safe_cell(row.name), safe_cell(row.email), safe_cell(row.phone),
            safe_cell(row.service), safe_cell(row.project_details), safe_cell(row.status),
            row.created_at.isoformat(),
        ])
    filename = f"sympolab-inquiries-{datetime.now(timezone.utc).date().isoformat()}.csv"
    return Response(
        content="\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/v1/cms/admin/dashboard/summary")
def admin_dashboard_summary(_: str = Depends(current_admin), session: Session = Depends(db)):
    """Return authenticated content and inquiry counts for the CMS overview."""
    content = {}
    published = CMSItem.data["is_published"].as_boolean()
    for resource in ("sections", "blocks", "services", "process_steps", "team", "contact_settings", "projects", "general_settings"):
        total, published_total = session.execute(
            select(
                func.count(CMSItem.id),
                func.coalesce(func.sum(case((or_(published.is_(None), published.is_(True)), 1), else_=0)), 0),
            ).where(CMSItem.resource == resource)
        ).one()
        content[resource] = {
            "total": total,
            "published": int(published_total),
            "draft": total - int(published_total),
        }
    inquiry_counts = dict(session.execute(
        select(Inquiry.status, func.count(Inquiry.id)).group_by(Inquiry.status)
    ).all())
    inquiries = {"total": sum(inquiry_counts.values())}
    for inquiry_status in ("new", "in_progress", "completed", "spam"):
        inquiries[inquiry_status] = inquiry_counts.get(inquiry_status, 0)
    return {"inquiries": inquiries, "content": content}


@app.get("/api/v1/cms/admin/{resource}")
def admin_list(
    resource: str,
    status_filter: str | None = None,
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=25, ge=1, le=100),
    _: str = Depends(current_admin),
    session: Session = Depends(db),
):
    if resource == "inquiries":
        if status_filter and status_filter not in {"new", "in_progress", "completed", "spam"}:
            raise HTTPException(422, "Invalid inquiry status filter")
        query = select(Inquiry)
        count_query = select(func.count()).select_from(Inquiry)
        if status_filter:
            query = query.where(Inquiry.status == status_filter)
            count_query = count_query.where(Inquiry.status == status_filter)
        search_term = (search or "").strip()
        if search_term:
            # Treat SQL LIKE metacharacters as literal visitor-supplied text.
            pattern = "%" + search_term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            search_clause = or_(
                Inquiry.name.ilike(pattern, escape="\\"),
                Inquiry.email.ilike(pattern, escape="\\"),
                Inquiry.phone.ilike(pattern, escape="\\"),
                Inquiry.service.ilike(pattern, escape="\\"),
                Inquiry.project_details.ilike(pattern, escape="\\"),
            )
            query = query.where(search_clause)
            count_query = count_query.where(search_clause)
        total = session.scalar(count_query) or 0
        rows = session.scalars(
            query.order_by(Inquiry.created_at.desc(), Inquiry.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        ).all()
        return {
            "items": [{"id":r.id,"name":r.name,"email":r.email,"phone":r.phone,"service":r.service,"project_details":r.project_details,"status":r.status,"created_at":utc_isoformat(r.created_at)} for r in rows],
            "total": total,
            "page": page,
            "per_page": per_page,
            "pages": (total + per_page - 1) // per_page,
        }
    key = normalize_resource(resource)
    rows = session.scalars(
        select(CMSItem)
        .where(CMSItem.resource == key)
        .order_by(
            CMSItem.data["sort_order"].as_integer().asc().nullslast(),
            CMSItem.id.asc(),
        )
    ).all()
    return [serialize(row) for row in rows]

MAX_CMS_PAYLOAD_BYTES = 100 * 1024
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

def validate_content_payload(session: Session, resource_key: str, payload: dict[str, Any], exclude_id: int | None = None):
    """Bound JSON content size and keep public service/project slugs URL-safe and unique."""
    try:
        payload_size = len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError):
        raise HTTPException(422, "Content contains values that cannot be stored as JSON")
    if payload_size > MAX_CMS_PAYLOAD_BYTES:
        raise HTTPException(413, "Content record exceeds the 100 KB size limit")
    if resource_key not in {"services", "projects"}:
        return
    slug = str(payload.get("slug") or "").strip()
    if not slug:
        return
    if not SLUG_PATTERN.fullmatch(slug):
        raise HTTPException(422, "URL slug must use lowercase letters, numbers and single hyphens")
    rows = session.scalars(select(CMSItem).where(CMSItem.resource == resource_key)).all()
    for existing in rows:
        if existing.id != exclude_id and str((existing.data or {}).get("slug") or "").strip().casefold() == slug.casefold():
            raise HTTPException(409, f"A {resource_key[:-1]} with this URL slug already exists")


def section_rows_in_order(session: Session):
    rows = session.scalars(select(CMSItem).where(CMSItem.resource == "sections")).all()
    return sorted(rows, key=lambda row: (int((row.data or {}).get("sort_order") or 999999), row.id))


def normalize_section_ranks(session: Session):
    """Keep homepage section ranks consecutive after every change."""
    rows = section_rows_in_order(session)
    for rank, row in enumerate(rows, start=1):
        data = dict(row.data or {})
        if data.get("sort_order") != rank:
            data["sort_order"] = rank
            row.data = data
            row.updated_at = datetime.now(timezone.utc)


def insert_section_rank(session: Session, payload: dict[str, Any]):
    rows = section_rows_in_order(session)
    try:
        requested = int(payload.get("sort_order") or len(rows) + 1)
    except (TypeError, ValueError):
        raise HTTPException(422, "Display order must be a whole number")
    rank = max(1, min(requested, len(rows) + 1))
    for row in reversed(rows):
        data = dict(row.data or {})
        current = int(data.get("sort_order") or 999999)
        if current >= rank:
            data["sort_order"] = current + 1
            row.data = data
            row.updated_at = datetime.now(timezone.utc)
    payload["sort_order"] = rank


def move_section_rank(session: Session, row: CMSItem, data: dict[str, Any], requested: Any):
    rows = section_rows_in_order(session)
    try:
        new_rank = int(requested)
    except (TypeError, ValueError):
        raise HTTPException(422, "Display order must be a whole number")
    new_rank = max(1, min(new_rank, len(rows)))
    old_rank = int((row.data or {}).get("sort_order") or new_rank)
    if new_rank < old_rank:
        for other in rows:
            if other.id != row.id:
                other_data = dict(other.data or {})
                rank = int(other_data.get("sort_order") or 999999)
                if new_rank <= rank < old_rank:
                    other_data["sort_order"] = rank + 1
                    other.data = other_data
                    other.updated_at = datetime.now(timezone.utc)
    elif new_rank > old_rank:
        for other in rows:
            if other.id != row.id:
                other_data = dict(other.data or {})
                rank = int(other_data.get("sort_order") or 999999)
                if old_rank < rank <= new_rank:
                    other_data["sort_order"] = rank - 1
                    other.data = other_data
                    other.updated_at = datetime.now(timezone.utc)
    data["sort_order"] = new_rank
    row.data = data
    normalize_section_ranks(session)


@app.post("/api/v1/cms/admin/{resource}", status_code=201)
def admin_create(resource: str, payload: dict[str, Any], actor: str = Depends(current_admin), session: Session = Depends(db)):
    key = normalize_resource(resource)
    payload.pop("id", None); payload.pop("created_at", None); payload.pop("updated_at", None)
    validate_content_payload(session, key, payload)
    if key == "sections":
        insert_section_rank(session, payload)
    row = CMSItem(resource=key, data=payload); session.add(row); session.flush()
    if key == "sections":
        normalize_section_ranks(session)
    record_audit(session, actor, "create", key, row.id); session.commit(); session.refresh(row)
    return serialize(row)

@app.patch("/api/v1/cms/admin/{resource}/{item_id}")
def admin_update(resource: str, item_id: int, payload: dict[str, Any], actor: str = Depends(current_admin), session: Session = Depends(db)):
    if resource == "inquiries":
        row = session.get(Inquiry, item_id)
        if not row: raise HTTPException(404, "Inquiry not found")
        row.status = InquiryUpdate(**payload).status; record_audit(session, actor, "update", "inquiries", row.id); session.commit()
        return {"id":row.id,"status":row.status}
    key = normalize_resource(resource)
    row = session.scalar(select(CMSItem).where(CMSItem.id==item_id, CMSItem.resource==key))
    if not row: raise HTTPException(404, "Content record not found")
    data = dict(row.data or {}); data.update(payload)
    for field in ("id","created_at","updated_at"): data.pop(field, None)
    validate_content_payload(session, key, data, exclude_id=row.id)
    if key == "sections" and "sort_order" in payload:
        move_section_rank(session, row, data, data.get("sort_order"))
    else:
        row.data = data
        row.updated_at = datetime.now(timezone.utc)
    record_audit(session, actor, "update", key, row.id)
    session.commit(); session.refresh(row)
    return serialize(row)

@app.delete("/api/v1/cms/admin/{resource}/{item_id}", status_code=204)
def admin_delete(resource: str, item_id: int, actor: str = Depends(current_admin), session: Session = Depends(db)):
    key = normalize_resource(resource)
    row = session.scalar(select(CMSItem).where(CMSItem.id==item_id, CMSItem.resource==key))
    if not row: raise HTTPException(404, "Content record not found")
    if key == "sections" and str((row.data or {}).get("section_key") or "").strip().lower() in {"home", "services", "projects", "about", "contact"}:
        raise HTTPException(409, "Core website sections cannot be deleted. You can edit them instead.")
    record_audit(session, actor, "delete", key, row.id)
    session.delete(row)
    session.flush()
    if key == "sections":
        normalize_section_ranks(session)
    session.commit()


from fastapi.staticfiles import StaticFiles
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
