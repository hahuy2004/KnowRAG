from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.models import new_id
from shared.common.db import Base


class RetrievalJob(Base):
    __tablename__ = "retrieval_jobs"
    __table_args__ = (
        UniqueConstraint("version_id", "space_id", name="uq_retrieval_version_space"),
        CheckConstraint("status IN ('queued','indexing','ready','degraded','failed','deleted')", name="ck_retrieval_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    version_id: Mapped[str] = mapped_column(ForeignKey("source_versions.id"), index=True)
    space_id: Mapped[str] = mapped_column(String(24), index=True)
    index_name: Mapped[str] = mapped_column(String(100))
    build_id: Mapped[str] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(16), index=True)
    cursor: Mapped[int] = mapped_column(Integer, default=0)
    total_units: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    lexical_only: Mapped[bool] = mapped_column(default=False)
    run_token: Mapped[str | None] = mapped_column(String(36))
    lease_expires_at: Mapped[int | None] = mapped_column(Integer)
    next_attempt_at: Mapped[int] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(60))
    updated_at: Mapped[int] = mapped_column(Integer)


class SearchCleanup(Base):
    """Durable deletion/reconciliation marker. Never delete an entire index for a source."""

    __tablename__ = "search_cleanup"
    __table_args__ = (UniqueConstraint("index_name", "build_id", name="uq_search_cleanup_build"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    index_name: Mapped[str] = mapped_column(String(100))
    space_id: Mapped[str] = mapped_column(String(24))
    build_id: Mapped[str] = mapped_column(String(36))
    available_at: Mapped[int] = mapped_column(Integer, index=True)
