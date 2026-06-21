from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from memory_platform.application.commands import (
    ExtractMemoryCommand,
    MemoryLifecycleCommand,
    RecordFeedbackCommand,
    ReflectMemoryCommand,
)
from memory_platform.application.dto import (
    ChatRequest,
    ChatResponse,
    ExtractMemoryRequest,
    ExtractMemoryResponse,
    FeedbackRequest,
    FeedbackResponse,
    MemoryGovernanceRequest,
    MemoryGovernanceResponse,
    MemoryLifecycleRequest,
    MemoryLifecycleResponse,
    RecallMemoryRequest,
    ReflectRequest,
    ReflectResponse,
    WorkingMemoryEntryResponse,
    WorkingMemoryWriteRequest,
)
from memory_platform.application.handlers import (
    ChatHandler,
    ExtractMemoryHandler,
    FeedbackHandler,
    MemoryGovernanceHandler,
    MemoryLifecycleHandler,
    RecallMemoryHandler,
    ReflectHandler,
)
from memory_platform.application.queries import ChatQuery, RecallMemoryQuery
from memory_platform.domain.models import RecallResult
from memory_platform.infrastructure.ai_responder import LocalPersonalAssistant
from memory_platform.infrastructure.database import create_engine_and_session, init_database
from memory_platform.infrastructure.extractors import RuleBasedExtractor
from memory_platform.infrastructure.multistore import MultiStoreProjector
from memory_platform.infrastructure.repositories import SqlAlchemyMemoryRepository
from memory_platform.infrastructure.vector_index import SimpleVectorIndex
from memory_platform.infrastructure.working_memory import InMemoryWorkingMemoryStore, utc_now as working_utc_now
from memory_platform.plugins.registry import build_default_registry


@dataclass
class HandlerFactory:
    container: object

    def repository(self, session) -> SqlAlchemyMemoryRepository:
        return SqlAlchemyMemoryRepository(session)

    def extract(self, repo: SqlAlchemyMemoryRepository) -> ExtractMemoryHandler:
        return ExtractMemoryHandler(
            repo,
            self.container.vector_index,
            self.container.extractor,
            self.container.registry,
            self.container.multi_store,
        )

    def recall(self, repo: SqlAlchemyMemoryRepository) -> RecallMemoryHandler:
        return RecallMemoryHandler(
            repo,
            self.container.vector_index,
            self.container.registry,
            self.container.multi_store,
            self.container.working_memory,
        )

    def feedback(self, repo: SqlAlchemyMemoryRepository) -> FeedbackHandler:
        return FeedbackHandler(repo, self.extract(repo))

    def reflect(self, repo: SqlAlchemyMemoryRepository) -> ReflectHandler:
        return ReflectHandler(repo, self.extract(repo))

    def governance(self, repo: SqlAlchemyMemoryRepository) -> MemoryGovernanceHandler:
        return MemoryGovernanceHandler(repo)

    def lifecycle(self, repo: SqlAlchemyMemoryRepository) -> MemoryLifecycleHandler:
        return MemoryLifecycleHandler(repo, self.container.vector_index, self.container.multi_store)

    def chat(self, repo: SqlAlchemyMemoryRepository) -> ChatHandler:
        return ChatHandler(repo, self.extract(repo), self.recall(repo), self.container.ai_responder)


@dataclass
class AppContainer:
    session_factory: object
    vector_index: SimpleVectorIndex
    multi_store: MultiStoreProjector
    working_memory: InMemoryWorkingMemoryStore
    extractor: RuleBasedExtractor
    registry: object
    ai_responder: LocalPersonalAssistant
    handlers: HandlerFactory | None = None


