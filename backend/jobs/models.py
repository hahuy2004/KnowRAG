from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.db.models import new_id
from shared.common.db import Base


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint("status IN ('queued', 'processing', 'ready', 'failed', 'cancelled')", name="ck_ingestion_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    version_id: Mapped[str] = mapped_column(ForeignKey("source_versions.id"), unique=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    stage: Mapped[str] = mapped_column(String(30))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    run_token: Mapped[str | None] = mapped_column(String(36))
    lease_expires_at: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(50))
    artifact_key: Mapped[str | None] = mapped_column(String(200))
    updated_at: Mapped[int] = mapped_column(Integer)


class JobOutbox(Base):
    __tablename__ = "job_outbox"

    job_id: Mapped[str] = mapped_column(ForeignKey("ingestion_jobs.id"), primary_key=True)
    available_at: Mapped[int] = mapped_column(Integer, index=True)
    deliveries: Mapped[int] = mapped_column(Integer, default=0)
