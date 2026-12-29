import hashlib, hmac, os, secrets
from datetime import datetime, timedelta, timezone
from typing import Literal
import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, String, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///app.db"))
# Without SECRET_KEY set, everyone is logged out when the server restarts
SECRET_KEY = os.getenv("SECRET_KEY") or secrets.token_hex(32)

Role = Literal["Admin", "CEO", "Operations Manager", "Finance Manager",
    "Procurement Manager", "HR Manager", "Project Manager", "Site Engineer",
    "Supervisor", "Planning Engineer", "Quality Engineer", "Safety Officer",
    "Storekeeper", "Worker"]

class Base(DeclarativeBase):
    pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(150), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(50))
    active: Mapped[bool] = mapped_column(default=True)

Base.metadata.create_all(engine)
app = FastAPI()
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/login")

class NewUser(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=5, max_length=150)
    password: str = Field(min_length=8)
    role: Role

class Changes(BaseModel):
    role: Role | None = None
    active: bool | None = None

def hash_password(password, salt=None):
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    return salt.hex() + ":" + digest.hex()

def check_password(password, stored):
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)

def public(u):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.active}

def admin_only(token: str = Depends(oauth2)):
    try:
        user_id = int(jwt.decode(token, SECRET_KEY, algorithms=["HS256"])["sub"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Please log in again")
    with Session(engine) as db:
        user = db.get(User, user_id)
        if not user or not user.active:
            raise HTTPException(401, "Please log in again")
        if user.role != "Admin":
            raise HTTPException(403, "Admin only")
        return public(user)

@app.post("/api/login")
def login(form: OAuth2PasswordRequestForm = Depends()):
    with Session(engine) as db:
        user = db.scalar(select(User).where(User.email == form.username.lower()))
        if not user or not user.active or not check_password(form.password, user.password_hash):
            raise HTTPException(401, "Wrong email or password")
        expires = datetime.now(timezone.utc) + timedelta(hours=1)
        token = jwt.encode({"sub": str(user.id), "exp": expires}, SECRET_KEY, algorithm="HS256")
        return {"access_token": token, "token_type": "bearer", "user": public(user)}

@app.get("/api/admin/dashboard")
def dashboard(admin=Depends(admin_only)):
    with Session(engine) as db:
        users = db.scalars(select(User)).all()
        by_role = {}
        for u in users:
            by_role[u.role] = by_role.get(u.role, 0) + 1
        active = sum(u.active for u in users)
        return {"total": len(users), "active": active,
                "inactive": len(users) - active, "by_role": by_role}

@app.get("/api/users")
def list_users(admin=Depends(admin_only)):
    with Session(engine) as db:
        return [public(u) for u in db.scalars(select(User))]

@app.post("/api/users")
def create_user(data: NewUser, admin=Depends(admin_only)):
    with Session(engine) as db:
        email = data.email.lower()
        if db.scalar(select(User).where(User.email == email)):
            raise HTTPException(409, "Email already exists")
        user = User(name=data.name, email=email, role=data.role,
                    password_hash=hash_password(data.password))
        db.add(user)
        db.commit()
        return public(user)

@app.patch("/api/users/{user_id}")
def update_user(user_id: int, data: Changes, admin=Depends(admin_only)):
    if user_id == admin["id"]:
        raise HTTPException(400, "You cannot change your own role or status")
    with Session(engine) as db:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, "User not found")
        for key, value in data.model_dump(exclude_none=True).items():
            setattr(user, key, value)
        db.commit()
        return public(user)