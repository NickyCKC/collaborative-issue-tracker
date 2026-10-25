"""Create jobs with issue changes; expose only currently authorized inbox/history."""
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, select

from backend.access import Identifier, find_membership
from backend.auth import Authenticated, Database
from backend.models import Activity, Membership, Notification, NotificationJob, User
from backend.search import Before, PageSize

router = APIRouter(prefix='/api', tags=['Notifications'])


def enqueue_notifications(session, issue, event):
    recipients = []
    kind = 'assignment'
    if event.action == 'issue_created' or (event.action == 'issue_updated' and 'assignee_id' in event.details):
        if issue.assignee_id is not None and issue.assignee_id != event.actor_id:
            recipients = [issue.assignee_id]
    elif event.action == 'comment_created':
        kind = 'comment'
        recipients = session.scalars(select(Membership.user_id).where(
            Membership.workspace_id == event.workspace_id, Membership.user_id != event.actor_id)).all()
    for recipient in recipients:
        session.add(NotificationJob(workspace_id=event.workspace_id, project_id=event.project_id,
            issue_id=issue.id, issue_number=issue.id, activity_id=event.id, recipient_id=recipient, kind=kind))


def inbox_scope(user_id):
    return select(Notification, NotificationJob, User.username).select_from(Notification).join(
        NotificationJob, NotificationJob.id == Notification.job_id).join(
        Membership, Membership.workspace_id == NotificationJob.workspace_id).join(
        Activity, Activity.id == NotificationJob.activity_id).outerjoin(User, User.id == Activity.actor_id).where(
        NotificationJob.recipient_id == user_id, Membership.user_id == user_id,
        NotificationJob.state == 'delivered')


@router.get('/notifications')
def inbox(auth: Authenticated, session: Database, limit: PageSize = 20, before_id: Before = None):
    query = inbox_scope(auth.user_id)
    if before_id is not None:
        query = query.where(Notification.id < before_id)
    rows = session.execute(query.order_by(Notification.id.desc()).limit(limit + 1)).all()
    return dict(items=[dict(id=item.id, workspace_id=job.workspace_id, project_id=job.project_id,
        issue_id=job.issue_id, issue_number=job.issue_number, kind=job.kind, actor_username=actor,
        created_at=item.created_at, read_at=item.read_at) for item, job, actor in rows[:limit]],
        next_before_id=rows[limit-1][0].id if len(rows) > limit else None)


@router.put('/notifications/{notification_id}/read', status_code=204)
def mark_read(notification_id: Identifier, auth: Authenticated, session: Database):
    row = session.execute(inbox_scope(auth.user_id).where(Notification.id == notification_id)).first()
    if row is None:
        raise HTTPException(404, 'Notification not found.')
    item = row[0]
    if item.read_at is None:
        item.read_at = datetime.now(timezone.utc)
    session.commit()
    return Response(status_code=204)


@router.get('/workspaces/{workspace_id}/notification-jobs')
def delivery_jobs(workspace_id: Identifier, auth: Authenticated, session: Database,
    limit: PageSize = 20, before_id: Before = None,
    state: Literal['pending', 'delivered', 'failed', 'cancelled'] | None = None):
    find_membership(session, workspace_id, auth.user_id, owner=True)
    query = select(NotificationJob, User.username).join(User, User.id == NotificationJob.recipient_id).where(NotificationJob.workspace_id == workspace_id)
    if state:
        query = query.where(NotificationJob.state == state)
    if before_id is not None:
        query = query.where(NotificationJob.id < before_id)
    rows = session.execute(query.order_by(NotificationJob.id.desc()).limit(limit + 1)).all()
    counts = {name: 0 for name in ['pending', 'delivered', 'failed', 'cancelled']}
    counts.update(dict(session.execute(select(NotificationJob.state, func.count()).where(
        NotificationJob.workspace_id == workspace_id).group_by(NotificationJob.state)).all()))
    return dict(items=[dict(id=job.id, recipient=username, issue_number=job.issue_number,
        kind=job.kind, state=job.state, attempts=job.attempts, available_at=job.available_at,
        last_error=job.last_error, created_at=job.created_at, delivered_at=job.delivered_at)
        for job, username in rows[:limit]], counts=counts,
        next_before_id=rows[limit-1][0].id if len(rows) > limit else None)


@router.post('/workspaces/{workspace_id}/notification-jobs/{job_id}/retry')
def retry_delivery(workspace_id: Identifier, job_id: Identifier, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id, owner=True, lock=True)
    job = session.scalar(select(NotificationJob).where(NotificationJob.id == job_id,
        NotificationJob.workspace_id == workspace_id).with_for_update())
    if job is None:
        raise HTTPException(404, 'Delivery job not found.')
    if job.state != 'failed':
        raise HTTPException(409, 'Only failed jobs can be manually retried.')
    job.state, job.attempts, job.last_error = 'pending', 0, None
    job.available_at = datetime.now(timezone.utc)
    session.commit()
    return {'status': 'pending'}
