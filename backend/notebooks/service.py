from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.dependencies import Identity
from backend.core.security import now
from backend.db.models import Notebook
from backend.notebooks.schemas import NotebookInput, NotebookPage, NotebookRead


async def owned_notebook(notebook_id: UUID, identity: Identity, db: AsyncSession, *, lock: bool = False) -> Notebook:
    query = select(Notebook).where(
        Notebook.id == str(notebook_id), Notebook.owner_id == identity.user.id,
    )
    if lock:
        query = query.with_for_update()
    notebook = await db.scalar(query)
    if notebook is None:
        # Same response for missing and other users' notebooks, including for admin.
        raise HTTPException(404, "Notebook not found")
    return notebook


async def list_notebooks(
    identity: Identity, db: AsyncSession, q: str, page: int, page_size: int,
) -> NotebookPage:
    query = select(Notebook).where(Notebook.owner_id == identity.user.id)
    if q.strip():
        query = query.where(Notebook.title.icontains(q.strip(), autoescape=True))
    total = await db.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await db.scalars(query.order_by(Notebook.updated_at.desc(), Notebook.id)
                            .offset((page - 1) * page_size).limit(page_size))).all()
    return NotebookPage(items=[NotebookRead.model_validate(n) for n in rows],
                        total=total or 0, page=page, page_size=page_size)


async def create_notebook(body: NotebookInput, identity: Identity, db: AsyncSession) -> Notebook:
    item = Notebook(owner_id=identity.user.id, title=body.title, description=body.description,
                    created_at=now(), updated_at=now())
    db.add(item)
    await db.commit()
    return item


async def update_notebook(notebook_id: UUID, body: NotebookInput, identity: Identity, db: AsyncSession) -> Notebook:
    item = await owned_notebook(notebook_id, identity, db, lock=True)
    item.title, item.description, item.updated_at = body.title, body.description, now()
    await db.commit()
    return item


async def delete_notebook(notebook_id: UUID, identity: Identity, db: AsyncSession) -> None:
    item = await owned_notebook(notebook_id, identity, db, lock=True)
    # Notebook -> source -> job lock order. Fence workers before removing the notebook.
    from backend.sources.models import Source
    from backend.sources.service import tombstone

    sources = (await db.scalars(select(Source).where(
        Source.notebook_id == item.id, Source.deleted_at.is_(None),
    ).order_by(Source.id).with_for_update())).all()
    for source in sources:
        await tombstone(source, db)
    await db.delete(item)
    await db.commit()
