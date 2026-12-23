"""Provision two local tenants. Use a public starter login only for the local demo."""

import json
import os
from pathlib import Path
from secrets import token_urlsafe

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import OwnerSettings
from backend.app.db.models import Account, Dataset, Organization


def demo_credentials():
    """Generate unique high-entropy local credentials (no hardcoded default password)."""
    passwords = {
        f"{tenant}.{role}": token_urlsafe(20)
        for tenant in ("northwind", "contoso")
        for role in ("admin", "analyst", "finance")
        if (tenant, role) != ("northwind", "admin")
    }
    admin_pw = os.environ.get("ESG_DEMO_ADMIN_PASSWORD") or token_urlsafe(20)
    return {"admin": admin_pw, **passwords}


def seed(db: Session, passwords: dict[str, str]):
    hasher = PasswordHasher()
    for name in ("northwind", "contoso"):
        if db.scalar(select(Organization.id).where(Organization.name == name)):
            continue
        org = Organization(name=name)
        db.add(org)
        db.flush()
        for group in ("staff", "finance"):
            db.add(Dataset(tenant_id=org.id, name=group.title(), access_group=group))
        for role in ("admin", "analyst", "finance"):
            username = f"{name}.{role}"
            # Older installations and isolated tests use tenant-qualified account names.
            if username == "northwind.admin" and "admin" in passwords:
                username = "admin"
            db.add(
                Account(
                    tenant_id=org.id,
                    username=username,
                    role="admin" if role == "admin" else "analyst",
                    finance=role in ("admin", "finance"),
                    password_hash=hasher.hash(passwords[username]),
                )
            )


if __name__ == "__main__":
    settings = OwnerSettings()
    if settings.db_host not in {"localhost", "127.0.0.1", "::1"}:
        raise RuntimeError("Demo accounts require local PostgreSQL.")
    path = Path("data/demo-accounts.json")
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        passwords = demo_credentials()
        with open(path, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as output:
            json.dump(passwords, output, indent=2)
    with Session(settings.connect()) as session, session.begin():
        seed(session, json.loads(path.read_text()))
    print("Local demo accounts initialized. Credentials stay in data/demo-accounts.json")
