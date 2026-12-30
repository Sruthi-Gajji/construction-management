import hashlib, hmac, os, secrets
from datetime import date, datetime, timedelta, timezone
from typing import Literal, get_args
import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, Numeric, String, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

DATABASE_URL = os.getenv("DATABASE_URL", "")
if not DATABASE_URL.startswith("mysql"):
    raise SystemExit("Set DATABASE_URL to your MySQL database first")
engine = create_engine(DATABASE_URL)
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

class Location(Base):
    __tablename__ = "locations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    city: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(250), default="")
    active: Mapped[bool] = mapped_column(default=True)

class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(String(150), unique=True)

    description: Mapped[str] = mapped_column(String(500), default="")

    location_id: Mapped[int] = mapped_column()

    project_manager_id: Mapped[int | None] = mapped_column(
        nullable=True
    )

    estimated_budget: Mapped[float] = mapped_column(Numeric(15, 2, asdecimal=False), default=0.0)

    start_date: Mapped[str] = mapped_column(String(20))

    end_date: Mapped[str] = mapped_column(String(20))

    status: Mapped[str] = mapped_column(
        String(30), default="Planning"
    )

    active: Mapped[bool] = mapped_column(default=True)

class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    time: Mapped[str] = mapped_column(String(40))
    user_email: Mapped[str] = mapped_column(String(150))
    action: Mapped[str] = mapped_column(String(300))

Base.metadata.create_all(engine)
app = FastAPI()
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/login")

class NewUser(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=5, max_length=150)
    password: str = Field(min_length=8)
    role: Role

Status = Literal["Planning", "In Progress", "On Hold", "Completed"]

class PasswordReset(BaseModel):
    password: str = Field(min_length=8)

