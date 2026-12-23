"""Blinded candidate evaluations, active release registry and rollback history."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0006"
down_revision = "0005"


def upgrade():
    op.create_unique_constraint(
        "uq_training_runs_scope", "training_runs", ["tenant_id", "dataset_id", "id"]
    )
    op.add_column("training_runs", sa.Column("evaluation", JSONB()))
    op.drop_constraint("training_runs_status_check", "training_runs", type_="check")
    op.create_check_constraint(
        "training_runs_status_check",
        "training_runs",
        "status IN ('queued','exported','cancelled','candidate','published','retired')",
    )
    op.execute("GRANT UPDATE (evaluation) ON training_runs TO esg_api")

    op.create_table(
        "candidate_evaluations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("dataset_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("baseline_run_id", sa.Uuid()),
        sa.Column("independent_set_sha256", sa.String(), nullable=False),
        sa.Column("cases_count", sa.Integer(), nullable=False),
        sa.Column("generator_calls", sa.Integer(), nullable=False),
        sa.Column("blind_packet", JSONB(), nullable=False),
        sa.Column("answer_key", JSONB(), nullable=False),
        sa.Column("records", JSONB(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("result", JSONB()),
        sa.Column("graded_by", sa.Uuid()),
        sa.Column("graded_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        sa.ForeignKeyConstraint(["tenant_id", "owner_id"], ["accounts.tenant_id", "accounts.id"]),
        sa.ForeignKeyConstraint(["tenant_id", "graded_by"], ["accounts.tenant_id", "accounts.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "dataset_id", "run_id"],
            ["training_runs.tenant_id", "training_runs.dataset_id", "training_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "dataset_id", "baseline_run_id"],
            ["training_runs.tenant_id", "training_runs.dataset_id", "training_runs.id"],
        ),
        sa.CheckConstraint("status IN ('pending','graded')"),
    )
    op.create_index(
        "ix_candidate_evals_run",
        "candidate_evaluations",
        ["tenant_id", "dataset_id", "run_id", "created_at"],
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE (status, result, graded_by, graded_at) "
        "ON candidate_evaluations TO esg_api"
    )
    op.execute("ALTER TABLE candidate_evaluations ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY studio_admin ON candidate_evaluations TO esg_api USING (
            EXISTS (SELECT 1 FROM accounts a
                WHERE a.id=nullif(current_setting('app.actor',true),'')::uuid
                AND a.tenant_id=candidate_evaluations.tenant_id AND a.active AND a.role='admin')
            AND EXISTS (SELECT 1 FROM datasets d WHERE d.id=candidate_evaluations.dataset_id
                AND d.tenant_id=candidate_evaluations.tenant_id)
        )
    """)

    op.create_table(
        "active_releases",
        sa.Column("dataset_id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid()),
        sa.Column("previous_run_id", sa.Uuid()),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("release_meta", JSONB()),
        sa.Column("history", JSONB(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["tenant_id", "dataset_id"], ["datasets.tenant_id", "datasets.id"]),
        sa.ForeignKeyConstraint(["tenant_id", "updated_by"], ["accounts.tenant_id", "accounts.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "dataset_id", "run_id"],
            ["training_runs.tenant_id", "training_runs.dataset_id", "training_runs.id"],
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "dataset_id", "previous_run_id"],
            ["training_runs.tenant_id", "training_runs.dataset_id", "training_runs.id"],
        ),
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE "
        "(run_id, previous_run_id, updated_by, reason, release_meta, history, updated_at) "
        "ON active_releases TO esg_api"
    )
    op.execute("ALTER TABLE active_releases ENABLE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY release_read ON active_releases FOR SELECT TO esg_api USING (
            EXISTS (SELECT 1 FROM datasets d
                WHERE d.id=active_releases.dataset_id
                AND d.tenant_id=active_releases.tenant_id)
        )
    """)
    for action, clause in (
        ("INSERT", "WITH CHECK"),
        ("UPDATE", "USING"),
    ):
        extra = (
            """ WITH CHECK (
                EXISTS (SELECT 1 FROM accounts a
                    WHERE a.id=nullif(current_setting('app.actor',true),'')::uuid
                    AND a.tenant_id=active_releases.tenant_id AND a.active AND a.role='admin')
                AND EXISTS (SELECT 1 FROM datasets d WHERE d.id=active_releases.dataset_id
                    AND d.tenant_id=active_releases.tenant_id)
            )"""
            if action == "UPDATE"
            else ""
        )
        op.execute(f"""
            CREATE POLICY release_admin_{action.lower()} ON active_releases
            FOR {action} TO esg_api {clause} (
                EXISTS (SELECT 1 FROM accounts a
                    WHERE a.id=nullif(current_setting('app.actor',true),'')::uuid
                    AND a.tenant_id=active_releases.tenant_id AND a.active AND a.role='admin')
                AND EXISTS (SELECT 1 FROM datasets d WHERE d.id=active_releases.dataset_id
                    AND d.tenant_id=active_releases.tenant_id)
            ){extra}
        """)


def downgrade():
    op.drop_table("active_releases")
    op.drop_index("ix_candidate_evals_run", table_name="candidate_evaluations")
    op.drop_table("candidate_evaluations")
    op.execute("UPDATE training_runs SET status='candidate' WHERE status='published'")
    op.drop_constraint("training_runs_status_check", "training_runs", type_="check")
    op.create_check_constraint(
        "training_runs_status_check",
        "training_runs",
        "status IN ('queued','exported','cancelled','candidate','retired')",
    )
    op.drop_column("training_runs", "evaluation")
    op.drop_constraint("uq_training_runs_scope", "training_runs", type_="unique")
