"""Workspace-scoped API. Membership is checked before project/issue access."""
import os
import json
import logging
import time
import uuid
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm.exc import StaleDataError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.staticfiles import StaticFiles
from backend.settings import settings
from backend.request_limit import RequestLimitMiddleware
from backend.monitoring import router as health_router
from backend.database import ROOT

from backend.access import Identifier, find_membership, find_project, find_issue
from backend.activity import record_activity
from backend.concurrency import IfMatch, IdempotencyKey, check_version, start_creation, finish_creation
from backend.teams import router as team_router
from backend.discussion import router as discussion_router
from backend.auth import Authenticated, Database, router as auth_router
from backend.models import Issue, Membership, Project, User, Workspace
from backend.schemas import IssueInput, IssueRead, IssuePage, MemberRead, ProjectInput, ProjectRead, WorkspaceInput, WorkspaceRead
from backend.search import Search, issue_page
from backend.notifications import router as notification_router

app = FastAPI(title='Issue Tracker', version='0.5.0', docs_url=None if settings.production else '/api/docs', openapi_url=None if settings.production else '/api/openapi.json')
app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))
app.include_router(auth_router)
app.include_router(team_router)
app.include_router(discussion_router)
app.include_router(notification_router)
app.include_router(health_router)
app.add_middleware(RequestLimitMiddleware)
ALLOWED_ORIGINS = {settings.origin} if settings.production else set(os.getenv('APP_ORIGINS', 'http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000').split(','))
request_log = logging.getLogger('tracker.requests')
if settings.production and not request_log.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(message)s'))
    request_log.addHandler(handler)
    request_log.setLevel(logging.INFO)
    request_log.propagate = False


@app.exception_handler(StaleDataError)
async def stale_write(request: Request, error: StaleDataError):
    return JSONResponse({'detail': 'This record changed. Reload the latest version before trying again.'}, status_code=412)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    # Do not echo submitted passwords (or other raw inputs) in error responses.
    details = [{key: item[key] for key in ('loc', 'msg', 'type')} for item in error.errors()]
    return JSONResponse({'detail': details}, status_code=422)


@app.middleware('http')
async def protect_requests(request: Request, call_next):
    started, request_id = time.perf_counter(), uuid.uuid4().hex
    origin = request.headers.get('origin')
    write = request.method not in {'GET', 'HEAD', 'OPTIONS'}
    if request.url.path.startswith('/api/') and write and ((origin is not None and origin not in ALLOWED_ORIGINS) or request.headers.get('sec-fetch-site') == 'cross-site'):
        response = JSONResponse({'detail': 'Request origin is not allowed.'}, status_code=403)
    else:
        try:
            response = await call_next(request)
        except Exception:
            if not settings.production:
                raise
            response = JSONResponse({'detail': 'Request failed. Try again or contact the operator with the request ID.'}, status_code=500)
    response.headers['X-Request-ID'] = request_id
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    elif request.url.path.startswith('/assets/'):
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    else:
        response.headers['Cache-Control'] = 'no-cache'
    if settings.production:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
        request_log.info(json.dumps(dict(request_id=request_id, method=request.method,
            route=getattr(request.scope.get('route'), 'path', '/unmatched'), status=response.status_code,
            duration_ms=round((time.perf_counter()-started)*1000, 2))))
    return response


@app.get('/api/health')
def health(session: Database):
    try:
        session.execute(text('SELECT 1'))
    except OperationalError:
        raise HTTPException(503, 'Database unavailable.') from None
    return {'status': 'ok', 'database': 'postgresql'}


@app.get('/api/workspaces', response_model=list[WorkspaceRead])
def workspaces(auth: Authenticated, session: Database):
    rows = session.execute(select(Workspace, Membership.role).join(Membership).where(Membership.user_id == auth.user_id).order_by(Workspace.id))
    return [WorkspaceRead(id=item.id, name=item.name, role=role, version=item.version) for item, role in rows]


@app.post('/api/workspaces', response_model=WorkspaceRead, status_code=201)
def create_workspace(body: WorkspaceInput, auth: Authenticated, session: Database):
    workspace = Workspace(name=body.name)
    session.add(workspace)
    session.flush()
    session.add(Membership(workspace_id=workspace.id, user_id=auth.user_id, role='owner'))
    session.commit()
    return WorkspaceRead(id=workspace.id, name=workspace.name, role='owner', version=workspace.version)


@app.get('/api/workspaces/{workspace_id}', response_model=WorkspaceRead)
def workspace(workspace_id: Identifier, auth: Authenticated, session: Database):
    membership = find_membership(session, workspace_id, auth.user_id)
    item = session.get(Workspace, workspace_id)
    return WorkspaceRead(id=item.id, name=item.name, role=membership.role, version=item.version)


@app.put('/api/workspaces/{workspace_id}', response_model=WorkspaceRead)
def update_workspace(workspace_id: Identifier, body: WorkspaceInput, auth: Authenticated, session: Database, if_match: IfMatch = None):
    find_membership(session, workspace_id, auth.user_id, owner=True, lock=True)
    item = session.get(Workspace, workspace_id)
    check_version(if_match, item)
    item.name = body.name
    session.commit()
    return WorkspaceRead(id=item.id, name=item.name, role='owner', version=item.version)


