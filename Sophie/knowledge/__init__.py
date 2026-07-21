"""Agent-bound RAG knowledge bases, deliberately separate from memory."""

from Sophie.knowledge.service import KnowledgeService, MySQLKnowledgeStore

__all__ = ["KnowledgeService", "MySQLKnowledgeStore"]
