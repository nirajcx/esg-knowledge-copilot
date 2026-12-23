"""Provision two local tenants. Keep unique random passwords outside source control."""

import json
import os
from pathlib import Path
from secrets import token_urlsafe

from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import OwnerSettings
from backend.app.db.models import Account, Dataset, Organization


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
    path = Path("data/demo-accounts.json")
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        passwords = {
            f"{tenant}.{role}": token_urlsafe(20)
            for tenant in ("northwind", "contoso")
            for role in ("admin", "analyst", "finance")
        }
        with open(path, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as output:
            json.dump(passwords, output, indent=2)
    with Session(OwnerSettings().connect()) as session, session.begin():
        seed(session, json.loads(path.read_text()))
    print("Local demo accounts initialized. Credentials stay in data/demo-accounts.json")
