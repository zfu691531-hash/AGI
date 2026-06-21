from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

MAX_CONTENT_EXCERPT_CHARS = 500


def stable_content_bytes(content: Any) -> bytes:
    if isinstance(content, str):
        return content.encode("utf-8")
    return json.dumps(content, ensure_ascii=False, default=str, sort_keys=True).encode("utf-8")


def content_excerpt(content: Any, limit: int = MAX_CONTENT_EXCERPT_CHARS) -> str:
    if content is None:
        return ""
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False, default=str, sort_keys=True)
    return text[:limit]


def content_hash(content: Any) -> str:
    return hashlib.sha256(stable_content_bytes(content)).hexdigest()


@dataclass(frozen=True)
class ObjectRef:
    object_uri: str | None
    content_hash: str
    size_bytes: int
    content_excerpt: str
    key: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "object_uri": self.object_uri,
            "content_hash": self.content_hash,
            "size_bytes": self.size_bytes,
            "content_excerpt": self.content_excerpt,
            "key": self.key,
        }

    def without_uri(self) -> "ObjectRef":
        return ObjectRef(
            object_uri=None,
            content_hash=self.content_hash,
            size_bytes=self.size_bytes,
            content_excerpt=self.content_excerpt,
            key=self.key,
        )


@dataclass(frozen=True)
class ContentPointer:
    key: str
    object_uri: str
    payload: dict[str, Any]
    ref: ObjectRef


def build_object_ref(content: Any, object_uri: str | None = None, key: str | None = None) -> ObjectRef:
    data = stable_content_bytes(content)
    return ObjectRef(
        object_uri=object_uri,
        content_hash=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
        content_excerpt=content_excerpt(content),
        key=key,
    )


def build_content_pointer(
    *,
    bucket: str,
    key: str,
    content: Any,
    source_type: str,
    trace_id: str | None,
    metadata: dict[str, Any] | None = None,
    created_at: datetime | None = None,
) -> ContentPointer:
    object_uri = f"minio://{bucket}/{key}"
    ref = build_object_ref(content, object_uri=object_uri, key=key)
    payload = {
        "content": content,
        "content_hash": ref.content_hash,
        "source_type": source_type,
        "trace_id": trace_id,
        "metadata": metadata or {},
        "created_at": (created_at or datetime.now(timezone.utc)).isoformat(),
    }
    return ContentPointer(key=key, object_uri=object_uri, payload=payload, ref=ref)
