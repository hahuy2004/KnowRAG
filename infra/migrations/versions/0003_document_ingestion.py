"""Owner-scoped sources, immutable first versions, ingestion jobs and object ledger."""

import sqlalchemy as sa
from alembic import op

revision = "0003_document_ingestion"
down_revision = "0002_accounts_notebooks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "upload_batches",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("notebook_id", sa.String(36), sa.ForeignKey("notebooks.id", ondelete="SET NULL")),
        sa.Column("idempotency_key", sa.String(36), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.UniqueConstraint("notebook_id", "idempotency_key", name="uq_upload_batch_key"),
    )
    op.create_table(
        "sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("notebook_id", sa.String(36), sa.ForeignKey("notebooks.id", ondelete="SET NULL")),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("upload_id", sa.String(36), sa.ForeignKey("upload_batches.id"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("created_at", sa.Integer(), nullable=False),
        sa.Column("deleted_at", sa.Integer()),
    )
    op.create_index("ix_sources_notebook_id", "sources", ["notebook_id"])
    op.create_table(
        "source_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_id", sa.String(36), sa.ForeignKey("sources.id"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("object_key", sa.String(200), nullable=False),
        sa.UniqueConstraint("source_id", "number", name="uq_source_version_number"),
    )
    op.create_index("ix_source_versions_source_id", "source_versions", ["source_id"])
    op.create_table(
        "source_chunks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("version_id", sa.String(36), sa.ForeignKey("source_versions.id"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("element_id", sa.String(40), nullable=False),
        sa.Column("section", sa.String(255)),
        sa.Column("page", sa.Integer()),
        sa.Column("bbox", sa.JSON()),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("lexical_tokens", sa.Integer(), nullable=False),
        sa.UniqueConstraint("version_id", "ordinal", name="uq_chunk_ordinal"),
    )
    op.create_index("ix_source_chunks_version_id", "source_chunks", ["version_id"])
    op.create_table(
        "stored_objects",
        sa.Column("key", sa.String(200), primary_key=True),
        sa.Column("source_id", sa.String(36), sa.ForeignKey("sources.id")),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("not_before", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.CheckConstraint("state IN ('staging', 'active', 'delete_pending')", name="ck_object_state"),
    )
    op.create_index("ix_stored_objects_source_id", "stored_objects", ["source_id"])
    op.create_index("ix_stored_objects_not_before", "stored_objects", ["not_before"])
    op.create_table(
        "ingestion_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("version_id", sa.String(36), sa.ForeignKey("source_versions.id"), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("stage", sa.String(30), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("run_token", sa.String(36)),
        sa.Column("lease_expires_at", sa.Integer()),
        sa.Column("error_code", sa.String(50)),
        sa.Column("artifact_key", sa.String(200)),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.CheckConstraint("status IN ('queued', 'processing', 'ready', 'failed', 'cancelled')", name="ck_ingestion_status"),
    )
    op.create_index("ix_ingestion_jobs_status", "ingestion_jobs", ["status"])
    op.create_table(
        "job_outbox",
        sa.Column("job_id", sa.String(36), sa.ForeignKey("ingestion_jobs.id"), primary_key=True),
        sa.Column("available_at", sa.Integer(), nullable=False),
        sa.Column("deliveries", sa.Integer(), nullable=False),
    )
    op.create_index("ix_job_outbox_available_at", "job_outbox", ["available_at"])


def downgrade() -> None:
    # Destructive: do not run on an application database without a reviewed backup plan.
    for table in ("job_outbox", "ingestion_jobs", "stored_objects", "source_chunks",
                  "source_versions", "sources", "upload_batches"):
        op.drop_table(table)
