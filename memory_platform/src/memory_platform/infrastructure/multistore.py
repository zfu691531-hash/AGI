from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass, field
from io import BytesIO
from typing import Any

from memory_platform.domain.content_refs import (
    ObjectRef,
    build_content_pointer,
    build_object_ref,
    content_excerpt,
)
from memory_platform.domain.enums import SourceType
from memory_platform.domain.models import MemoryNode, RawMemoryEvent
from memory_platform.domain.policies import RecallScorer

try:  # Optional runtime dependency.
    from minio import Minio
except Exception:  # pragma: no cover - depends on optional package.
    Minio = None  # type: ignore[assignment]

try:  # Optional runtime dependency.
    from neo4j import GraphDatabase
except Exception:  # pragma: no cover - depends on optional package.
    GraphDatabase = None  # type: ignore[assignment]

try:  # Optional runtime dependency.
    from pymilvus import Collection, CollectionSchema, DataType, FieldSchema, connections, utility
except Exception:  # pragma: no cover - depends on optional package.
    Collection = CollectionSchema = DataType = FieldSchema = connections = utility = None  # type: ignore[assignment]


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, default=str, sort_keys=True).encode("utf-8")


def _safe_key(value: str) -> str:
    return value.replace("\\", "_").replace("/", "_").replace(":", "_")


@dataclass(frozen=True)
class MultiStoreSettings:
    enabled: bool = False
    object_store_enabled: bool = False
    graph_store_enabled: bool = False
    vector_store_enabled: bool = False
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str = "admin"
    minio_secret_key: str = "admin123456"
    minio_secure: bool = False
    minio_bucket: str = "memory-platform"
    neo4j_uri: str = "bolt://127.0.0.1:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password123"
    milvus_host: str = "127.0.0.1"
    milvus_port: str = "19530"
    milvus_collection: str = "memory_nodes"
    milvus_evidence_collection: str = "memory_evidence_chunks"
    milvus_dimension: int = 128

    @classmethod
    def from_env(cls) -> "MultiStoreSettings":
        enabled = _env_bool("MEMORY_MULTI_STORE_ENABLED", False)
        return cls(
            enabled=enabled,
            object_store_enabled=_env_bool("MEMORY_OBJECT_STORE_ENABLED", enabled),
            graph_store_enabled=_env_bool("MEMORY_GRAPH_STORE_ENABLED", enabled),
            vector_store_enabled=_env_bool("MEMORY_VECTOR_STORE_ENABLED", enabled),
            minio_endpoint=os.getenv("MEMORY_MINIO_ENDPOINT", "127.0.0.1:9000"),
            minio_access_key=os.getenv("MEMORY_MINIO_ACCESS_KEY", "admin"),
            minio_secret_key=os.getenv("MEMORY_MINIO_SECRET_KEY", "admin123456"),
            minio_secure=_env_bool("MEMORY_MINIO_SECURE", False),
            minio_bucket=os.getenv("MEMORY_MINIO_BUCKET", "memory-platform"),
            neo4j_uri=os.getenv("MEMORY_NEO4J_URI", "bolt://127.0.0.1:7687"),
            neo4j_user=os.getenv("MEMORY_NEO4J_USER", "neo4j"),
            neo4j_password=os.getenv("MEMORY_NEO4J_PASSWORD", "password123"),
            milvus_host=os.getenv("MEMORY_MILVUS_HOST", "127.0.0.1"),
            milvus_port=os.getenv("MEMORY_MILVUS_PORT", "19530"),
            milvus_collection=os.getenv("MEMORY_MILVUS_COLLECTION", "memory_nodes"),
            milvus_evidence_collection=os.getenv("MEMORY_MILVUS_EVIDENCE_COLLECTION", "memory_evidence_chunks"),
            milvus_dimension=int(os.getenv("MEMORY_MILVUS_DIMENSION", "128")),
        )


@dataclass
class StoreRuntimeState:
    enabled: bool
    available: bool = False
    last_error: str | None = None
    writes: int = 0
    reads: int = 0
    errors: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "available": self.available,
            "last_error": self.last_error,
            "writes": self.writes,
            "reads": self.reads,
            "errors": self.errors,
        }

    def mark_success(self, *, write: bool = False, read: bool = False) -> None:
        self.available = True
        self.last_error = None
        if write:
            self.writes += 1
        if read:
            self.reads += 1

    def mark_error(self, exc: Exception | str) -> None:
        self.available = False
        self.last_error = str(exc)
        self.errors += 1


