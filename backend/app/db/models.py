"""Tenant-owned records use composite foreign keys to prevent cross-tenant links."""

from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(unique=True)


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        CheckConstraint("role IN ('admin','analyst')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str] = mapped_column(deferred=True)
    role: Mapped[str]
    finance: Mapped[bool] = mapped_column(default=False)
    active: Mapped[bool] = mapped_column(default=True)

    @property
    def groups(self) -> tuple[str, ...]:
        return ("staff", "finance") if self.finance else ("staff",)


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "name"),
        CheckConstraint("access_group IN ('staff','finance')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    access_group: Mapped[str]


class SourceFile(Base):
    """Each accepted upload adds one version to an append-only dataset and doubles as a job."""

    __tablename__ = "source_files"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        ForeignKeyConstraint(["tenant_id", "uploaded_by"], ["accounts.tenant_id", "accounts.id"]),
        UniqueConstraint("tenant_id", "id"),
        UniqueConstraint("tenant_id", "dataset_id", "sha256"),
        UniqueConstraint("tenant_id", "dataset_id", "version"),
        CheckConstraint("status IN ('queued','processing','ready','failed','deleted')"),
        Index("ix_jobs_due", "status", "available_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    dataset_id: Mapped[UUID]
    uploaded_by: Mapped[UUID]
    version: Mapped[int]
    filename: Mapped[str]
    sha256: Mapped[str]
    content: Mapped[bytes] = mapped_column(deferred=True)
    status: Mapped[str] = mapped_column(default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None]
    warnings: Mapped[list[str]] = mapped_column(JSONB, default=list)
    pages: Mapped[int] = mapped_column(default=0)
    passage_count: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    request_id: Mapped[UUID]


class Passage(Base):
    __tablename__ = "passages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "file_id"], ["source_files.tenant_id", "source_files.id"]
        ),
        Index("ix_passage_file", "tenant_id", "file_id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    file_id: Mapped[UUID]
    text: Mapped[str]
    section: Mapped[str | None]
    page: Mapped[int | None]
    sheet: Mapped[str | None]
    row: Mapped[int | None]
    fields: Mapped[dict | None] = mapped_column(JSONB)
    bge_small_v15: Mapped[list[float] | None] = mapped_column(Vector(384), deferred=True)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "actor_id"], ["accounts.tenant_id", "accounts.id"]),
        Index("ix_audit_tenant_time", "tenant_id", "created_at"),
        {"implicit_returning": False},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    actor_id: Mapped[UUID]
    request_id: Mapped[UUID]
    action: Mapped[str]
    target_id: Mapped[UUID | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "owner_id"], ["accounts.tenant_id", "accounts.id"]),
        UniqueConstraint("tenant_id", "owner_id", "id"),
        Index("ix_conversation_owner", "tenant_id", "owner_id", "updated_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    title: Mapped[str]
    turn_count: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Turn(Base):
    """One immutable question/answer pair. Only the owner's feedback is editable."""

    __tablename__ = "chat_turns"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "owner_id", "conversation_id"],
            ["conversations.tenant_id", "conversations.owner_id", "conversations.id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("conversation_id", "position"),
        CheckConstraint("rating IN ('up','down')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    conversation_id: Mapped[UUID]
    position: Mapped[int]
    question: Mapped[str]
    scope: Mapped[str]
    response: Mapped[dict] = mapped_column(JSONB)
    context: Mapped[dict | None] = mapped_column(JSONB)
    latency_ms: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    rating: Mapped[str | None]
    reason: Mapped[str | None]
    feedback_category: Mapped[str | None]
    feedback_correction: Mapped[str | None]


class ChatUsageEvent(Base):
    """Aggregate-only usage telemetry (zero prompt/answer/source text). Admin-read RLS."""

    __tablename__ = "chat_usage_events"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["organizations.id"]),
        ForeignKeyConstraint(["tenant_id", "user_id"], ["accounts.tenant_id", "accounts.id"]),
        CheckConstraint(
            "status IN ('answered','partial','not_found','needs_clarification','refused')",
            name="ck_chat_usage_events_status",
        ),
        CheckConstraint("latency_ms >= 0", name="ck_chat_usage_events_latency"),
        Index("ix_chat_usage_events_tenant_time", "tenant_id", "created_at"),
        {"implicit_returning": False},
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    user_id: Mapped[UUID]
    status: Mapped[str]
    serving_mode: Mapped[str]
    used_generator: Mapped[bool] = mapped_column(default=False)
    latency_ms: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FeedbackReview(Base):
    """RLS-protected admin review queue entry derived from user chat feedback."""

    __tablename__ = "feedback_reviews"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["organizations.id"]),
        ForeignKeyConstraint(["tenant_id", "owner_id"], ["accounts.tenant_id", "accounts.id"]),
        ForeignKeyConstraint(["tenant_id", "reviewed_by"], ["accounts.tenant_id", "accounts.id"]),
        ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "converted_dataset_id"], ["datasets.tenant_id", "datasets.id"]
        ),
        ForeignKeyConstraint(["message_id"], ["chat_turns.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "message_id", name="uq_feedback_reviews_message"),
        CheckConstraint("rating IN ('up','down')", name="ck_feedback_reviews_rating"),
        CheckConstraint(
            "category IS NULL OR category IN ("
            "'inaccurate_answer','missing_information','incorrect_citation',"
            "'incomplete_answer','unsafe_response')",
            name="ck_feedback_reviews_category",
        ),
        CheckConstraint(
            "status IN ('pending','converted','dismissed','rejected_unsafe','rating_only')",
            name="ck_feedback_reviews_status",
        ),
        Index("ix_feedback_reviews_queue", "tenant_id", "status", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    message_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    dataset_id: Mapped[UUID | None]
    source_file_id: Mapped[UUID | None]
    source_passage_id: Mapped[UUID | None]
    source_sha256: Mapped[str | None]
    source_location: Mapped[dict | None] = mapped_column(JSONB)
    question: Mapped[str]
    assistant_answer: Mapped[str]
    rating: Mapped[str]
    category: Mapped[str | None]
    reason: Mapped[str | None]
    correction: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="pending")
    converted_dataset_id: Mapped[UUID | None]
    converted_example_id: Mapped[UUID | None]
    reviewed_by: Mapped[UUID | None]
    review_note: Mapped[str | None]
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Studio(Base):
    """One bounded review workspace per data access boundary."""

    __tablename__ = "studios"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        ForeignKeyConstraint(["tenant_id", "owner_id"], ["accounts.tenant_id", "accounts.id"]),
    )
    dataset_id: Mapped[UUID] = mapped_column(primary_key=True)
    tenant_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    reserved: Mapped[list[str | dict]] = mapped_column(JSONB)
    examples: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    revision: Mapped[int] = mapped_column(default=1)


class TrainingRun(Base):
    __tablename__ = "training_runs"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        ForeignKeyConstraint(["tenant_id", "owner_id"], ["accounts.tenant_id", "accounts.id"]),
        UniqueConstraint("dataset_id", "version"),
        UniqueConstraint("tenant_id", "dataset_id", "id", name="uq_training_runs_scope"),
        CheckConstraint(
            "status IN ('queued','exported','cancelled','candidate','published','retired')"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    dataset_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    version: Mapped[int]
    snapshot: Mapped[dict] = mapped_column(JSONB, deferred=True)
    digest: Mapped[str]
    settings: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str]
    report: Mapped[dict | None] = mapped_column(JSONB)
    evaluation: Mapped[dict | None] = mapped_column(JSONB)
    events: Mapped[list[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CandidateEvaluation(Base):
    """Blinded independent A/B evaluation packet and gate result for one candidate run."""

    __tablename__ = "candidate_evaluations"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        ForeignKeyConstraint(["tenant_id", "owner_id"], ["accounts.tenant_id", "accounts.id"]),
        ForeignKeyConstraint(["tenant_id", "graded_by"], ["accounts.tenant_id", "accounts.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "dataset_id", "run_id"],
            ["training_runs.tenant_id", "training_runs.dataset_id", "training_runs.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "dataset_id", "baseline_run_id"],
            ["training_runs.tenant_id", "training_runs.dataset_id", "training_runs.id"],
        ),
        CheckConstraint("status IN ('pending','graded')"),
        Index("ix_candidate_evals_run", "tenant_id", "dataset_id", "run_id", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID]
    dataset_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    run_id: Mapped[UUID]
    baseline_run_id: Mapped[UUID | None]
    independent_set_sha256: Mapped[str]
    cases_count: Mapped[int]
    generator_calls: Mapped[int]
    blind_packet: Mapped[list[dict]] = mapped_column(JSONB)
    answer_key: Mapped[dict] = mapped_column(JSONB, deferred=True)
    records: Mapped[dict] = mapped_column(JSONB, deferred=True)
    status: Mapped[str] = mapped_column(default="pending")
    result: Mapped[dict | None] = mapped_column(JSONB)
    graded_by: Mapped[UUID | None]
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ActiveRelease(Base):
    """Active published adapter pointer and rollback target for one dataset boundary."""

    __tablename__ = "active_releases"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        ForeignKeyConstraint(["tenant_id", "updated_by"], ["accounts.tenant_id", "accounts.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "dataset_id", "run_id"],
            ["training_runs.tenant_id", "training_runs.dataset_id", "training_runs.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "dataset_id", "previous_run_id"],
            ["training_runs.tenant_id", "training_runs.dataset_id", "training_runs.id"],
        ),
    )
    dataset_id: Mapped[UUID] = mapped_column(primary_key=True)
    tenant_id: Mapped[UUID]
    run_id: Mapped[UUID | None]
    previous_run_id: Mapped[UUID | None]
    updated_by: Mapped[UUID]
    reason: Mapped[str]
    release_meta: Mapped[dict | None] = mapped_column(JSONB)
    history: Mapped[list[dict]] = mapped_column(JSONB, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
