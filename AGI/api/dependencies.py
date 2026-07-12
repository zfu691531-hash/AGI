import Base.Repository  # noqa: F401 - ensure Base auth DB connection is registered first
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from Base.Models.userModel import UserModel
from Base.Service.authService import AuthService

security = HTTPBearer(auto_error=False)
SOPHIE_LOCAL_USER_ID = "sophie-local-user"


def get_sophie_local_user_id() -> str:
    """Return the server-owned identity for the local single-user Sophie UI."""
    return SOPHIE_LOCAL_USER_ID


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> UserModel:
    if not credentials:
        raise HTTPException(status_code=401, detail="缺少认证信息")
    user = AuthService.get_current_user(credentials.credentials)
    if not user:
        raise HTTPException(status_code=401, detail="Token 无效或已过期")
    return user


def get_current_user_id(user: UserModel = Depends(get_current_user)) -> str:
    return str(user.id)
