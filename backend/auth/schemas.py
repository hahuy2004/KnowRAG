from pydantic import BaseModel

from backend.core.schemas import CredentialsInput
from backend.users.schemas import UserRead


class LoginInput(CredentialsInput):
    pass


class AuthRead(BaseModel):
    user: UserRead
    csrf_token: str
    access_expires_at: int
    session_expires_at: int
