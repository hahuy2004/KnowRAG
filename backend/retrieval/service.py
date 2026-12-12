import asyncio
import hashlib
import time
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.dependencies import Identity
from backend.core.security import now
from backend.db.models import AuthSession, User
from backend.jobs.models import IngestionJob
from backend.notebooks.service import owned_notebook
from backend.retrieval.config import RetrievalError, index_name, space_id
from backend.retrieval.elastic import ElasticIndex
from backend.retrieval.embedding import OllamaEmbedding
from backend.retrieval.jobs import cleanup_marker, create_job
from backend.retrieval.models import RetrievalJob
from backend.retrieval.schemas import (
    ContextRead,
    EvidenceRead,
    IndexPage,
    IndexRead,
    SearchInput,
    SearchRead,
)
from backend.sources.models import Source, SourceChunk, SourceVersion
from backend.sources.service import owned_source
from rag.retrieval.units import fuse
from shared.common.config import Settings


async def source_states(
    notebook_id: UUID, identity: Identity, db: AsyncSession, settings: Settings,
) -> IndexPage:
    await owned_notebook(notebook_id, identity, db)
    space = space_id(settings)
    rows = (await db.execute(select(Source, SourceVersion, IngestionJob, RetrievalJob)
                            .join(SourceVersion, SourceVersion.source_id == Source.id)
                            .join(IngestionJob, IngestionJob.version_id == SourceVersion.id)
                            .outerjoin(RetrievalJob, (RetrievalJob.version_id == SourceVersion.id) & (RetrievalJob.space_id == space))
                            .where(Source.notebook_id == str(notebook_id), Source.owner_id == identity.user.id,
                                   Source.deleted_at.is_(None))
                            .order_by(Source.created_at.desc(), Source.id).limit(1000))).all()
    return IndexPage(space_id=space, model=settings.embedding_model, items=[
        IndexRead(source_id=source.id, version_id=version.id, title=source.title,
                  ingestion_status=ingestion.status, status=job.status if job else "not_indexed",
                  cursor=job.cursor if job else 0, total_units=job.total_units if job else 0,
                  error_code=job.error_code if job else None, build_id=job.build_id if job else None)
        for source, version, ingestion, job in rows
    ])


async def reindex(
    notebook_id: UUID, source_id: UUID, identity: Identity, db: AsyncSession, settings: Settings,
) -> IndexRead:
    source, version, ingestion = await owned_source(notebook_id, source_id, identity, db, lock=True)
    if ingestion.status != "ready":
        raise RetrievalError("document_not_ready", 409)
    job = await db.scalar(select(RetrievalJob).where(
        RetrievalJob.version_id == version.id, RetrievalJob.space_id == space_id(settings),
    ).with_for_update().execution_options(populate_existing=True))
    if job is None:
        job = await create_job(db, version.id, settings)
    else:
        if job.status in {"queued", "indexing"}:
            raise RetrievalError("index_job_busy", 409)
        await cleanup_marker(db, job)
        from backend.db.models import new_id
        job.build_id, job.cursor, job.total_units, job.attempts = new_id(), 0, 0, 0
        job.status, job.lexical_only, job.error_code = "queued", False, None
        job.run_token, job.lease_expires_at = None, None
        job.next_attempt_at, job.updated_at = now(), now()
    await db.commit()
    return IndexRead(
        source_id=source.id, version_id=version.id, title=source.title, ingestion_status="ready",
        status=job.status, cursor=job.cursor, total_units=job.total_units, error_code=job.error_code, build_id=job.build_id,
    )


