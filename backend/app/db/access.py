"""Explicit tenant and group predicates shared by library and retrieval queries."""

from sqlalchemy import select

from backend.app.db.models import Dataset, SourceFile


def visible_datasets(user):
    return select(Dataset).where(
        Dataset.tenant_id == user.tenant_id, Dataset.access_group.in_(user.groups)
    )


def visible_files(user):
    return select(SourceFile).where(
        SourceFile.tenant_id == user.tenant_id,
        SourceFile.dataset_id.in_(visible_datasets(user).with_only_columns(Dataset.id)),
    )