class Changes(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    email: str | None = Field(default=None, min_length=5, max_length=150)
    role: Role | None = None
    active: bool | None = None

class NewLocation(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    address: str = ""

class LocationChanges(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    state: str | None = Field(default=None, min_length=2, max_length=100)
    address: str | None = None

class NewProject(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    description: str = ""
    location_id: int
    project_manager_id: int | None = None
    estimated_budget: float = Field(default=0.0, ge=0)
    start_date: date
    end_date: date
    status: Status = "Planning"


class ProjectChanges(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    description: str | None = None
    location_id: int | None = None
    project_manager_id: int | None = None
    estimated_budget: float | None = Field(default=None, ge=0)
    start_date: date | None = None
    end_date: date | None = None
    status: Status | None = None

def hash_password(password, salt=None):
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600_000)
    return salt.hex() + ":" + digest.hex()

def check_password(password, stored):
    salt = bytes.fromhex(stored.split(":")[0])
    return hmac.compare_digest(hash_password(password, salt), stored)

def public(u):
    return {"id": u.id, "name": u.name, "email": u.email, "role": u.role, "active": u.active}

def log(db, admin, action):
    db.add(AuditLog(time=datetime.now(timezone.utc).isoformat(),
                    user_email=admin["email"], action=action))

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
        expires = datetime.now(timezone.utc) + timedelta(minutes=int(get_setting("session_minutes")))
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
        log(db, admin, f"Created user {email} as {data.role}")
        db.commit()
        return public(user)

@app.patch("/api/users/{user_id}")
def update_user(user_id: int, data: Changes, admin=Depends(admin_only)):
    changes = data.model_dump(exclude_none=True)
    if user_id == admin["id"] and ("role" in changes or "active" in changes):
        raise HTTPException(400, "You cannot change your own role or status")
    with Session(engine) as db:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, "User not found")
        if "email" in changes:
            changes["email"] = changes["email"].lower()
            if db.scalar(select(User).where(User.email == changes["email"], User.id != user_id)):
                raise HTTPException(409, "Email already exists")
        for key, value in changes.items():
            setattr(user, key, value)
        log(db, admin, f"Updated user {user.email}: {changes}"[:300])
        db.commit()
        return public(user)

@app.patch("/api/users/{user_id}/password")
def reset_password(user_id: int, data: PasswordReset, admin=Depends(admin_only)):
    with Session(engine) as db:
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(404, "User not found")
        user.password_hash = hash_password(data.password)
        log(db, admin, f"Reset password for {user.email}")
        db.commit()
        return {"message": "Password reset"}

@app.get("/api/audit-logs")
def list_audit_logs(admin=Depends(admin_only)):
    with Session(engine) as db:
        rows = db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(200))
        return [{"id": r.id, "time": r.time, "user": r.user_email, "action": r.action} for r in rows]

def public_location(location):
    return {
        "id": location.id,
        "name": location.name,
        "city": location.city,
        "state": location.state,
        "address": location.address,
        "active": location.active
    }


@app.post("/api/locations")
def create_location(data: NewLocation, admin=Depends(admin_only)):
    with Session(engine) as db:
        existing = db.scalar(
            select(Location).where(Location.name == data.name)
        )

        if existing:
            raise HTTPException(409, "Location already exists")

        location = Location(**data.model_dump())
        db.add(location)
        log(db, admin, f"Created location {data.name}")
        db.commit()
        db.refresh(location)

        return public_location(location)


@app.get("/api/locations")
def list_locations(admin=Depends(admin_only)):
    with Session(engine) as db:
        locations = db.scalars(select(Location)).all()
        return [public_location(location) for location in locations]


@app.patch("/api/locations/{location_id}")
def update_location(
    location_id: int,
    data: LocationChanges,
    admin=Depends(admin_only)
):
    with Session(engine) as db:
        location = db.get(Location, location_id)

        if not location:
            raise HTTPException(404, "Location not found")

        changes = data.model_dump(exclude_unset=True)

        if not changes or any(value is None for value in changes.values()):
            raise HTTPException(400, "Provide valid location details")

        if "name" in changes:
            existing = db.scalar(
                select(Location).where(
                    Location.name == changes["name"],
                    Location.id != location_id
                )
            )
            if existing:
                raise HTTPException(409, "Location name already exists")

        for key, value in changes.items():
            setattr(location, key, value)

        log(db, admin, f"Updated location {location.name}")
        db.commit()
        db.refresh(location)

        return public_location(location)


@app.patch("/api/locations/{location_id}/status")
def toggle_location_status(
    location_id: int,
    admin=Depends(admin_only)
):
    with Session(engine) as db:
        location = db.get(Location, location_id)

        if not location:
            raise HTTPException(404, "Location not found")

        location.active = not location.active
        log(db, admin, f"{'Activated' if location.active else 'Deactivated'} location {location.name}")

        db.commit()
        db.refresh(location)

        return public_location(location)

# CREATE PROJECT
@app.post("/api/projects")
def create_project(
    data: NewProject,
    admin: User = Depends(admin_only)
):
    with Session(engine) as session:

        location = session.get(Location, data.location_id)

        if not location or not location.active:
            raise HTTPException(
                status_code=400,
                detail="Invalid or inactive location"
            )

        if data.project_manager_id is not None:
            manager = session.get(User, data.project_manager_id)

            if not manager or not manager.active:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid or inactive project manager"
                )

            if manager.role != "Project Manager":
                raise HTTPException(
                    status_code=400,
                    detail="Selected user is not a Project Manager"
                )

        existing = session.scalar(
            select(Project).where(Project.name == data.name)
        )

        if existing:
            raise HTTPException(
                status_code=409,
                detail="Project name already exists"
            )

        if data.end_date < data.start_date:
            raise HTTPException(400, "End date is before start date")

        values = data.model_dump()
        values["start_date"] = data.start_date.isoformat()
        values["end_date"] = data.end_date.isoformat()
        project = Project(**values)

        session.add(project)
        log(session, admin, f"Created project {data.name}")
        session.commit()
        session.refresh(project)

        return {
            "message": "Project created successfully",
            "project": {
                "id": project.id,
                "name": project.name,
                "description": project.description,
                "location_id": project.location_id,
                "project_manager_id": project.project_manager_id,
                "estimated_budget": project.estimated_budget,
                "start_date": project.start_date,
                "end_date": project.end_date,
                "status": project.status,
                "active": project.active
            }
        }


# VIEW ALL PROJECTS
@app.get("/api/projects")
def get_projects(admin: User = Depends(admin_only)):

    with Session(engine) as session:
        projects = session.scalars(
            select(Project)
        ).all()

        result = []

        for project in projects:
            location = session.get(Location, project.location_id)

            manager = (
                session.get(User, project.project_manager_id)
                if project.project_manager_id else None
            )

            result.append({
                "id": project.id,
                "name": project.name,
                "description": project.description,
                "location_id": project.location_id,
                "location_name": location.name if location else None,
                "project_manager_id": project.project_manager_id,
                "project_manager_name": manager.name if manager else None,
                "estimated_budget": project.estimated_budget,
                "start_date": project.start_date,
                "end_date": project.end_date,
                "status": project.status,
                "active": project.active
            })

        return result


# EDIT PROJECT
@app.patch("/api/projects/{project_id}")
def update_project(
    project_id: int,
    data: ProjectChanges,
    admin: User = Depends(admin_only)
):
    with Session(engine) as session:

        project = session.get(Project, project_id)

        if not project:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        changes = data.model_dump(exclude_unset=True, mode="json")

        # only the project manager may be cleared
        if any(v is None for k, v in changes.items() if k != "project_manager_id"):
            raise HTTPException(400, "Provide valid project details")

        start = changes.get("start_date", project.start_date)
        end = changes.get("end_date", project.end_date)
        if ("start_date" in changes or "end_date" in changes) and end < start:
            raise HTTPException(400, "End date is before start date")

        if "location_id" in changes:
            location = session.get(Location, changes["location_id"])

            if not location or not location.active:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid or inactive location"
                )

        if "project_manager_id" in changes:
            manager_id = changes["project_manager_id"]

            if manager_id is not None:
                manager = session.get(User, manager_id)

                if not manager or not manager.active:
                    raise HTTPException(
                        status_code=400,
                        detail="Invalid or inactive project manager"
                    )

                if manager.role != "Project Manager":
                    raise HTTPException(
                        status_code=400,
                        detail="Selected user is not a Project Manager"
                    )

        if "name" in changes:
            existing = session.scalar(
                select(Project).where(
                    Project.name == changes["name"],
                    Project.id != project_id
                )
            )

            if existing:
                raise HTTPException(
                    status_code=409,
                    detail="Project name already exists"
                )

        for key, value in changes.items():
            setattr(project, key, value)

        log(session, admin, f"Updated project {project.name}: {', '.join(changes)}"[:300])
        session.commit()
        session.refresh(project)

        return {"message": "Project updated successfully"}


