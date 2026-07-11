import json
from typing import Optional

from AGI.models.db.productivity import AGINote


class AGINoteService:
    def create_note(
        self,
        user_id: str,
        title: str,
        content: str,
        session_uuid: Optional[str] = None,
        message_uuid: Optional[str] = None,
        source_type: str = "manual",
        metadata: Optional[dict] = None,
    ) -> dict:
        note = AGINote(
            user_id=user_id,
            session_uuid=session_uuid,
            message_uuid=message_uuid,
            title=title[:255],
            content=content,
            source_type=source_type,
            metadata_json=json.dumps(metadata or {}, ensure_ascii=False),
        )
        note.save()
        return note.to_dict()

    def list_notes(self, user_id: str, limit: int = 50, offset: int = 0) -> list[dict]:
        return [item.to_dict() for item in AGINote.list_by_user(user_id=user_id, limit=limit, offset=offset)]