async def search(
    notebook_id: UUID, body: SearchInput, identity: Identity, db: AsyncSession, settings: Settings,
    *, embedding: OllamaEmbedding | None = None, index: ElasticIndex | None = None,
) -> SearchRead:
    started = time.monotonic()
    await owned_notebook(notebook_id, identity, db)
    owner, notebook, space = identity.user.id, str(notebook_id), space_id(settings)
    states = await source_states(notebook_id, identity, db, settings)
    selected = {str(value) for value in body.source_ids} if body.source_ids is not None else {s.source_id for s in states.items}
    if not selected.issubset({s.source_id for s in states.items}):
        raise RetrievalError("source_not_found", 404)
    eligible = (await db.execute(select(Source, SourceVersion, RetrievalJob)
                                .join(SourceVersion, SourceVersion.source_id == Source.id)
                                .join(RetrievalJob, RetrievalJob.version_id == SourceVersion.id)
                                .where(Source.id.in_(selected), Source.notebook_id == notebook,
                                       Source.owner_id == owner, Source.deleted_at.is_(None),
                                       RetrievalJob.space_id == space, RetrievalJob.index_name == index_name(settings),
                                       RetrievalJob.status.in_(["ready", "degraded"]),
                                       RetrievalJob.total_units > 0))).all() if selected else []
    builds = [job.build_id for _, _, job in eligible]
    dense_builds = [job.build_id for _, _, job in eligible if job.status == "ready" and not job.lexical_only]
    warnings: list[str] = []
    if len(eligible) < len(selected):
        warnings.append("some_sources_not_indexed")
    result = SearchRead(
        requested_mode=body.mode, used_mode=body.mode, space_id=space,
        selected_sources=len(selected), indexed_sources=len(eligible), degraded=False,
        warnings=warnings, results=[], elapsed_ms=0,
    )
    # Pydantic copies list inputs. Mutate the response's list, not the original input.
    warnings = result.warnings
    # Explicit [] means no sources. Do not call model/index or broaden it to "all".
    if not builds:
        result.elapsed_ms = round((time.monotonic() - started) * 1000, 2)
        return result
    await db.commit()  # No transaction/row locks held across network inference.
    embedding, index = embedding or OllamaEmbedding(settings), index or ElasticIndex(settings)
    try:
        async with asyncio.timeout(settings.retrieval_search_seconds):
            await asyncio.to_thread(index.check)
            vector: list[float] | None = None
            if body.mode != "bm25" and dense_builds:
                try:
                    vector = (await asyncio.to_thread(embedding.embed, [body.query], query=True))[0]
                except RetrievalError as exc:
                    if not settings.retrieval_bm25_fallback or exc.code not in {"embedding_unavailable", "embedding_model_missing"}:
                        raise
                    warnings.append("query_embedding_unavailable")
            if body.mode != "bm25" and len(dense_builds) < len(builds):
                warnings.append("some_sources_lexical_only")
            if body.mode != "bm25" and vector is None:
                if not settings.retrieval_bm25_fallback:
                    raise RetrievalError("dense_search_unavailable")
                result.used_mode = "bm25"
                result.degraded = True
            lexical_hits, dense_hits = await asyncio.gather(
                asyncio.to_thread(index.search, owner=owner, notebook=notebook, builds=builds,
                                  query=body.query, limit=settings.retrieval_candidates)
                if result.used_mode in {"bm25", "hybrid"} else asyncio.sleep(0, result=[]),
                asyncio.to_thread(index.search, owner=owner, notebook=notebook, builds=dense_builds,
                                  query=body.query, vector=vector, limit=settings.retrieval_candidates)
                if vector is not None else asyncio.sleep(0, result=[]),
            )
    except TimeoutError:
        raise RetrievalError("search_deadline_exceeded", 504) from None
    if "some_sources_lexical_only" in warnings:
        result.degraded = True
    lexical_ids = [str(hit["_id"]) for hit in lexical_hits]
    dense_ids = [str(hit["_id"]) for hit in dense_hits]
    by_id = {str(hit["_id"]): hit.get("_source", {}) for hit in [*dense_hits, *lexical_hits]}
    ordered = fuse(lexical_ids, dense_ids, settings.retrieval_candidates)
    candidates = {str(data.get("chunk_id")) for data in by_id.values() if isinstance(data, dict)}
    # Re-read authoritative rows AFTER ES/model I/O: reject deletions, reindexes, stale builds and poisoned hits.
    rows = (await db.execute(select(Source, SourceVersion, SourceChunk, RetrievalJob)
                            .join(SourceVersion, SourceVersion.source_id == Source.id)
                            .join(SourceChunk, SourceChunk.version_id == SourceVersion.id)
                            .join(RetrievalJob, RetrievalJob.version_id == SourceVersion.id)
                            .where(SourceChunk.id.in_(candidates), Source.id.in_(selected),
                                   Source.notebook_id == notebook, Source.owner_id == owner, Source.deleted_at.is_(None),
                                   RetrievalJob.space_id == space, RetrievalJob.status.in_(["ready", "degraded"]))
                            .execution_options(populate_existing=True))).all()
    trusted = {chunk.id: (source, version, chunk, job) for source, version, chunk, job in rows}
    if not await db.scalar(select(AuthSession.id).join(User).where(
        AuthSession.id == identity.session.id, AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > now(), User.id == owner, User.is_active.is_(True),
    )):
        raise RetrievalError("search_session_changed", 401)
    budget, seen_chunks = settings.retrieval_text_budget, set()
    seen_passages: set[tuple[str, str]] = set()
    for identity_key, score in ordered:
        data: Any = by_id.get(identity_key, {})
        row = trusted.get(data.get("chunk_id"))
        if row is None:
            continue
        source, version, chunk, job = row
        start, end = data.get("char_start"), data.get("char_end")
        if (isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, int) or not isinstance(end, int)
                or not 0 <= start < end <= len(chunk.text)):
            continue
        unit_id = hashlib.sha256(f"{chunk.id}:{start}:{end}".encode()).hexdigest()
        if (identity_key != job.build_id + "-" + unit_id or data.get("build_id") != job.build_id
                or data.get("source_id") != source.id or data.get("version_id") != version.id
                or data.get("owner_id") != owner or data.get("notebook_id") != notebook or data.get("space_id") != space
                or data.get("text") != chunk.text[start:end]):
            continue
        text = chunk.text[start:end]
        passage = (version.id, text)
        if passage in seen_passages:
            continue
        if len(text) > budget:
            if "text_budget_reached" not in warnings:
                warnings.append("text_budget_reached")
            continue
        budget -= len(text)
        seen_passages.add(passage)
        seen_chunks.add(chunk.id)
        result.results.append(EvidenceRead(
            unit_id=identity_key, source_id=source.id, version_id=version.id, chunk_id=chunk.id,
            title=source.title, filename=source.filename, text=text, char_start=start, char_end=end,
            page=chunk.page, bbox=chunk.bbox, section=chunk.section, score=score,
            lexical_rank=lexical_ids.index(identity_key) + 1 if identity_key in lexical_ids else None,
            dense_rank=dense_ids.index(identity_key) + 1 if identity_key in dense_ids else None,
        ))
        if len(result.results) >= body.top_k:
            break
    if body.expand:
        for hit in result.results:
            row = trusted[hit.chunk_id]
            chunk = row[2]
            neighbors = (await db.scalars(select(SourceChunk).where(
                SourceChunk.version_id == hit.version_id, SourceChunk.element_id == chunk.element_id,
                SourceChunk.ordinal.in_([chunk.ordinal - 1, chunk.ordinal + 1]),
            ).order_by(SourceChunk.ordinal))).all()
            for neighbor in neighbors:
                if neighbor.id in seen_chunks or len(neighbor.text) > budget:
                    continue
                seen_chunks.add(neighbor.id)
                budget -= len(neighbor.text)
                hit.context.append(ContextRead(chunk_id=neighbor.id, text=neighbor.text, page=neighbor.page, bbox=neighbor.bbox))
    result.elapsed_ms = round((time.monotonic() - started) * 1000, 2)
    return result