def create_app(database_url: str | None = None) -> FastAPI:
    db_url = database_url or os.getenv("MEMORY_DATABASE_URL", "sqlite:///./memory_platform.db")
    engine, session_factory = create_engine_and_session(db_url)
    init_database(engine)

    vector_index = SimpleVectorIndex()
    multi_store = MultiStoreProjector.from_env()
    working_memory = InMemoryWorkingMemoryStore()
    extractor = RuleBasedExtractor()
    registry = build_default_registry()
    ai_responder = LocalPersonalAssistant()
    with session_factory() as session:
        repo = SqlAlchemyMemoryRepository(session)
        nodes = repo.list_all_nodes()
        vector_index.rebuild(nodes)
        multi_store.rebuild(nodes)
    container = AppContainer(
        session_factory=session_factory,
        vector_index=vector_index,
        multi_store=multi_store,
        working_memory=working_memory,
        extractor=extractor,
        registry=registry,
        ai_responder=ai_responder,
    )
    container.handlers = HandlerFactory(container)

    app = FastAPI(
        title="memory_agent MVP (memory_platform)",
        version="0.1.0",
        description="memory_platform is the current runnable MVP implementation of the project-level memory_agent.",
    )
    app.state.container = container
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    static_dir = Path(__file__).resolve().parent.parent / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/")
    def index():
        return FileResponse(static_dir / "index.html")

    @app.get("/health")
    def health():
        return {"status": "ok", "scenes": container.registry.list_scenes(), "multi_store": container.multi_store.health()}

    def working_memory_response(entry) -> WorkingMemoryEntryResponse:
        return WorkingMemoryEntryResponse(
            entry_id=entry.entry_id,
            tenant_id=entry.tenant_id,
            user_id=entry.user_id,
            scene=entry.scene,
            content=entry.content,
            metadata=entry.metadata,
            created_at=entry.created_at,
            expires_at=entry.expires_at,
            remaining_ttl_seconds=max(0, int((entry.expires_at - working_utc_now()).total_seconds())),
        )

    @app.post("/v1/working-memory", response_model=WorkingMemoryEntryResponse)
    def put_working_memory(request: WorkingMemoryWriteRequest):
        metadata = {**request.metadata, "trace_id": request.trace_id}
        entry = container.working_memory.put(
            tenant_id=request.tenant_id,
            user_id=request.user_id,
            scene=request.scene,
            content=request.content,
            metadata=metadata,
            ttl_seconds=request.ttl_seconds,
        )
        return working_memory_response(entry)

    @app.get("/v1/working-memory")
    def list_working_memory(
        tenant_id: str = "personal",
        user_id: str = "me",
        scene: str = "generic_assistant",
        limit: int = 5,
    ):
        entries = container.working_memory.list(tenant_id=tenant_id, user_id=user_id, scene=scene, limit=limit)
        return {"items": [working_memory_response(entry) for entry in entries]}

    @app.delete("/v1/working-memory/{entry_id}")
    def delete_working_memory(entry_id: str):
        if not container.working_memory.delete(entry_id):
            raise HTTPException(status_code=404, detail={"code": "WORKING_MEMORY_NOT_FOUND", "entry_id": entry_id})
        return {"entry_id": entry_id, "deleted": True}

    @app.post("/v1/memories/extract", response_model=ExtractMemoryResponse)
    def extract_memory(request: ExtractMemoryRequest):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.extract(repo)
            return handler.handle(
                ExtractMemoryCommand(
                    tenant_id=request.tenant_id,
                    user_id=request.user_id,
                    scene=request.scene,
                    source_type=request.source_type,
                    source_event_id=request.source_event_id,
                    content=request.content,
                    occurred_at=request.occurred_at,
                    metadata=request.metadata,
                    trace_id=request.trace_id,
                    write=request.write,
                )
            )

    @app.post("/v1/events/ingest", response_model=ExtractMemoryResponse)
    def ingest_event(request: ExtractMemoryRequest):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.extract(repo)
            return handler.handle(
                ExtractMemoryCommand(
                    tenant_id=request.tenant_id,
                    user_id=request.user_id,
                    scene=request.scene,
                    source_type=request.source_type,
                    source_event_id=request.source_event_id,
                    content=request.content,
                    occurred_at=request.occurred_at,
                    metadata=request.metadata,
                    trace_id=request.trace_id,
                    write=request.write,
                )
            )

    @app.post("/v1/memories/recall", response_model=RecallResult)
    def recall_memory(request: RecallMemoryRequest):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.recall(repo)
            return handler.handle(
                RecallMemoryQuery(
                    tenant_id=request.tenant_id,
                    user_id=request.user_id,
                    scene=request.scene,
                    query=request.query,
                    trace_id=request.trace_id,
                    context=request.context,
                    token_budget=request.policy.token_budget,
                    mode=request.policy.mode,
                    min_confidence=request.policy.min_confidence,
                    time_window_days=request.policy.time_window_days,
                )
            )

    @app.get("/v1/memories")
    def list_memories(
        tenant_id: str = "personal",
        user_id: str = "me",
        scene: str | None = None,
        query: str | None = None,
        layers: str | None = None,
        min_confidence: float = 0.0,
        include_inactive: bool = False,
        limit: int = 100,
    ):
        layer_values = [layer.strip() for layer in layers.split(",") if layer.strip()] if layers else None
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            nodes = repo.list_nodes(
                tenant_id=tenant_id,
                user_id=user_id,
                scene=scene,
                layers=layer_values,
                min_confidence=min_confidence,
                include_inactive=include_inactive,
                limit=limit,
            )
            if query:
                normalized = query.strip().lower()
                nodes = [
                    node
                    for node in nodes
                    if normalized in node.title.lower() or normalized in node.content.lower()
                ]
            return {
                "items": [node.model_dump(mode="json") for node in nodes],
                "total": len(nodes),
            }

    @app.get("/v1/memories/shared-candidates")
    def list_shared_candidates(tenant_id: str = "demo", scene: str = "ecommerce", include_resolved: bool = False):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.governance(repo)
            return {"items": handler.list_candidates(tenant_id=tenant_id, scene=scene, include_resolved=include_resolved)}

    @app.get("/v1/memories/{memory_id}")
    def get_memory(memory_id: str):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            node = repo.get_node(memory_id)
            if node is None:
                raise HTTPException(status_code=404, detail={"code": "MEMORY_NOT_FOUND", "memory_id": memory_id})
            return node.model_dump(mode="json")

    @app.get("/v1/memories/{memory_id}/evidence")
    def get_memory_evidence(memory_id: str):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            node = repo.get_node(memory_id)
            if node is None:
                raise HTTPException(status_code=404, detail={"code": "MEMORY_NOT_FOUND", "memory_id": memory_id})
            return {
                "memory_id": node.node_id,
                "trace_id": node.trace_id,
                "items": [evidence.model_dump(mode="json") for evidence in node.evidence],
            }

    @app.post("/v1/memories/feedback", response_model=FeedbackResponse)
    def record_feedback(request: FeedbackRequest):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.feedback(repo)
            return handler.handle(
                RecordFeedbackCommand(
                    tenant_id=request.tenant_id,
                    user_id=request.user_id,
                    scene=request.scene,
                    target_id=request.target_id,
                    accepted=request.accepted,
                    score=request.score,
                    comment=request.comment,
                    metadata=request.metadata,
                    trace_id=request.trace_id,
                )
            )

    @app.post("/v1/memories/reflect", response_model=ReflectResponse)
    def reflect_memory(request: ReflectRequest):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.reflect(repo)
            return handler.handle(
                ReflectMemoryCommand(
                    tenant_id=request.tenant_id,
                    user_id=request.user_id,
                    scene=request.scene,
                    time_window_days=request.time_window_days,
                    write=request.write,
                    trace_id=request.trace_id,
                )
            )

    @app.post("/v1/memories/{memory_id}/govern", response_model=MemoryGovernanceResponse)
    def govern_memory(memory_id: str, request: MemoryGovernanceRequest):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.governance(repo)
            try:
                return handler.govern(memory_id, request)
            except ValueError as exc:
                raise HTTPException(status_code=404, detail={"code": "MEMORY_GOVERNANCE_TARGET_NOT_FOUND", "message": str(exc)})

    @app.post("/v1/memories/{memory_id}/lifecycle", response_model=MemoryLifecycleResponse)
    def lifecycle_memory(memory_id: str, request: MemoryLifecycleRequest):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.lifecycle(repo)
            try:
                return handler.handle(
                    MemoryLifecycleCommand(
                        memory_id=memory_id,
                        action=request.action,
                        operator_id=request.operator_id,
                        comment=request.comment,
                        content=request.content,
                        evidence_content=request.evidence_content,
                        evidence_refs=request.evidence_refs,
                        confidence=request.confidence,
                        confidence_delta=request.confidence_delta,
                        metadata=request.metadata,
                        trace_id=request.trace_id,
                    )
                )
            except ValueError as exc:
                raise HTTPException(status_code=404, detail={"code": "MEMORY_LIFECYCLE_TARGET_NOT_FOUND", "message": str(exc)})

    @app.delete("/v1/memories/{memory_id}", response_model=MemoryLifecycleResponse)
    def delete_memory(
        memory_id: str,
        operator_id: str = "operator:memory-lifecycle",
        comment: str = "soft delete memory",
        trace_id: str | None = None,
    ):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.lifecycle(repo)
            try:
                return handler.handle(
                    MemoryLifecycleCommand(
                        memory_id=memory_id,
                        action="delete",
                        operator_id=operator_id,
                        comment=comment,
                        trace_id=trace_id or str(uuid4()),
                    )
                )
            except ValueError as exc:
                raise HTTPException(status_code=404, detail={"code": "MEMORY_LIFECYCLE_TARGET_NOT_FOUND", "message": str(exc)})

    @app.post("/v1/chat", response_model=ChatResponse)
    def chat(request: ChatRequest):
        with container.session_factory() as session:
            repo = container.handlers.repository(session)
            handler = container.handlers.chat(repo)
            return handler.handle(
                ChatQuery(
                    tenant_id=request.tenant_id,
                    user_id=request.user_id,
                scene=request.scene,
                session_id=request.session_id,
                message=request.message,
                context=request.context,
                mode=request.policy.mode,
                    trace_id=request.trace_id,
                )
            )

    return app


app = create_app()
