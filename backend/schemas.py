"""Validated request bodies and explicit public response fields."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, field_serializer

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class RequestBody(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ProjectInput(RequestBody):
    name: Name
    description: Description = ''


class IssueInput(RequestBody):
    title: Title
    description: Description = ''
    status: Literal['todo', 'in_progress', 'done'] = 'todo'
    priority: Literal['low', 'medium', 'high'] = 'medium'


class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str


class ProjectRead(ProjectInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    workspace_id: int
    created_at: datetime

    @field_serializer('created_at')
    def utc_timestamp(self, value: datetime) -> str:
        return value.astimezone(timezone.utc).isoformat()


class IssueRead(IssueInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    project_id: int
    created_at: datetime
    updated_at: datetime

    @field_serializer('created_at', 'updated_at')
    def utc_timestamp(self, value: datetime) -> str:
        return value.astimezone(timezone.utc).isoformat()
