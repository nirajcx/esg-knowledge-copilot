"""Verify the public local demo bootstrap independently of the integration fixtures."""

from argon2 import PasswordHasher
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.db.models import Account, Dataset, Organization
from scripts.seed_demo import demo_credentials, seed


def test_demo_admin_created_once(monkeypatch):
    monkeypatch.delenv("ESG_DEMO_ADMIN_PASSWORD", raising=False)
    engine = create_engine("sqlite://")
    for model in (Organization, Dataset, Account):
        model.__table__.create(engine)
    passwords = demo_credentials()
    assert len(passwords) == 6 and "northwind.admin" not in passwords
    assert passwords["admin"] != demo_credentials()["admin"] and len(passwords["admin"]) >= 20
    assert len(set(passwords.values())) == 6
    with Session(engine) as session, session.begin():
        seed(session, passwords)
        admin = session.scalar(select(Account).where(Account.username == "admin"))
        assert admin.role == "admin" and admin.finance
        assert session.get(Organization, admin.tenant_id).name == "northwind"
        assert PasswordHasher().verify(admin.password_hash, passwords["admin"])
        admin.password_hash = PasswordHasher().hash("changed")
        seed(session, demo_credentials())
        session.expire_all()
        assert PasswordHasher().verify(admin.password_hash, "changed")
        assert len(session.scalars(select(Account)).all()) == 6
