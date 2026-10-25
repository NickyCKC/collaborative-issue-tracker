"""Scoped literal search with ID-based pages and a ceiling against new inserts."""
from typing import Annotated, Literal

from fastapi import HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select

from backend.models import Issue


class IssueQuery(BaseModel):
    model_config = ConfigDict(extra='forbid')
    q: str = Field(default='', max_length=200)
    status: Literal['todo', 'in_progress', 'done'] | None = None
    priority: Literal['low', 'medium', 'high'] | None = None
    assignee_id: int | None = Field(default=None, gt=0, le=2147483647)
    unassigned: bool = False
    limit: int = Field(default=20, ge=1, le=100)
    before_id: int | None = Field(default=None, gt=0, le=2147483647)
    through_id: int | None = Field(default=None, ge=0, le=2147483647)


Search = Annotated[IssueQuery, Query()]
PageSize = Annotated[int, Query(ge=1, le=100)]
Before = Annotated[int | None, Query(gt=0, le=2147483647)]


def issue_page(session, project_id, query):
    if query.assignee_id is not None and query.unassigned:
        raise HTTPException(422, 'Choose an assignee or Unassigned, not both.')
    if query.before_id is not None and query.through_id is None:
        raise HTTPException(422, 'A continuation page requires through_id.')
    ceiling = query.through_id
    if ceiling is None:
        ceiling = session.scalar(select(func.max(Issue.id)).where(Issue.project_id == project_id)) or 0
    conditions = [Issue.project_id == project_id, Issue.id <= ceiling]
    text = query.q.strip().lower()
    if text:
        conditions.append(or_(func.lower(Issue.title).contains(text, autoescape=True),
                              func.lower(Issue.description).contains(text, autoescape=True)))
    if query.status:
        conditions.append(Issue.status == query.status)
    if query.priority:
        conditions.append(Issue.priority == query.priority)
    if query.assignee_id is not None:
        conditions.append(Issue.assignee_id == query.assignee_id)
    if query.unassigned:
        conditions.append(Issue.assignee_id.is_(None))
    counts = session.execute(select(func.count(),
        func.count().filter(Issue.status == 'in_progress'),
        func.count().filter(Issue.status == 'done')).where(*conditions)).one()
    rows = session.scalars(issue_select(conditions, query.before_id, query.limit)).all()
    return dict(items=rows[:query.limit], total=counts[0], in_progress=counts[1], done=counts[2],
                through_id=ceiling, next_before_id=rows[query.limit-1].id if len(rows) > query.limit else None)


def issue_select(conditions, before_id, limit):
    query = select(Issue).where(*conditions)
    if before_id is not None:
        query = query.where(Issue.id < before_id)
    return query.order_by(Issue.id.desc()).limit(limit + 1)


def cursor_page(session, query, model, limit, before_id):
    """Bound a comment/activity query; all callers add their access scope first."""
    if before_id is not None:
        query = query.where(model.id < before_id)
    rows = session.scalars(query.order_by(model.id.desc()).limit(limit + 1)).all()
    return rows[:limit], rows[limit-1].id if len(rows) > limit else None
