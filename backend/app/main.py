import os
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy import Boolean, DateTime, Integer, JSON, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./sympolab.db")
SECRET_KEY = os.getenv("SECRET_KEY", "unsafe-development-secret-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 60 * 8
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

class Base(DeclarativeBase):
    pass

class Admin(Base):
    __tablename__ = "admins"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

class Content(Base):
    __tablename__ = "content_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    resource: Mapped[str] = mapped_column(String(80), index=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

class Inquiry(Base):
    __tablename__ = "inquiries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    service: Mapped[str | None] = mapped_column(String(180), nullable=True)
    project_details: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(40), default="new")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class InquiryCreate(BaseModel):
    name: str
    email: EmailStr
    phone: str | None = None
    service: str | None = None
    project_details: str

class RecordCreate(BaseModel):
    model_config = ConfigDict(extra="allow")
    title: str | None = None

class RecordPatch(BaseModel):
    model_config = ConfigDict(extra="allow")

app = FastAPI(title="SympoLab CMS API", version="1.0.0")
origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "*").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def serialize(record: Content):
    return {"id": record.id, **record.data, "created_at": record.created_at.isoformat(), "updated_at": record.updated_at.isoformat()}

def current_admin(token: str = Depends(oauth2), db: Session = Depends(db_session)):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        admin_id = int(payload.get("sub", "0"))
    except (JWTError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"})
    admin = db.get(Admin, admin_id)
    if not admin or not admin.is_active:
        raise HTTPException(status_code=401, detail="Admin account is inactive")
    return admin

@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    email, password = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if email and password:
        with SessionLocal() as db:
            existing = db.scalar(select(Admin).where(Admin.email == email.lower()))
            if not existing:
                db.add(Admin(email=email.lower(), password_hash=pwd_context.hash(password)))
                db.commit()

@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "SympoLab CMS API"}

@app.post("/api/v1/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(db_session)):
    admin = db.scalar(select(Admin).where(Admin.email == form.username.lower()))
    if not admin or not admin.is_active or not pwd_context.verify(form.password, admin.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")
    token = jwt.encode({"sub": str(admin.id), "exp": datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_MINUTES)}, SECRET_KEY, algorithm=ALGORITHM)
    return {"access_token": token, "token_type": "bearer"}

@app.get("/api/v1/cms/public/{resource}")
def public_records(resource: str, db: Session = Depends(db_session)):
    if resource not in {"sections", "blocks", "services", "process-steps", "team", "contact-settings"}:
        raise HTTPException(404, "Unknown public resource")
    records = db.scalars(select(Content).where(Content.resource == resource).order_by(Content.id)).all()
    return [serialize(x) for x in records if x.data.get("is_published", True)]

@app.post("/api/v1/cms/inquiries", status_code=201)
def create_inquiry(payload: InquiryCreate, db: Session = Depends(db_session)):
    item = Inquiry(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "status": item.status}

@app.get("/api/v1/cms/admin/inquiries")
def list_inquiries(_: Admin = Depends(current_admin), db: Session = Depends(db_session)):
    rows = db.scalars(select(Inquiry).order_by(Inquiry.created_at.desc())).all()
    return [{"id": x.id, "name": x.name, "email": x.email, "phone": x.phone, "service": x.service, "project_details": x.project_details, "status": x.status, "created_at": x.created_at.isoformat()} for x in rows]

@app.patch("/api/v1/cms/admin/inquiries/{item_id}")
def update_inquiry(item_id: int, payload: dict, _: Admin = Depends(current_admin), db: Session = Depends(db_session)):
    item = db.get(Inquiry, item_id)
    if not item:
        raise HTTPException(404, "Inquiry not found")
    new_status = payload.get("status", item.status)
    if new_status not in {"new", "in_progress", "replied", "closed"}:
        raise HTTPException(422, "Invalid inquiry status")
    item.status = new_status
    db.commit()
    return {"id": item.id, "status": item.status}

@app.get("/api/v1/cms/admin/{resource}")
def list_records(resource: str, _: Admin = Depends(current_admin), db: Session = Depends(db_session)):
    if resource not in {"sections", "blocks", "services", "process-steps", "team", "contact-settings"}:
        raise HTTPException(404, "Unknown resource")
    rows = db.scalars(select(Content).where(Content.resource == resource).order_by(Content.id)).all()
    return [serialize(x) for x in rows]

@app.post("/api/v1/cms/admin/{resource}", status_code=201)
def create_record(resource: str, payload: dict, _: Admin = Depends(current_admin), db: Session = Depends(db_session)):
    if resource not in {"sections", "blocks", "services", "process-steps", "team", "contact-settings"}:
        raise HTTPException(404, "Unknown resource")
    item = Content(resource=resource, data=payload)
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize(item)

@app.patch("/api/v1/cms/admin/{resource}/{item_id}")
def patch_record(resource: str, item_id: int, payload: dict, _: Admin = Depends(current_admin), db: Session = Depends(db_session)):
    item = db.get(Content, item_id)
    if not item or item.resource != resource:
        raise HTTPException(404, "Record not found")
    data = dict(item.data)
    data.update(payload)
    item.data = data
    db.commit()
    db.refresh(item)
    return serialize(item)

@app.delete("/api/v1/cms/admin/{resource}/{item_id}", status_code=204)
def delete_record(resource: str, item_id: int, _: Admin = Depends(current_admin), db: Session = Depends(db_session)):
    item = db.get(Content, item_id)
    if not item or item.resource != resource:
        raise HTTPException(404, "Record not found")
    db.delete(item)
    db.commit()
    return None