class HashingEmbedder:
    def __init__(self, dimension: int = 128) -> None:
        self.dimension = dimension
        self.scorer = RecallScorer()

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        terms = self.scorer.text_terms(text)
        if not terms:
            return vector
        for term in terms:
            digest = hashlib.sha1(term.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]


class MinioObjectStore:
    def __init__(self, settings: MultiStoreSettings) -> None:
        self.settings = settings
        self.state = StoreRuntimeState(enabled=settings.object_store_enabled)
        self._client = None

    def _connect(self):
        if self._client is not None:
            return self._client
        if Minio is None:
            raise RuntimeError("minio package is not installed")
        client = Minio(
            self.settings.minio_endpoint,
            access_key=self.settings.minio_access_key,
            secret_key=self.settings.minio_secret_key,
            secure=self.settings.minio_secure,
        )
        if not client.bucket_exists(self.settings.minio_bucket):
            client.make_bucket(self.settings.minio_bucket)
        self._client = client
        self.state.available = True
        self.state.last_error = None
        return client

    def put_raw_event(self, event: RawMemoryEvent) -> ObjectRef:
        key = f"raw-events/{_safe_key(event.tenant_id)}/{_safe_key(event.user_id)}/{_safe_key(event.source_event_id)}.json"
        return self.put_content(
            key=key,
            content=event.content,
            source_type=event.source_type.value if hasattr(event.source_type, "value") else str(event.source_type),
            trace_id=event.trace_id,
            metadata={
                "tenant_id": event.tenant_id,
                "user_id": event.user_id,
                "scene": event.scene,
                "source_event_id": event.source_event_id,
                **event.metadata,
            },
            created_at=event.recorded_at,
        )

    def put_evidence(self, node: MemoryNode, evidence_id: str, content: str, metadata: dict[str, Any]) -> ObjectRef:
        key = f"evidence/{_safe_key(node.tenant_id)}/{_safe_key(node.node_id)}/{_safe_key(evidence_id)}.json"
        return self.put_content(
            key=key,
            content=content,
            source_type="evidence",
            trace_id=node.trace_id,
            metadata={
                "tenant_id": node.tenant_id,
                "user_id": node.user_id,
                "memory_id": node.node_id,
                "scene": node.scene,
                "layer": node.layer.value if hasattr(node.layer, "value") else str(node.layer),
                "scope": node.scope,
                "function": node.function,
                **metadata,
            },
            created_at=node.updated_at,
        )

    def put_node_snapshot(self, node: MemoryNode, full_content: str | None = None) -> ObjectRef:
        key = f"nodes/{_safe_key(node.tenant_id)}/{_safe_key(node.node_id)}/versions/{node.version}.json"
        snapshot = node.model_dump(mode="json")
        if full_content is not None:
            snapshot["full_content"] = full_content
        return self.put_content(
            key=key,
            content=full_content if full_content is not None else node.content,
            source_type="node_snapshot",
            trace_id=node.trace_id,
            metadata={
                "tenant_id": node.tenant_id,
                "user_id": node.user_id,
                "memory_id": node.node_id,
                "scene": node.scene,
                "snapshot": snapshot,
            },
            created_at=node.updated_at,
        )

    def put_chat_message(
        self,
        tenant_id: str,
        user_id: str,
        session_id: str,
        message_id: str,
        role: str,
        content: str,
        scene: str,
        trace_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> ObjectRef:
        key = (
            f"chat/{_safe_key(tenant_id)}/{_safe_key(user_id)}/"
            f"{_safe_key(session_id)}/{_safe_key(message_id)}.json"
        )
        return self.put_content(
            key=key,
            content=content,
            source_type=f"chat:{role}",
            trace_id=trace_id,
            metadata={
                "tenant_id": tenant_id,
                "user_id": user_id,
                "session_id": session_id,
                "message_id": message_id,
                "role": role,
                "scene": scene,
                **(metadata or {}),
            },
        )

    def put_content(
        self,
        *,
        key: str,
        content: Any,
        source_type: str,
        trace_id: str | None,
        metadata: dict[str, Any] | None = None,
        created_at=None,
    ) -> ObjectRef:
        pointer = build_content_pointer(
            bucket=self.settings.minio_bucket,
            key=key,
            content=content,
            source_type=source_type,
            trace_id=trace_id,
            metadata=metadata,
            created_at=created_at,
        )
        if not self.state.enabled:
            return pointer.ref.without_uri()
        return self._put_json(pointer.key, pointer.payload, pointer.ref)

    def _put_json(self, key: str, payload: dict[str, Any], ref: ObjectRef) -> ObjectRef:
        if not self.state.enabled:
            return ref.without_uri()
        try:
            data = _json_bytes(payload)
            self._connect().put_object(
                self.settings.minio_bucket,
                key,
                BytesIO(data),
                length=len(data),
                content_type="application/json",
            )
            self.state.mark_success(write=True)
            return ref
        except Exception as exc:  # pragma: no cover - external service guard.
            self.state.mark_error(exc)
            return ref.without_uri()


class Neo4jGraphStore:
    def __init__(self, settings: MultiStoreSettings) -> None:
        self.settings = settings
        self.state = StoreRuntimeState(enabled=settings.graph_store_enabled)
        self._driver = None
        self._constraints_ready = False

    def _connect(self):
        if self._driver is not None:
            return self._driver
        if GraphDatabase is None:
            raise RuntimeError("neo4j package is not installed")
        driver = GraphDatabase.driver(
            self.settings.neo4j_uri,
            auth=(self.settings.neo4j_user, self.settings.neo4j_password),
        )
        driver.verify_connectivity()
        self._driver = driver
        self.state.available = True
        self.state.last_error = None
        return driver

    def _ensure_constraints(self) -> None:
        if self._constraints_ready:
            return
        statements = [
            "CREATE CONSTRAINT memory_id IF NOT EXISTS FOR (m:Memory) REQUIRE m.memory_id IS UNIQUE",
            (
                "CREATE CONSTRAINT subject_key IF NOT EXISTS FOR (s:Subject) "
                "REQUIRE (s.tenant_id, s.subject_type, s.subject_id) IS UNIQUE"
            ),
            "CREATE CONSTRAINT evidence_id IF NOT EXISTS FOR (e:Evidence) REQUIRE e.evidence_id IS UNIQUE",
            "CREATE CONSTRAINT entity_key IF NOT EXISTS FOR (e:Entity) REQUIRE (e.tenant_id, e.name, e.type) IS UNIQUE",
        ]
        driver = self._connect()
        with driver.session() as session:
            for statement in statements:
                session.run(statement).consume()
        self._constraints_ready = True

    def upsert_node(self, node: MemoryNode) -> None:
        if not self.state.enabled:
            return
        try:
            self._ensure_constraints()
            evidence = [
                {
                    "evidence_id": f"{item.source_event_id or 'event'}:{item.atom_id}",
                    "atom_id": item.atom_id,
                    "source_event_id": item.source_event_id,
                    "object_uri": item.object_uri,
                    "content_hash": item.content_hash,
                    "excerpt": item.content_excerpt or content_excerpt(item.content),
                    "confidence": item.confidence,
                    "polarity": item.polarity.value if hasattr(item.polarity, "value") else str(item.polarity),
                    "trace_id": item.trace_id,
                }
                for item in node.evidence
            ]
            entities = [
                {
                    "name": str(entity.get("name")),
                    "type": str(entity.get("type") or "keyword"),
                    "role": str(entity.get("role") or "mentioned"),
                }
                for entity in node.metadata.get("entities", [])
                if entity.get("name")
            ]
            params = {
                "memory_id": node.node_id,
                "tenant_id": node.tenant_id,
                "user_id": node.user_id,
                "subject_type": node.subject_type,
                "subject_id": node.subject_id,
                "scope": node.scope,
                "scene": node.scene,
                "layer": node.layer.value if hasattr(node.layer, "value") else str(node.layer),
                "function": node.function,
                "title": node.title,
                "content": content_excerpt(node.content),
                "confidence": node.confidence,
                "activation": node.activation,
                "status": node.status.value if hasattr(node.status, "value") else str(node.status),
                "version": node.version,
                "updated_at": node.updated_at.isoformat(),
                "trace_id": node.trace_id,
                "evidence": evidence,
                "entities": entities,
            }
            cypher = """
MERGE (m:Memory {memory_id: $memory_id})
SET m.tenant_id = $tenant_id,
    m.user_id = $user_id,
    m.subject_type = $subject_type,
    m.subject_id = $subject_id,
    m.scope = $scope,
    m.scene = $scene,
    m.layer = $layer,
    m.function = $function,
    m.title = $title,
    m.content = $content,
    m.confidence = $confidence,
    m.activation = $activation,
    m.status = $status,
    m.version = $version,
    m.updated_at = $updated_at,
    m.trace_id = $trace_id
MERGE (s:Subject {tenant_id: $tenant_id, subject_type: $subject_type, subject_id: $subject_id})
MERGE (s)-[:HAS_MEMORY]->(m)
MERGE (sc:Scene {name: $scene})
MERGE (m)-[:IN_SCENE]->(sc)
MERGE (l:MemoryLayer {name: $layer})
MERGE (m)-[:IN_LAYER]->(l)
MERGE (f:MemoryFunction {name: $function})
MERGE (m)-[:HAS_FUNCTION]->(f)
WITH m
UNWIND $evidence AS ev
MERGE (e:Evidence {evidence_id: ev.evidence_id})
SET e.atom_id = ev.atom_id,
    e.source_event_id = ev.source_event_id,
    e.object_uri = ev.object_uri,
    e.content_hash = ev.content_hash,
    e.excerpt = ev.excerpt,
    e.confidence = ev.confidence,
    e.polarity = ev.polarity,
    e.trace_id = ev.trace_id
MERGE (m)-[:EVIDENCED_BY]->(e)
WITH m
UNWIND $entities AS ent
MERGE (entity:Entity {tenant_id: $tenant_id, name: ent.name, type: ent.type})
SET entity.role = ent.role
MERGE (m)-[:MENTIONS]->(entity)
"""
            with self._connect().session() as session:
                session.run(cypher, **params).consume()
            self.state.mark_success(write=True)
        except Exception as exc:  # pragma: no cover - external service guard.
            self.state.mark_error(exc)


class MilvusVectorStore:
    def __init__(self, settings: MultiStoreSettings) -> None:
        self.settings = settings
        self.state = StoreRuntimeState(enabled=settings.vector_store_enabled)
        self.embedder = HashingEmbedder(settings.milvus_dimension)
        self._node_collection = None
        self._evidence_collection = None
        self._alias = "memory_platform"

    def _connect(self):
        if self._node_collection is not None:
            return self._node_collection
        self._ensure_client()
        if not utility.has_collection(self.settings.milvus_collection, using=self._alias):
            fields = [
                FieldSchema(name="memory_id", dtype=DataType.VARCHAR, max_length=128, is_primary=True),
                FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.settings.milvus_dimension),
                FieldSchema(name="tenant_id", dtype=DataType.VARCHAR, max_length=80),
                FieldSchema(name="user_id", dtype=DataType.VARCHAR, max_length=120),
                FieldSchema(name="scene", dtype=DataType.VARCHAR, max_length=80),
                FieldSchema(name="scope", dtype=DataType.VARCHAR, max_length=80),
                FieldSchema(name="layer", dtype=DataType.VARCHAR, max_length=8),
                FieldSchema(name="function", dtype=DataType.VARCHAR, max_length=80),
                FieldSchema(name="confidence", dtype=DataType.FLOAT),
                FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=4096),
            ]
            schema = CollectionSchema(fields=fields, description="memory_platform memory node vectors")
            collection = Collection(self.settings.milvus_collection, schema=schema, using=self._alias)
            collection.create_index(
                field_name="embedding",
                index_params={"metric_type": "IP", "index_type": "FLAT", "params": {}},
            )
        else:
            collection = Collection(self.settings.milvus_collection, using=self._alias)
        collection.load()
        self._node_collection = collection
        self.state.available = True
        self.state.last_error = None
        return collection

    def _connect_evidence(self):
        if self._evidence_collection is not None:
            return self._evidence_collection
        self._ensure_client()
        if not utility.has_collection(self.settings.milvus_evidence_collection, using=self._alias):
            fields = [
                FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=256, is_primary=True),
                FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.settings.milvus_dimension),
                FieldSchema(name="memory_id", dtype=DataType.VARCHAR, max_length=128),
                FieldSchema(name="evidence_id", dtype=DataType.VARCHAR, max_length=256),
                FieldSchema(name="tenant_id", dtype=DataType.VARCHAR, max_length=80),
                FieldSchema(name="user_id", dtype=DataType.VARCHAR, max_length=120),
                FieldSchema(name="scene", dtype=DataType.VARCHAR, max_length=80),
                FieldSchema(name="scope", dtype=DataType.VARCHAR, max_length=80),
                FieldSchema(name="layer", dtype=DataType.VARCHAR, max_length=8),
                FieldSchema(name="function", dtype=DataType.VARCHAR, max_length=80),
                FieldSchema(name="object_uri", dtype=DataType.VARCHAR, max_length=512),
                FieldSchema(name="content_hash", dtype=DataType.VARCHAR, max_length=128),
                FieldSchema(name="excerpt", dtype=DataType.VARCHAR, max_length=4096),
            ]
            schema = CollectionSchema(fields=fields, description="memory_platform evidence chunk vectors")
            collection = Collection(self.settings.milvus_evidence_collection, schema=schema, using=self._alias)
            collection.create_index(
                field_name="embedding",
                index_params={"metric_type": "IP", "index_type": "FLAT", "params": {}},
            )
        else:
            collection = Collection(self.settings.milvus_evidence_collection, using=self._alias)
        collection.load()
        self._evidence_collection = collection
        self.state.available = True
        self.state.last_error = None
        return collection

    def _ensure_client(self) -> None:
        if any(item is None for item in (Collection, CollectionSchema, DataType, FieldSchema, connections, utility)):
            raise RuntimeError("pymilvus package is not installed")
        connections.connect(
            alias=self._alias,
            host=self.settings.milvus_host,
            port=self.settings.milvus_port,
        )

    def upsert_node(self, node: MemoryNode) -> None:
        if not self.state.enabled:
            return
        try:
            collection = self._connect()
            row = [
                [node.node_id],
                [self.embedder.embed(f"{node.title}\n{node.content}\n{node.summary or ''}")],
                [node.tenant_id],
                [node.user_id],
                [node.scene],
                [node.scope],
                [node.layer.value if hasattr(node.layer, "value") else str(node.layer)],
                [node.function],
                [float(node.confidence)],
                [content_excerpt(node.content, 4096)],
            ]
            expr = f"memory_id in [{json.dumps(node.node_id)}]"
            try:
                collection.delete(expr)
            except Exception:
                pass
            collection.insert(row)
            collection.flush()
            self.state.mark_success(write=True)
        except Exception as exc:  # pragma: no cover - external service guard.
            self.state.mark_error(exc)

    def upsert_evidence_chunks(self, node: MemoryNode, evidence_id: str, content: str, ref: ObjectRef | None = None) -> None:
        if not self.state.enabled:
            return
        try:
            collection = self._connect_evidence()
            chunks = self._chunks(content)
            if not chunks:
                return
            expr = f'evidence_id in [{json.dumps(evidence_id)}]'
            try:
                collection.delete(expr)
            except Exception:
                pass
            rows = [
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
                [],
            ]
            for index, chunk in enumerate(chunks):
                chunk_id = f"{evidence_id}:{index}"
                rows[0].append(chunk_id)
                rows[1].append(self.embedder.embed(chunk))
                rows[2].append(node.node_id)
                rows[3].append(evidence_id)
                rows[4].append(node.tenant_id)
                rows[5].append(node.user_id)
                rows[6].append(node.scene)
                rows[7].append(node.scope)
                rows[8].append(node.layer.value if hasattr(node.layer, "value") else str(node.layer))
                rows[9].append(node.function)
                rows[10].append((ref.object_uri if ref else "") or "")
                rows[11].append((ref.content_hash if ref else build_object_ref(content).content_hash) or "")
                rows[12].append(content_excerpt(chunk, 4096))
            collection.insert(rows)
            collection.flush()
            self.state.mark_success(write=True)
        except Exception as exc:  # pragma: no cover - external service guard.
            self.state.mark_error(exc)

    def search(self, query: str, candidates: list[MemoryNode], limit: int) -> list[dict[str, Any]]:
        if not self.state.enabled or not candidates:
            return []
        try:
            node_hits = self._search_nodes(query, candidates, limit)
            chunk_hits = self._search_chunks(query, candidates, limit)
            self.state.mark_success(read=True)
            return node_hits + chunk_hits
        except Exception as exc:  # pragma: no cover - external service guard.
            self.state.mark_error(exc)
            return []

    def _search_nodes(self, query: str, candidates: list[MemoryNode], limit: int) -> list[dict[str, Any]]:
        collection = self._connect()
        quoted_ids = ", ".join(json.dumps(node.node_id) for node in candidates)
        expr = f"memory_id in [{quoted_ids}]"
        results = collection.search(
            data=[self.embedder.embed(query)],
            anns_field="embedding",
            param={"metric_type": "IP", "params": {}},
            limit=limit,
            expr=expr,
            output_fields=["memory_id"],
        )
        hits: list[dict[str, Any]] = []
        for hit in results[0] if results else []:
            memory_id = hit.entity.get("memory_id") if getattr(hit, "entity", None) else str(hit.id)
            hits.append({"kind": "node", "memory_id": str(memory_id), "score": float(hit.score)})
        return hits

    def _search_chunks(self, query: str, candidates: list[MemoryNode], limit: int) -> list[dict[str, Any]]:
        collection = self._connect_evidence()
        quoted_ids = ", ".join(json.dumps(node.node_id) for node in candidates)
        expr = f"memory_id in [{quoted_ids}]"
        results = collection.search(
            data=[self.embedder.embed(query)],
            anns_field="embedding",
            param={"metric_type": "IP", "params": {}},
            limit=limit,
            expr=expr,
            output_fields=[
                "chunk_id",
                "memory_id",
                "evidence_id",
                "object_uri",
                "content_hash",
                "layer",
                "scope",
                "function",
                "excerpt",
            ],
        )
        hits: list[dict[str, Any]] = []
        for hit in results[0] if results else []:
            entity = hit.entity if getattr(hit, "entity", None) else {}
            hits.append(
                {
                    "kind": "evidence_chunk",
                    "memory_id": str(entity.get("memory_id")),
                    "score": float(hit.score),
                    "chunk": {
                        "chunk_id": entity.get("chunk_id"),
                        "evidence_id": entity.get("evidence_id"),
                        "object_uri": entity.get("object_uri"),
                        "content_hash": entity.get("content_hash"),
                        "layer": entity.get("layer"),
                        "scope": entity.get("scope"),
                        "function": entity.get("function"),
                        "excerpt": entity.get("excerpt"),
                        "score": float(hit.score),
                    },
                }
            )
        return hits

    def _chunks(self, content: str, size: int = 500, overlap: int = 80) -> list[str]:
        text = (content or "").strip()
        if not text:
            return []
        if len(text) <= size:
            return [text]
        chunks = []
        step = max(1, size - overlap)
        for start in range(0, len(text), step):
            chunk = text[start : start + size]
            if chunk:
                chunks.append(chunk)
        return chunks


