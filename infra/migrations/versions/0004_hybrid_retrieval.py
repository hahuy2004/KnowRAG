"""Durable per-version, per-embedding-space retrieval jobs and cleanup markers."""

import sqlalchemy as sa
from alembic import op

revision = "0004_hybrid_retrieval"
down_revision = "0003_document_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "retrieval_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("version_id", sa.String(36), sa.ForeignKey("source_versions.id"), nullable=False),
        sa.Column("space_id", sa.String(24), nullable=False),
        sa.Column("index_name", sa.String(100), nullable=False),
        sa.Column("build_id", sa.String(36), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("cursor", sa.Integer(), nullable=False),
        sa.Column("total_units", sa.Integer(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("lexical_only", sa.Boolean(), nullable=False),
        sa.Column("run_token", sa.String(36)),
        sa.Column("lease_expires_at", sa.Integer()),
        sa.Column("next_attempt_at", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(60)),
        sa.Column("updated_at", sa.Integer(), nullable=False),
        sa.UniqueConstraint("version_id", "space_id", name="uq_retrieval_version_space"),
        sa.CheckConstraint("status IN ('queued','indexing','ready','degraded','failed','deleted')", name="ck_retrieval_status"),
    )
    for field in ("version_id", "space_id", "status"):
        op.create_index(f"ix_retrieval_jobs_{field}", "retrieval_jobs", [field])
    op.create_table(
        "search_cleanup",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("index_name", sa.String(100), nullable=False),
        sa.Column("space_id", sa.String(24), nullable=False),
        sa.Column("build_id", sa.String(36), nullable=False),
        sa.Column("available_at", sa.Integer(), nullable=False),
        sa.UniqueConstraint("index_name", "build_id", name="uq_search_cleanup_build"),
    )
    op.create_index("ix_search_cleanup_available_at", "search_cleanup", ["available_at"])


def downgrade() -> None:
    # Does not alter accounts/sources/chunks, but removes indexing state.
    op.drop_table("search_cleanup")
    op.drop_table("retrieval_jobs")
