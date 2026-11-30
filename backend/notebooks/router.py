from uuid import UUID

from fastapi import APIRouter, Query

from backend.core.dependencies import Current
from backend.db.models import Notebook
from backend.db.session import DB
from backend.notebooks import service
from backend.notebooks.schemas import NotebookInput, NotebookPage, NotebookRead

router = APIRouter(prefix="/api/v1/notebooks", tags=["personal notebooks"])


@router.get("", response_model=NotebookPage)
async def list_notebooks(
    identity: Current, db: DB, q: str = Query(default="", max_length=200),
    page: int = Query(default=1, ge=1, le=1_000_000), page_size: int = Query(default=12, ge=1, le=100),
) -> NotebookPage:
    return await service.list_notebooks(identity, db, q, page, page_size)


@router.post("", response_model=NotebookRead, status_code=201)
async def create_notebook(body: NotebookInput, identity: Current, db: DB) -> Notebook:
    return await service.create_notebook(body, identity, db)


@router.get("/{notebook_id}", response_model=NotebookRead)
async def read_notebook(notebook_id: UUID, identity: Current, db: DB) -> Notebook:
    return await service.owned_notebook(notebook_id, identity, db)


@router.put("/{notebook_id}", response_model=NotebookRead)
async def update_notebook(notebook_id: UUID, body: NotebookInput, identity: Current, db: DB) -> Notebook:
    return await service.update_notebook(notebook_id, body, identity, db)


@router.delete("/{notebook_id}", status_code=204)
async def delete_notebook(notebook_id: UUID, identity: Current, db: DB) -> None:
    await service.delete_notebook(notebook_id, identity, db)
