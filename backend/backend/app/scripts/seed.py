"""Seed demo organization + admin user.

Usage (from backend with venv active):
  python -m app.scripts.seed
"""

from __future__ import annotations

from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from app.core.config import settings
from app.core.db import init_db
from app.core.mongo import transaction
from app.core.security import hash_password, slugify
from app.core.store import Store
from app.models.entities import Membership, Organization, OrgRole, User


def seed() -> None:
    init_db()
    store = Store()
    email = settings.seed_admin_email.lower().strip()
    existing = store.get_user_by_email(email)
    if existing:
        print(f"Seed user already exists: {email}")
        return

    legacy = store.get_user_by_email("admin@tradedoc.local")
    if legacy:
        legacy.email = email
        legacy.password_hash = hash_password(settings.seed_admin_password)
        legacy.email_verified_at = datetime.now(timezone.utc)
        store.save_user(legacy)
        print(f"Updated legacy seed user -> {email}")
        print(f"  password: {settings.seed_admin_password}")
        return

    user = User(
        email=email,
        password_hash=hash_password(settings.seed_admin_password),
        full_name="TradeDoc Admin",
        email_verified_at=datetime.now(timezone.utc),
    )
    slug = slugify(settings.seed_org_name)
    org = store.get_organization_by_slug(slug)
    try:
        with transaction():
            store.insert_user(user)
            if not org:
                org = Organization(name=settings.seed_org_name, slug=slug)
                store.insert_organization(org)
            if not store.get_membership(user.id, org.id):
                store.insert_membership(
                    Membership(user_id=user.id, organization_id=org.id, role=OrgRole.owner)
                )
    except DuplicateKeyError:
        print(f"Seed user already exists: {email}")
        return

    print("Seeded admin user")
    print(f"  email:    {email}")
    print(f"  password: {settings.seed_admin_password}")
    print(f"  org:      {org.name} ({org.id})")


if __name__ == "__main__":
    seed()
