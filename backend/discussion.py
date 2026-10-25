"""Comments and read-only issue history, protected by workspace membership."""
from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import select

from backend.access import Identifier, find_issue, find_project
from backend.activity import read_activity, record_activity
from backend.concurrency import IfMatch, IdempotencyKey, check_version, start_creation, finish_creation
from backend.auth import Authenticated, Database
from backend.models import Comment, User
from backend.schemas import ActivityPage, CommentInput, CommentRead, CommentPage
from backend.search import Before, PageSize, cursor_page

router = APIRouter(prefix='/api/projects/{project_id}', tags=['Discussion'])


def comment_response(session, item):
    user = session.get(User, item.author_id) if item.author_id else None
    return dict(id=item.id, version=item.version, author_id=item.author_id, username=user.username if user else None,
                body=item.body, created_at=item.created_at, updated_at=item.updated_at)


@router.get('/activity', response_model=ActivityPage)
def project_activity(project_id: Identifier, auth: Authenticated, session: Database, limit: PageSize = 50, before_id: Before = None):
    find_project(session, project_id, auth.user_id)
    return read_activity(session, project_id=project_id, limit=limit, before_id=before_id)


@router.get('/issues/{issue_id}/activity', response_model=ActivityPage)
def issue_activity(project_id: Identifier, issue_id: Identifier, auth: Authenticated, session: Database, limit: PageSize = 50, before_id: Before = None):
    find_issue(session, project_id, issue_id, auth.user_id)
    return read_activity(session, project_id=project_id, issue_id=issue_id, limit=limit, before_id=before_id)


@router.get('/issues/{issue_id}/comments', response_model=CommentPage)
def comments(project_id: Identifier, issue_id: Identifier, auth: Authenticated, session: Database, limit: PageSize = 50, before_id: Before = None):
    find_issue(session, project_id, issue_id, auth.user_id)
    items, cursor = cursor_page(session, select(Comment).where(Comment.issue_id == issue_id), Comment, limit, before_id)
    return dict(items=[comment_response(session, item) for item in items], next_before_id=cursor)


@router.get('/issues/{issue_id}/comments/{comment_id}', response_model=CommentRead)
def comment(project_id: Identifier, issue_id: Identifier, comment_id: Identifier, auth: Authenticated, session: Database):
    find_issue(session, project_id, issue_id, auth.user_id)
    item = session.get(Comment, comment_id, populate_existing=True)
    if item is None or item.issue_id != issue_id:
        raise HTTPException(404, 'Comment not found in this issue.')
    return comment_response(session, item)


@router.post('/issues/{issue_id}/comments', response_model=CommentRead, status_code=201)
def add_comment(project_id: Identifier, issue_id: Identifier, body: CommentInput, auth: Authenticated, session: Database, idempotency_key: IdempotencyKey = None):
    issue = find_issue(session, project_id, issue_id, auth.user_id, lock=True)
    creation = start_creation(session, auth.user_id, idempotency_key, f'comment:{project_id}:{issue_id}', body)
    if creation.resource_id is not None:
        existing = session.get(Comment, creation.resource_id, populate_existing=True)
        if existing is None:
            raise HTTPException(410, 'The comment created by this request has been deleted.')
        return comment_response(session, existing)
    item = Comment(issue_id=issue_id, author_id=auth.user_id, body=body.body)
    session.add(item)
    session.flush()
    record_activity(session, issue, auth.user_id, 'comment_created', {'comment_id': item.id})
    finish_creation(session, creation, item.id)
    session.commit()
    return comment_response(session, item)


def own_comment(session, issue_id, comment_id, user_id):
    item = session.get(Comment, comment_id, populate_existing=True)
    if item is None or item.issue_id != issue_id:
        raise HTTPException(404, 'Comment not found in this issue.')
    if item.author_id != user_id:
        raise HTTPException(403, 'Only the comment author can change or delete it.')
    return item


@router.put('/issues/{issue_id}/comments/{comment_id}', response_model=CommentRead)
def edit_comment(project_id: Identifier, issue_id: Identifier, comment_id: Identifier, body: CommentInput, auth: Authenticated, session: Database, if_match: IfMatch = None):
    issue = find_issue(session, project_id, issue_id, auth.user_id, lock=True)
    item = own_comment(session, issue_id, comment_id, auth.user_id)
    check_version(if_match, item)
    if item.body != body.body:
        item.body = body.body
        record_activity(session, issue, auth.user_id, 'comment_updated', {'comment_id': item.id})
    session.commit()
    return comment_response(session, item)


@router.delete('/issues/{issue_id}/comments/{comment_id}', status_code=204)
def delete_comment(project_id: Identifier, issue_id: Identifier, comment_id: Identifier, auth: Authenticated, session: Database, if_match: IfMatch = None):
    issue = find_issue(session, project_id, issue_id, auth.user_id, lock=True)
    item = own_comment(session, issue_id, comment_id, auth.user_id)
    check_version(if_match, item)
    record_activity(session, issue, auth.user_id, 'comment_deleted', {'comment_id': item.id})
    session.delete(item)
    session.commit()
    return Response(status_code=204)
