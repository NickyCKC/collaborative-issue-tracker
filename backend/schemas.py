"""Validated request bodies and explicit public response fields."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_serializer, field_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class RequestBody(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Credentials(RequestBody):
    username: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, pattern=r'^[a-z0-9_]{3,32}$')]
    # Passwords are not trimmed or silently truncated.
    password: Annotated[str, StringConstraints(min_length=12, max_length=128)]

    @field_validator('username', mode='before')
    @classmethod
    def normalize_username(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str


class AuthRead(BaseModel):
    user: UserRead
    csrf_token: str
    expires_at: datetime


class RecoveryAuthRead(AuthRead):
    recovery_code: str


class PasswordConfirmation(RequestBody):
    password: Annotated[str, StringConstraints(min_length=12, max_length=128)]


class RecoveryInput(Credentials):
    recovery_code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=43, max_length=43)]


class WorkspaceInput(RequestBody):
    name: Name


class ProjectInput(RequestBody):
    name: Name
    description: Description = ''


class IssueInput(RequestBody):
    title: Title
    description: Description = ''
    status: Literal['todo', 'in_progress', 'done'] = 'todo'
    priority: Literal['low', 'medium', 'high'] = 'medium'
    assignee_id: Annotated[int, Field(strict=True, gt=0, le=2147483647)] | None = None


class InvitationInput(RequestBody):
    username: Annotated[str, StringConstraints(pattern=r'^[a-z0-9_]{3,32}$')]

    @field_validator('username', mode='before')
    @classmethod
    def normalize_username(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class AcceptInvitation(RequestBody):
    token: Annotated[str, StringConstraints(strip_whitespace=True, min_length=43, max_length=43)]


class InvitationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    workspace_id: int
    username: str
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None


class InvitationCreated(InvitationRead):
    token: str


class RoleInput(RequestBody):
    role: Literal['owner', 'member']


class CommentInput(RequestBody):
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class CommentRead(BaseModel):
    id: int
    version: int
    author_id: int | None
    username: str | None
    body: str
    created_at: datetime
    updated_at: datetime


class ActivityRead(BaseModel):
    id: int
    issue_number: int
    actor_id: int | None
    username: str | None
    action: str
    details: dict
    created_at: datetime


class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    version: int
    name: str
    role: Literal['owner', 'member']


class MemberRead(BaseModel):
    user_id: int
    username: str
    role: Literal['owner', 'member']


class ProjectRead(ProjectInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    version: int
    workspace_id: int
    created_at: datetime

    @field_serializer('created_at')
    def utc_timestamp(self, value: datetime) -> str:
        return value.astimezone(timezone.utc).isoformat()


class IssueRead(IssueInput):
    model_config = ConfigDict(from_attributes=True)
    id: int
    version: int
    project_id: int
    created_at: datetime
    updated_at: datetime

    @field_serializer('created_at', 'updated_at')
    def utc_timestamp(self, value: datetime) -> str:
        return value.astimezone(timezone.utc).isoformat()


class IssuePage(BaseModel):
    items: list[IssueRead]
    total: int
    in_progress: int
    done: int
    through_id: int
    next_before_id: int | None


class CommentPage(BaseModel):
    items: list[CommentRead]
    next_before_id: int | None


class ActivityPage(BaseModel):
    items: list[ActivityRead]
    next_before_id: int | None
