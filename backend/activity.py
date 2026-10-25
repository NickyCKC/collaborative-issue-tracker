"""Append events to the caller's transaction; never commit separately."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Activity, Issue, Project, User
from backend.notifications import enqueue_notifications


def record_activity(session: Session, issue: Issue, actor_id: int, action: str, details: dict):
    session.flush()
    project = session.get(Project, issue.project_id)
    event = Activity(workspace_id=project.workspace_id, project_id=project.id,
                         issue_id=issue.id, issue_number=issue.id, actor_id=actor_id,
                         action=action, details=details)
    session.add(event)
    session.flush()
    enqueue_notifications(session, issue, event)


def read_activity(session: Session, *, project_id: int, issue_id: int | None = None, limit=50, before_id=None):
    query = select(Activity, User.username).outerjoin(User, User.id == Activity.actor_id).where(Activity.project_id == project_id)
    if issue_id is not None:
        query = query.where(Activity.issue_id == issue_id)
    if before_id is not None:
        query = query.where(Activity.id < before_id)
    rows = session.execute(query.order_by(Activity.id.desc()).limit(limit + 1)).all()
    items = [dict(id=item.id, issue_number=item.issue_number, actor_id=item.actor_id, username=username,
                 action=item.action, details=item.details, created_at=item.created_at)
             for item, username in rows[:limit]]
    return dict(items=items, next_before_id=rows[limit-1][0].id if len(rows) > limit else None)
