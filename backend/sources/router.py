import asyncio
import tempfile
from pathlib import Path
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import Response
from starlette.datastructures import UploadFile

from backend.core.dependencies import Current
from backend.db.session import DB
from backend.notebooks.service import owned_notebook
from backend.sources import service
from backend.sources.schemas import (
    ChunkPage,
    DocumentPage,
    SourcePage,
    SourceRead,
    SourceRename,
    UploadRead,
)
from backend.sources.storage import ObjectStorage
from shared.common.config import Settings
from shared.documents import Document


def require_ingestion(request: Request) -> None:
    if not request.app.state.settings.ingestion_enabled:
        raise service.SourceError("ingestion_not_configured", 503)


def get_storage(request: Request) -> ObjectStorage:
    supplied = getattr(request.app.state, "object_storage", None)
    return supplied if supplied is not None else ObjectStorage(request.app.state.settings)


router = APIRouter(
    prefix="/api/v1/notebooks/{notebook_id}/sources", tags=["document sources"],
    dependencies=[Depends(require_ingestion)],
)


@router.post("", response_model=UploadRead, status_code=202, openapi_extra={
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["files"], "properties": {
            "files": {"type": "array", "minItems": 1, "maxItems": 5,
                      "items": {"type": "string", "format": "binary"}},
        },
    }}}},
})
async def upload_sources(
    notebook_id: UUID, request: Request, identity: Current, db: DB,
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
) -> UploadRead:
    await owned_notebook(notebook_id, identity, db)
    await db.commit()  # Preserve loaded identity (expire_on_commit=False); rollback would expire it.
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise service.SourceError("multipart_required", 415)
    settings: Settings = request.app.state.settings
    storage = get_storage(request)
    async with request.app.state.upload_slots:
        async with request.form(max_files=settings.upload_max_files, max_fields=0) as form:
            values = list(form.multi_items())
            if not values or any(k != "files" or not isinstance(v, UploadFile) for k, v in values):
                raise service.SourceError("invalid_upload_fields", 422)
            root = Path(".local")
            root.mkdir(exist_ok=True)
            with tempfile.TemporaryDirectory(prefix="upload-", dir=root) as directory:
                prepared = [
                    await service.prepare_upload(value, Path(directory), settings)
                    for _, value in values if isinstance(value, UploadFile)
                ]
                if sum(f.size for f in prepared) > settings.upload_request_bytes:
                    raise service.SourceError("request_too_large", 413)
                return await service.accept_upload(
                    notebook_id, str(idempotency_key), prepared, identity, db, storage, settings,
                )


@router.get("", response_model=SourcePage)
async def list_sources(
    notebook_id: UUID, identity: Current, db: DB,
    page: int = Query(1, ge=1, le=1_000_000), page_size: int = Query(20, ge=1, le=100),
) -> SourcePage:
    return await service.list_sources(notebook_id, identity, db, page, page_size)


@router.get("/{source_id}", response_model=SourceRead)
async def read_source(notebook_id: UUID, source_id: UUID, identity: Current, db: DB) -> SourceRead:
    return service.source_read(*await service.owned_source(notebook_id, source_id, identity, db))


@router.patch("/{source_id}", response_model=SourceRead)
async def rename_source(notebook_id: UUID, source_id: UUID, body: SourceRename, identity: Current, db: DB) -> SourceRead:
    return await service.rename_source(notebook_id, source_id, body.title, identity, db)


@router.delete("/{source_id}", status_code=204)
async def delete_source(notebook_id: UUID, source_id: UUID, identity: Current, db: DB) -> None:
    await service.delete_source(notebook_id, source_id, identity, db)


@router.post("/{source_id}/cancel", response_model=SourceRead)
async def cancel_source(notebook_id: UUID, source_id: UUID, request: Request, identity: Current, db: DB) -> SourceRead:
    return await service.operate_job(notebook_id, source_id, "cancel", identity, db, request.app.state.settings)


@router.post("/{source_id}/retry", response_model=SourceRead)
async def retry_source(notebook_id: UUID, source_id: UUID, request: Request, identity: Current, db: DB) -> SourceRead:
    return await service.operate_job(notebook_id, source_id, "retry", identity, db, request.app.state.settings)


@router.get("/{source_id}/download")
async def download_source(notebook_id: UUID, source_id: UUID, request: Request, identity: Current, db: DB) -> Response:
    source, version, _ = await service.owned_source(notebook_id, source_id, identity, db)
    content = await service.read_original(version, get_storage(request))
    return Response(content, media_type="application/octet-stream", headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(source.filename, safe='')}",
    })


@router.get("/{source_id}/chunks", response_model=ChunkPage)
async def preview_chunks(
    notebook_id: UUID, source_id: UUID, identity: Current, db: DB,
    page: int = Query(1, ge=1, le=1_000_000), page_size: int = Query(20, ge=1, le=100),
) -> ChunkPage:
    return await service.preview_chunks(notebook_id, source_id, identity, db, page, page_size)


@router.get("/{source_id}/document", response_model=DocumentPage)
async def preview_document(
    notebook_id: UUID, source_id: UUID, request: Request, identity: Current, db: DB,
    page: int = Query(1, ge=1, le=1_000_000), page_size: int = Query(20, ge=1, le=100),
) -> DocumentPage:
    source, version, job = await service.owned_source(notebook_id, source_id, identity, db)
    if job.status != "ready" or not job.artifact_key:
        raise service.SourceError("document_not_ready")
    payload = await asyncio.to_thread(
        get_storage(request).read, job.artifact_key, request.app.state.settings.artifact_max_bytes,
    )
    try:
        document = Document.model_validate_json(payload)
    except ValueError:
        raise service.SourceError("artifact_integrity_error", 503) from None
    if document.source_id != source.id or document.version_id != version.id:
        raise service.SourceError("artifact_integrity_error", 503)
    start = (page - 1) * page_size
    return DocumentPage(
        source_id=source.id, version_id=version.id, parser_version=document.parser_version,
        tokenizer=document.tokenizer, items=document.elements[start:start + page_size],
        total=len(document.elements), page=page, page_size=page_size,
    )
