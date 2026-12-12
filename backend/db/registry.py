"""Import once from API, worker and Alembic to register every business table."""

from backend.db import models as accounts
from backend.jobs import models as jobs
from backend.retrieval import models as retrieval
from backend.sources import models as sources

__all__ = ["accounts", "jobs", "retrieval", "sources"]
