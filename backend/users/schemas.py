from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from backend.core.schemas import CredentialsInput, Input


class UserCreate(CredentialsInput):
    display_name: str = Field(min_length=1, max_length=120)
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("display_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A display name is required")
        return value.strip()


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    username: str
    display_name: str
    role: Literal["user", "admin"]
    is_active: bool
    created_at: int


class UserStatus(Input):
    is_active: bool


class UserPage(BaseModel):
    items: list[UserRead]
    total: int
    page: int
    page_size: int