# ACTIVATE / DEACTIVATE PROJECT
@app.patch("/api/projects/{project_id}/status")
def change_project_status(
    project_id: int,
    admin: User = Depends(admin_only)
):
    with Session(engine) as session:

        project = session.get(Project, project_id)

        if not project:
            raise HTTPException(
                status_code=404,
                detail="Project not found"
            )

        project.active = not project.active
        log(session, admin, f"{'Activated' if project.active else 'Deactivated'} project {project.name}")

        session.commit()

        return {
            "message": "Project status updated successfully",
            "active": project.active
        }

# ---------- PERMISSIONS AND SETTINGS ----------
PERMISSIONS = {
    "view_reports": "View project reports",
    "manage_finance": "Manage expenses and investments",
    "manage_project": "Manage assigned project",
    "update_progress": "Update site progress",
    "manage_stock": "Manage material stock",
}
DEFAULT_PERMISSIONS = {"CEO": "view_reports", "Finance Manager": "manage_finance",
    "Project Manager": "manage_project", "Site Engineer": "update_progress",
    "Storekeeper": "manage_stock"}
DEFAULT_SETTINGS = {"company_name": "My Construction Company", "session_minutes": "60"}

class RolePermission(Base):
    __tablename__ = "role_permissions"
    role: Mapped[str] = mapped_column(String(50), primary_key=True)
    permission: Mapped[str] = mapped_column(String(50), primary_key=True)

