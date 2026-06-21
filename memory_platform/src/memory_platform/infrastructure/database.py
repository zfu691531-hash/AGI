from __future__ import annotations

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    inspect,
    text,
)
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()


class RawEventRecord(Base):
    __tablename__ = "memory_raw_events"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", "source_event_id", name="uq_raw_event_source"),
    )

    id = Column(String(64), primary_key=True)
    tenant_id = Column(String(80), index=True, nullable=False)
    user_id = Column(String(120), index=True, nullable=False)
    scene = Column(String(80), index=True, nullable=False)
    source_event_id = Column(String(160), index=True, nullable=False)
    source_type = Column(String(40), nullable=False)
    content = Column(Text, nullable=False)
    occurred_at = Column(DateTime(timezone=True), nullable=True)
    recorded_at = Column(DateTime(timezone=True), nullable=False)
    metadata_json = Column(Text, nullable=False, default="{}")
    trace_id = Column(String(120), index=True, nullable=False)


class AtomRecord(Base):
    __tablename__ = "memory_atoms"

    atom_id = Column(String(64), primary_key=True)
    node_id = Column(String(64), index=True, nullable=False)
    tenant_id = Column(String(80), index=True, nullable=False)
    user_id = Column(String(120), index=True, nullable=False)
    scene = Column(String(80), index=True, nullable=False)
    source_event_id = Column(String(160), index=True, nullable=False)
    content = Column(Text, nullable=False)
    occurred_at = Column(DateTime(timezone=True), nullable=True)
    recorded_at = Column(DateTime(timezone=True), nullable=False)
    source_type = Column(String(40), nullable=False)
    modalities_json = Column(Text, nullable=False, default="[]")
    logical_polarity = Column(String(40), nullable=False)
    emotion_json = Column(Text, nullable=True)
    psychological_tags_json = Column(Text, nullable=False, default="[]")
    entities_json = Column(Text, nullable=False, default="[]")
    confidence = Column(Float, nullable=False)
    importance = Column(Float, nullable=False)
    suggested_layer = Column(String(4), nullable=True)
    metadata_json = Column(Text, nullable=False, default="{}")


class NodeRecord(Base):
    __tablename__ = "memory_nodes"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "user_id",
            "subject_type",
            "subject_id",
            "scope",
            "scene",
            "layer",
            "function",
            "normalized_key",
            name="uq_memory_node_key",
        ),
    )

    node_id = Column(String(64), primary_key=True)
    tenant_id = Column(String(80), index=True, nullable=False)
    user_id = Column(String(120), index=True, nullable=False)
    subject_type = Column(String(80), index=True, nullable=False, default="user")
    subject_id = Column(String(120), index=True, nullable=False, default="")
    scope = Column(String(80), index=True, nullable=False, default="private")
    scene = Column(String(80), index=True, nullable=False)
    layer = Column(String(4), index=True, nullable=False)
    function = Column(String(80), index=True, nullable=False, default="fact")
    node_type = Column(String(80), nullable=False)
    title = Column(String(240), nullable=False)
    content = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    status = Column(String(40), index=True, nullable=False)
    confidence = Column(Float, nullable=False)
    activation = Column(Float, nullable=False)
    normalized_key = Column(String(80), index=True, nullable=False)
    evidence_json = Column(Text, nullable=False, default="[]")
    version = Column(Integer, nullable=False, default=1)
    valid_from = Column(DateTime(timezone=True), nullable=False)
    valid_to = Column(DateTime(timezone=True), nullable=True)
    ttl_seconds = Column(Integer, nullable=True)
    updated_at = Column(DateTime(timezone=True), index=True, nullable=False)
    trace_id = Column(String(120), index=True, nullable=True)
    metadata_json = Column(Text, nullable=False, default="{}")


class ChatMessageRecord(Base):
    __tablename__ = "chat_messages"

    message_id = Column(String(64), primary_key=True)
    tenant_id = Column(String(80), index=True, nullable=False)
    user_id = Column(String(120), index=True, nullable=False)
    session_id = Column(String(120), index=True, nullable=False)
    scene = Column(String(80), index=True, nullable=False)
    role = Column(String(40), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), index=True, nullable=False)
    trace_id = Column(String(120), index=True, nullable=False)
    memory_context_json = Column(Text, nullable=False, default="{}")


class FeedbackRecord(Base):
    __tablename__ = "memory_feedback"

    feedback_id = Column(String(64), primary_key=True)
    tenant_id = Column(String(80), index=True, nullable=False)
    user_id = Column(String(120), index=True, nullable=False)
    scene = Column(String(80), index=True, nullable=False)
    target_id = Column(String(120), index=True, nullable=False)
    accepted = Column(Integer, nullable=True)
    score = Column(Float, nullable=True)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), index=True, nullable=False)
    trace_id = Column(String(120), index=True, nullable=False)
    metadata_json = Column(Text, nullable=False, default="{}")


def create_engine_and_session(database_url: str):
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=connect_args, future=True)
    return engine, sessionmaker(bind=engine, expire_on_commit=False, future=True)


def init_database(engine) -> None:
    Base.metadata.create_all(engine)
    _ensure_sqlite_compat_columns(engine)


def _ensure_sqlite_compat_columns(engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    inspector = inspect(engine)
    table_names = set(inspector.get_table_names())
    if "memory_nodes" not in table_names:
        return
    existing = {column["name"] for column in inspector.get_columns("memory_nodes")}
    migrations = {
        "subject_type": "ALTER TABLE memory_nodes ADD COLUMN subject_type VARCHAR(80) NOT NULL DEFAULT 'user'",
        "subject_id": "ALTER TABLE memory_nodes ADD COLUMN subject_id VARCHAR(120) NOT NULL DEFAULT ''",
        "scope": "ALTER TABLE memory_nodes ADD COLUMN scope VARCHAR(80) NOT NULL DEFAULT 'private'",
        "function": "ALTER TABLE memory_nodes ADD COLUMN function VARCHAR(80) NOT NULL DEFAULT 'fact'",
        "trace_id": "ALTER TABLE memory_nodes ADD COLUMN trace_id VARCHAR(120)",
    }
    with engine.begin() as connection:
        for column, statement in migrations.items():
            if column not in existing:
                connection.execute(text(statement))
        indexes = {
            "idx_memory_nodes_subject": (
                "CREATE INDEX IF NOT EXISTS idx_memory_nodes_subject "
                "ON memory_nodes (tenant_id, subject_type, subject_id)"
            ),
            "idx_memory_nodes_scope_function": (
                "CREATE INDEX IF NOT EXISTS idx_memory_nodes_scope_function "
                "ON memory_nodes (tenant_id, scope, function)"
            ),
            "idx_memory_nodes_trace": "CREATE INDEX IF NOT EXISTS idx_memory_nodes_trace ON memory_nodes (trace_id)",
        }
        for statement in indexes.values():
            connection.execute(text(statement))