@dataclass
class MultiStoreProjector:
    settings: MultiStoreSettings
    object_store: MinioObjectStore | None = None
    graph_store: Neo4jGraphStore | None = None
    vector_store: MilvusVectorStore | None = None
    projection_errors: list[str] = field(default_factory=list)

    @classmethod
    def from_env(cls) -> "MultiStoreProjector":
        settings = MultiStoreSettings.from_env()
        return cls(
            settings=settings,
            object_store=MinioObjectStore(settings) if settings.object_store_enabled else None,
            graph_store=Neo4jGraphStore(settings) if settings.graph_store_enabled else None,
            vector_store=MilvusVectorStore(settings) if settings.vector_store_enabled else None,
        )

    @property
    def enabled(self) -> bool:
        return bool(self.object_store or self.graph_store or self.vector_store)

    def put_raw_event_object(self, event: RawMemoryEvent) -> ObjectRef:
        if self.object_store:
            ref = self.object_store.put_raw_event(event)
            self._remember_error("minio", self.object_store.state)
            return ref
        return build_object_ref(event.content)

    def put_feedback_comment_object(
        self,
        tenant_id: str,
        user_id: str,
        scene: str,
        feedback_id: str,
        content: str,
        trace_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> ObjectRef:
        if self.object_store:
            synthetic_event = RawMemoryEvent(
                tenant_id=tenant_id,
                user_id=user_id,
                scene=scene,
                source_event_id=f"feedback:{feedback_id}",
                source_type=SourceType.FEEDBACK,
                content=content,
                metadata=metadata or {},
                trace_id=trace_id,
            )
            ref = self.object_store.put_raw_event(synthetic_event)
            self._remember_error("minio", self.object_store.state)
            return ref
        return build_object_ref(content)

    def put_evidence_object(self, node: MemoryNode, evidence_id: str, content: str, metadata: dict[str, Any]) -> ObjectRef:
        if self.object_store:
            ref = self.object_store.put_evidence(node, evidence_id, content, metadata)
            self._remember_error("minio", self.object_store.state)
            return ref
        return build_object_ref(content)

    def put_node_snapshot_object(self, node: MemoryNode, full_content: str | None = None) -> ObjectRef:
        if self.object_store:
            ref = self.object_store.put_node_snapshot(node, full_content=full_content)
            self._remember_error("minio", self.object_store.state)
            return ref
        return build_object_ref(full_content if full_content is not None else node.content)

    def put_chat_message_object(
        self,
        tenant_id: str,
        user_id: str,
        session_id: str,
        message_id: str,
        role: str,
        content: str,
        scene: str,
        trace_id: str,
        metadata: dict[str, Any] | None = None,
    ) -> ObjectRef:
        if self.object_store:
            ref = self.object_store.put_chat_message(
                tenant_id=tenant_id,
                user_id=user_id,
                session_id=session_id,
                message_id=message_id,
                role=role,
                content=content,
                scene=scene,
                trace_id=trace_id,
                metadata=metadata,
            )
            self._remember_error("minio", self.object_store.state)
            return ref
        return build_object_ref(content)

    def project_raw_event(self, event: RawMemoryEvent) -> None:
        object_refs = event.metadata.get("object_refs", {}) if isinstance(event.metadata, dict) else {}
        if self.object_store and "raw_event" not in object_refs:
            self.object_store.put_raw_event(event)
            self._remember_error("minio", self.object_store.state)

    def project_node(self, node: MemoryNode) -> None:
        object_refs = node.metadata.get("object_refs", {}) if isinstance(node.metadata, dict) else {}
        if self.object_store and "node_snapshot" not in object_refs:
            self.object_store.put_node_snapshot(node)
            self._remember_error("minio", self.object_store.state)
        if self.graph_store:
            self.graph_store.upsert_node(node)
            self._remember_error("neo4j", self.graph_store.state)
        if self.vector_store:
            self.vector_store.upsert_node(node)
            self._remember_error("milvus", self.vector_store.state)

    def project_evidence_chunk(self, node: MemoryNode, evidence_id: str, content: str, ref: ObjectRef | None = None) -> None:
        if self.vector_store:
            self.vector_store.upsert_evidence_chunks(node, evidence_id, content, ref)
            self._remember_error("milvus", self.vector_store.state)

    def rebuild(self, nodes: list[MemoryNode]) -> None:
        if not self.vector_store:
            return
        for node in nodes:
            self.vector_store.upsert_node(node)
            for evidence in node.evidence:
                self.vector_store.upsert_evidence_chunks(
                    node,
                    f"{evidence.source_event_id or 'event'}:{evidence.atom_id}",
                    evidence.content,
                    build_object_ref(evidence.content, object_uri=evidence.object_uri),
                )
        self._remember_error("milvus", self.vector_store.state)

    def search_vectors(self, query: str, candidates: list[MemoryNode], limit: int) -> list[dict[str, Any]]:
        if not self.vector_store:
            return []
        hits = self.vector_store.search(query, candidates, limit)
        self._remember_error("milvus", self.vector_store.state)
        return hits

    def projection_error_count(self) -> int:
        stores = [store for store in (self.object_store, self.graph_store, self.vector_store) if store]
        return sum(store.state.errors for store in stores)

    def _remember_error(self, store: str, state: StoreRuntimeState) -> None:
        if state.last_error:
            entry = f"{store}: {state.last_error}"
            if not self.projection_errors or self.projection_errors[-1] != entry:
                self.projection_errors.append(entry)
            self.projection_errors = self.projection_errors[-20:]

    def health(self) -> dict[str, Any]:
        stores = {
            "minio": self.object_store.state.as_dict() if self.object_store else {"enabled": False},
            "neo4j": self.graph_store.state.as_dict() if self.graph_store else {"enabled": False},
            "milvus": self.vector_store.state.as_dict() if self.vector_store else {"enabled": False},
        }
        return {
            "enabled": self.enabled,
            "stores": stores,
            "projection_errors": self.projection_errors[-10:],
        }
