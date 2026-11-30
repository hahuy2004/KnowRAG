from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.core.schemas import Input


class NotebookInput(Input):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A title is required")
        return value.strip()


class NotebookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    title: str
    description: str
    created_at: int
    updated_at: int


class NotebookPage(BaseModel):
    items: list[NotebookRead]
    total: int
    page: int
    page_size: int
