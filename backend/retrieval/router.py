import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from backend.core.dependencies import Current
from backend.db.session import DB
from backend.retrieval import service
from backend.retrieval.config import RetrievalError, space_id
from backend.retrieval.schemas import IndexPage, IndexRead, SearchInput, SearchRead


def require_retrieval(request: Request) -> None:
    settings = request.app.state.settings
    if not settings.retrieval_enabled:
        raise RetrievalError("retrieval_not_configured")
    space_id(settings)


router = APIRouter(prefix="/api/v1/notebooks/{notebook_id}/search", tags=["document retrieval"],
                   dependencies=[Depends(require_retrieval)])


@router.get("/sources", response_model=IndexPage)
async def source_states(notebook_id: UUID, request: Request, identity: Current, db: DB) -> IndexPage:
    return await service.source_states(notebook_id, identity, db, request.app.state.settings)


@router.post("/sources/{source_id}/reindex", response_model=IndexRead, status_code=202)
async def reindex(notebook_id: UUID, source_id: UUID, request: Request, identity: Current, db: DB) -> IndexRead:
    return await service.reindex(notebook_id, source_id, identity, db, request.app.state.settings)


@router.post("", response_model=SearchRead)
async def search(notebook_id: UUID, body: SearchInput, request: Request, identity: Current, db: DB) -> SearchRead:
    slots = request.app.state.search_slots
    try:
        await asyncio.wait_for(slots.acquire(), timeout=0.05)
    except TimeoutError:
        raise RetrievalError("search_busy", 429) from None
    try:
        return await service.search(notebook_id, body, identity, db, request.app.state.settings,
                                    embedding=getattr(request.app.state, "embedding", None),
                                    index=getattr(request.app.state, "search_index", None))
    finally:
        slots.release()