class Setting(Base):
    __tablename__ = "settings"
    name: Mapped[str] = mapped_column(String(50), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))

Base.metadata.create_all(engine)

with Session(engine) as db:
    if not db.get(Setting, "seeded"):  # add default permissions only once
        db.add_all(RolePermission(role=r, permission=p) for r, p in DEFAULT_PERMISSIONS.items())
        db.add(Setting(name="seeded", value="yes"))
        db.commit()

def get_setting(name):
    with Session(engine) as db:
        row = db.get(Setting, name)
        return row.value if row else DEFAULT_SETTINGS[name]

# For future dashboards: user=Depends(require("manage_finance"))
def require(permission):
    def check(token: str = Depends(oauth2)):
        try:
            user_id = int(jwt.decode(token, SECRET_KEY, algorithms=["HS256"])["sub"])
        except jwt.InvalidTokenError:
            raise HTTPException(401, "Please log in again")
        with Session(engine) as db:
            user = db.get(User, user_id)
            if not user or not user.active:
                raise HTTPException(401, "Please log in again")
            if user.role != "Admin" and not db.get(RolePermission, (user.role, permission)):
                raise HTTPException(403, "You do not have permission")
            return public(user)
    return check

class PermissionList(BaseModel):
    permissions: list[str]

class SystemSettings(BaseModel):
    company_name: str = Field(min_length=1, max_length=100)
    session_minutes: int = Field(ge=5, le=720)

@app.get("/api/permissions")
def list_permissions(admin=Depends(admin_only)):
    with Session(engine) as db:
        roles = {r: [] for r in get_args(Role) if r != "Admin"}
        for row in db.scalars(select(RolePermission)):
            if row.role in roles:
                roles[row.role].append(row.permission)
        return {"permissions": PERMISSIONS, "roles": roles}

@app.put("/api/permissions/{role}")
def save_permissions(role: Role, data: PermissionList, admin=Depends(admin_only)):
    wanted = set(data.permissions)
    if role == "Admin" or not wanted <= set(PERMISSIONS):
        raise HTTPException(400, "Invalid role or permission")
    with Session(engine) as db:
        for row in db.scalars(select(RolePermission).where(RolePermission.role == role)).all():
            db.delete(row)
        db.flush()
        db.add_all(RolePermission(role=role, permission=p) for p in wanted)
        log(db, admin, f"Changed permissions for {role}")
        db.commit()
        return {"message": "Saved"}

@app.get("/api/settings")
def read_settings(admin=Depends(admin_only)):
    return {name: get_setting(name) for name in DEFAULT_SETTINGS}

@app.put("/api/settings")
def save_settings(data: SystemSettings, admin=Depends(admin_only)):
    with Session(engine) as db:
        for name, value in data.model_dump().items():
            db.merge(Setting(name=name, value=str(value)))
        log(db, admin, "Changed system settings")
        db.commit()
        return {"message": "Saved"}


# ---------- PROJECT MANAGER ----------
def pm_only(user=Depends(require("manage_project"))):
    if user["role"] != "Project Manager":
        raise HTTPException(403, "Project Managers only")
    return user

@app.get("/api/pm/projects")
def pm_projects(user=Depends(pm_only)):
    with Session(engine) as db:
        rows = db.execute(
            select(Project, Location.name)
            .join(Location, Location.id == Project.location_id)
            .where(Project.project_manager_id == user["id"], Project.active == True)
        )
        return [{"id": p.id, "name": p.name, "location": location,
                 "budget": p.estimated_budget, "start_date": p.start_date,
                 "end_date": p.end_date, "status": p.status}
                for p, location in rows]