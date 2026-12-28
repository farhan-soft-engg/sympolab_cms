import os, re, shutil, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import jwt, JWTError
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import create_engine, String, Integer, DateTime, JSON, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./sympolab.db")
SECRET_KEY = os.getenv("SECRET_KEY", "CHANGE-ME-BEFORE-DEPLOYMENT")
ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "720"))
ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@sympolab.com")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "ChangeMe123!")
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

Base.metadata.create_all(engine)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")
app = FastAPI(title="SympoLab CMS API", version="1.0.0", description="Content management API for the SympoLab website.")
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "*").split(",")]
app.add_middleware(CORSMiddleware, allow_origins=["*"] if "*" in origins else origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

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
class InquiryUpdate(BaseModel):
    status: str = Field(pattern="^(new|in_progress|completed|spam)$")

@app.get("/api/health")
def health(): return {"status":"ok","service":"SympoLab CMS API"}

@app.post("/api/v1/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends()):
    if form.username.lower() != ADMIN_EMAIL.lower() or not pwd_context.verify(form.password, pwd_context.hash(ADMIN_PASSWORD)) if False else False:
        pass
    # Compare against the configured password without storing credentials in the database.
    import hmac
    if form.username.lower() != ADMIN_EMAIL.lower() or not hmac.compare_digest(form.password, ADMIN_PASSWORD):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    return {"access_token":create_token(ADMIN_EMAIL),"token_type":"bearer"}

def serialize(item: CMSItem):
    return {"id":item.id, **(item.data or {}), "created_at":item.created_at.isoformat(), "updated_at":item.updated_at.isoformat()}

RESOURCE_ALIASES = {"process-steps":"process_steps", "contact-settings":"contact_settings"}
def normalize_resource(resource: str):
    key = RESOURCE_ALIASES.get(resource, resource.replace("-", "_"))
    allowed = {"sections","blocks","services","process_steps","team","contact_settings","projects"}
    if key not in allowed: raise HTTPException(status_code=404, detail="Unknown CMS resource")
    return key

@app.get("/api/v1/public/{resource}")
def public_list(resource: str, session: Session = Depends(db)):
    key = normalize_resource(resource)
    rows = session.scalars(select(CMSItem).where(CMSItem.resource == key).order_by(CMSItem.id)).all()
    return [serialize(row) for row in rows if (row.data or {}).get("is_published", True)]

@app.get("/api/v1/public/services/{slug}")
def public_service(slug: str, session: Session = Depends(db)):
    rows = session.scalars(select(CMSItem).where(CMSItem.resource=="services")).all()
    for row in rows:
        data = row.data or {}
        if data.get("slug") == slug and data.get("is_published", True): return serialize(row)
    raise HTTPException(status_code=404, detail="Service not found")

@app.get("/api/v1/public/settings")
def public_settings(session: Session = Depends(db)):
    rows = session.scalars(select(CMSItem).where(CMSItem.resource=="contact_settings")).all()
    return serialize(rows[0]) if rows else {}

@app.post("/api/v1/cms/inquiries", status_code=201)
def create_inquiry(payload: InquiryCreate, session: Session = Depends(db)):
    row = Inquiry(**payload.model_dump())
    session.add(row); session.commit(); session.refresh(row)
    return {"id":row.id,"message":"Inquiry received"}

@app.get("/api/v1/admin/{resource}")
def admin_list(resource: str, _: str = Depends(current_admin), session: Session = Depends(db)):
    if resource == "inquiries":
        rows = session.scalars(select(Inquiry).order_by(Inquiry.created_at.desc())).all()
        return [{"id":r.id,"name":r.name,"email":r.email,"phone":r.phone,"service":r.service,"project_details":r.project_details,"status":r.status,"created_at":r.created_at.isoformat()} for r in rows]
    key = normalize_resource(resource)
    rows = session.scalars(select(CMSItem).where(CMSItem.resource==key).order_by(CMSItem.id)).all()
    return [serialize(row) for row in rows]

@app.post("/api/v1/admin/{resource}", status_code=201)
def admin_create(resource: str, payload: dict[str, Any], _: str = Depends(current_admin), session: Session = Depends(db)):
    key = normalize_resource(resource)
    payload.pop("id", None); payload.pop("created_at", None); payload.pop("updated_at", None)
    row = CMSItem(resource=key, data=payload); session.add(row); session.commit(); session.refresh(row)
    return serialize(row)

@app.patch("/api/v1/admin/{resource}/{item_id}")
def admin_update(resource: str, item_id: int, payload: dict[str, Any], _: str = Depends(current_admin), session: Session = Depends(db)):
    if resource == "inquiries":
        row = session.get(Inquiry, item_id)
        if not row: raise HTTPException(404, "Inquiry not found")
        row.status = InquiryUpdate(**payload).status; session.commit()
        return {"id":row.id,"status":row.status}
    key = normalize_resource(resource)
    row = session.scalar(select(CMSItem).where(CMSItem.id==item_id, CMSItem.resource==key))
    if not row: raise HTTPException(404, "Content record not found")
    data = dict(row.data or {}); data.update(payload)
    for field in ("id","created_at","updated_at"): data.pop(field, None)
    row.data = data; row.updated_at = datetime.now(timezone.utc)
    session.commit(); session.refresh(row)
    return serialize(row)

@app.delete("/api/v1/admin/{resource}/{item_id}", status_code=204)
def admin_delete(resource: str, item_id: int, _: str = Depends(current_admin), session: Session = Depends(db)):
    key = normalize_resource(resource)
    row = session.scalar(select(CMSItem).where(CMSItem.id==item_id, CMSItem.resource==key))
    if not row: raise HTTPException(404, "Content record not found")
    session.delete(row); session.commit()

@app.post("/api/v1/admin/uploads", status_code=201)
def upload_image(file: UploadFile = File(...), _: str = Depends(current_admin)):
    allowed = {"image/jpeg":".jpg","image/png":".png","image/webp":".webp","image/gif":".gif"}
    if file.content_type not in allowed: raise HTTPException(415, "Only JPG, PNG, WEBP and GIF images are allowed")
    name = uuid.uuid4().hex + allowed[file.content_type]
    target = UPLOAD_DIR / name
    with target.open("wb") as output: shutil.copyfileobj(file.file, output)
    return {"url":"/uploads/"+name,"filename":name}

from fastapi.staticfiles import StaticFiles
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")
