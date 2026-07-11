from AGI.models.db.session import AGISession


class AGISessionService:
    def get_or_create(self, user_id: str, session_uuid: str = None, title: str = None, model_name: str = None):
        session = AGISession.get_user_session(user_id, session_uuid) if session_uuid else None
        if session:
            return session
        return AGISession.create_for_user(user_id=user_id, title=title, model_name=model_name)

    def list_sessions(self, user_id: str, limit: int = 30, offset: int = 0):
        return AGISession.list_by_user(user_id=user_id, limit=limit, offset=offset)

