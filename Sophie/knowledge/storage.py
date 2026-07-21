import hashlib
import os
from pathlib import Path


class LocalKnowledgeStorage:
    """Private local blob storage; callers persist only opaque storage refs."""

    def __init__(self, root: Path | None = None):
        configured = os.getenv("SOPHIE_KNOWLEDGE_DIR")
        self.root = root or (Path(configured).expanduser() if configured else Path.home() / "Library" / "Application Support" / "Sophie" / "knowledge")

    def put(self, knowledge_base_id: str, document_id: str, filename: str, content: bytes) -> tuple[str, str]:
        digest = hashlib.sha256(content).hexdigest()
        suffix = Path(filename).suffix.lower()
        target_dir = self.root / knowledge_base_id
        target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = target_dir / f"{document_id}{suffix}"
        temporary = target.with_suffix(f"{target.suffix}.part")
        temporary.write_bytes(content)
        temporary.chmod(0o600)
        temporary.replace(target)
        return f"local:{knowledge_base_id}/{target.name}", digest

    def read(self, storage_ref: str) -> bytes:
        return self._resolve(storage_ref).read_bytes()

    def delete(self, storage_ref: str) -> None:
        try:
            self._resolve(storage_ref).unlink(missing_ok=True)
        except FileNotFoundError:
            pass

    def _resolve(self, storage_ref: str) -> Path:
        if not storage_ref.startswith("local:"):
            raise ValueError("unsupported_storage_ref")
        relative = Path(storage_ref.removeprefix("local:"))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("invalid_storage_ref")
        resolved = (self.root / relative).resolve()
        root = self.root.resolve()
        if resolved != root and root not in resolved.parents:
            raise ValueError("invalid_storage_ref")
        return resolved