@app.get('/api/workspaces/{workspace_id}/members', response_model=list[MemberRead])
def members(workspace_id: Identifier, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id)
    rows = session.execute(select(User.id, User.username, Membership.role).join(Membership).where(Membership.workspace_id == workspace_id).order_by(User.username))
    return [MemberRead(user_id=user_id, username=username, role=role) for user_id, username, role in rows]


@app.get('/api/workspaces/{workspace_id}/projects', response_model=list[ProjectRead])
def projects(workspace_id: Identifier, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id)
    return session.scalars(select(Project).where(Project.workspace_id == workspace_id).order_by(Project.id)).all()


@app.post('/api/workspaces/{workspace_id}/projects', response_model=ProjectRead, status_code=201)
def create_project(workspace_id: Identifier, body: ProjectInput, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id, owner=True, lock=True)
    project = Project(workspace_id=workspace_id, **body.model_dump())
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@app.get('/api/projects/{project_id}', response_model=ProjectRead)
def project(project_id: Identifier, auth: Authenticated, session: Database):
    return find_project(session, project_id, auth.user_id)


@app.put('/api/projects/{project_id}', response_model=ProjectRead)
def update_project(project_id: Identifier, body: ProjectInput, auth: Authenticated, session: Database, if_match: IfMatch = None):
    project = find_project(session, project_id, auth.user_id, owner=True)
    check_version(if_match, project)
    project.name, project.description = body.name, body.description
    session.commit()
    session.refresh(project)
    return project


@app.delete('/api/projects/{project_id}', status_code=204)
def delete_project(project_id: Identifier, auth: Authenticated, session: Database, if_match: IfMatch = None):
    project = find_project(session, project_id, auth.user_id, owner=True)
    check_version(if_match, project)
    session.delete(project)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Delete the project's issues before deleting the project.") from None
    return Response(status_code=204)


@app.get('/api/projects/{project_id}/issues', response_model=IssuePage)
def issues(project_id: Identifier, query: Search, auth: Authenticated, session: Database):
    find_project(session, project_id, auth.user_id)
    return issue_page(session, project_id, query)


@app.post('/api/projects/{project_id}/issues', response_model=IssueRead, status_code=201)
def create_issue(project_id: Identifier, body: IssueInput, auth: Authenticated, session: Database, idempotency_key: IdempotencyKey = None):
    project = find_project(session, project_id, auth.user_id, lock=True)
    creation = start_creation(session, auth.user_id, idempotency_key, f'issue:{project_id}', body)
    if creation.resource_id is not None:
        existing = session.get(Issue, creation.resource_id, populate_existing=True)
        if existing is None:
            raise HTTPException(410, 'The record created by this request has been deleted.')
        return existing
    validate_assignee(session, project.workspace_id, body.assignee_id)
    issue = Issue(project_id=project_id, **body.model_dump())
    session.add(issue)
    record_activity(session, issue, auth.user_id, 'issue_created', {'title': issue.title})
    finish_creation(session, creation, issue.id)
    session.commit()
    session.refresh(issue)
    return issue


@app.get('/api/projects/{project_id}/issues/{issue_id}', response_model=IssueRead)
def issue(project_id: Identifier, issue_id: Identifier, auth: Authenticated, session: Database):
    return find_issue(session, project_id, issue_id, auth.user_id)


@app.put('/api/projects/{project_id}/issues/{issue_id}', response_model=IssueRead)
def update_issue(project_id: Identifier, issue_id: Identifier, body: IssueInput, auth: Authenticated, session: Database, if_match: IfMatch = None):
    issue = find_issue(session, project_id, issue_id, auth.user_id, lock=True)
    check_version(if_match, issue)
    project = session.get(Project, project_id)
    validate_assignee(session, project.workspace_id, body.assignee_id)
    changes = {}
    for field, value in body.model_dump().items():
        previous = getattr(issue, field)
        if previous != value:
            changes[field] = {'before': previous, 'after': value}
            setattr(issue, field, value)
    if changes:
        record_activity(session, issue, auth.user_id, 'issue_updated', changes)
    session.commit()
    session.refresh(issue)
    return issue


@app.delete('/api/projects/{project_id}/issues/{issue_id}', status_code=204)
def delete_issue(project_id: Identifier, issue_id: Identifier, auth: Authenticated, session: Database, if_match: IfMatch = None):
    issue = find_issue(session, project_id, issue_id, auth.user_id, lock=True)
    check_version(if_match, issue)
    record_activity(session, issue, auth.user_id, 'issue_deleted', {'title': issue.title})
    session.delete(issue)
    session.commit()
    return Response(status_code=204)


def validate_assignee(session, workspace_id, user_id):
    if user_id is not None and session.get(Membership, (workspace_id, user_id), populate_existing=True) is None:
        raise HTTPException(422, 'Assignee must be a current member of this workspace.')


# In a release, FastAPI serves the compiled UI from the same HTTPS origin.
# Local Vite development continues to use its existing /api proxy.
if (ROOT / 'frontend' / 'dist').is_dir():
    app.mount('/', StaticFiles(directory=ROOT / 'frontend' / 'dist', html=True), name='frontend')
