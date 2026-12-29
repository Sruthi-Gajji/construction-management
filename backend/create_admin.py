from getpass import getpass
from sqlalchemy.orm import Session
from main import engine, User, hash_password

email = input("Admin email: ").strip().lower()
password = getpass("Password (8+ characters, hidden): ")
if len(password) < 8:
    raise SystemExit("Password too short")

with Session(engine) as db:
    db.add(User(name="Admin", email=email, role="Admin",
                password_hash=hash_password(password)))
    db.commit()
print("Admin created")