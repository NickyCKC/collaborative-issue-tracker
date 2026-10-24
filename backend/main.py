"""Workspace-scoped API. Membership is checked before project/issue access."""
import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Path, Request, Response
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.auth import Authenticated, Database, router as auth_router
from backend.models import Issue, Membership, Project, User, Workspace
from backend.schemas import IssueInput, IssueRead, MemberRead, ProjectInput, ProjectRead, WorkspaceInput, WorkspaceRead

app = FastAPI(title='Issue Tracker', version='0.2.0', docs_url='/api/docs', openapi_url='/api/openapi.json')
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', 'testserver'])
app.include_router(auth_router)
Identifier = Annotated[int, Path(gt=0, le=2147483647)]
ALLOWED_ORIGINS = set(os.getenv('APP_ORIGINS', 'http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:8000,http://localhost:8000').split(','))


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    # Do not echo submitted passwords (or other raw inputs) in error responses.
    details = [{key: item[key] for key in ('loc', 'msg', 'type')} for item in error.errors()]
    return JSONResponse({'detail': details}, status_code=422)


@app.middleware('http')
async def protect_requests(request: Request, call_next):
    if request.url.path.startswith('/api/') and request.method not in {'GET', 'HEAD', 'OPTIONS'}:
        origin = request.headers.get('origin')
        if (origin is not None and origin not in ALLOWED_ORIGINS) or request.headers.get('sec-fetch-site') == 'cross-site':
            return JSONResponse({'detail': 'Request origin is not allowed.'}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


def find_membership(session: Session, workspace_id: int, user_id: int, owner: bool = False) -> Membership:
    membership = session.get(Membership, (workspace_id, user_id))
    if membership is None:
        raise HTTPException(404, 'Workspace not found.')
    if owner and membership.role != 'owner':
        raise HTTPException(403, 'Only workspace owners can perform this action.')
    return membership


def find_project(session: Session, project_id: int, user_id: int, owner: bool = False) -> Project:
    project = session.scalar(select(Project).join(Membership, Membership.workspace_id == Project.workspace_id)
                             .where(Project.id == project_id, Membership.user_id == user_id))
    if project is None:
        raise HTTPException(404, 'Project not found.')
    find_membership(session, project.workspace_id, user_id, owner)
    return project


def find_issue(session: Session, project_id: int, issue_id: int, user_id: int) -> Issue:
    find_project(session, project_id, user_id)
    issue = session.get(Issue, issue_id)
    if issue is None or issue.project_id != project_id:
        raise HTTPException(404, 'Issue not found in this project.')
    return issue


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
    return [WorkspaceRead(id=item.id, name=item.name, role=role) for item, role in rows]


@app.post('/api/workspaces', response_model=WorkspaceRead, status_code=201)
def create_workspace(body: WorkspaceInput, auth: Authenticated, session: Database):
    workspace = Workspace(name=body.name)
    session.add(workspace)
    session.flush()
    session.add(Membership(workspace_id=workspace.id, user_id=auth.user_id, role='owner'))
    session.commit()
    return WorkspaceRead(id=workspace.id, name=workspace.name, role='owner')


@app.get('/api/workspaces/{workspace_id}', response_model=WorkspaceRead)
def workspace(workspace_id: Identifier, auth: Authenticated, session: Database):
    membership = find_membership(session, workspace_id, auth.user_id)
    item = session.get(Workspace, workspace_id)
    return WorkspaceRead(id=item.id, name=item.name, role=membership.role)


@app.put('/api/workspaces/{workspace_id}', response_model=WorkspaceRead)
def update_workspace(workspace_id: Identifier, body: WorkspaceInput, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id, owner=True)
    item = session.get(Workspace, workspace_id)
    item.name = body.name
    session.commit()
    return WorkspaceRead(id=item.id, name=item.name, role='owner')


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
    find_membership(session, workspace_id, auth.user_id, owner=True)
    project = Project(workspace_id=workspace_id, **body.model_dump())
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@app.get('/api/projects/{project_id}', response_model=ProjectRead)
def project(project_id: Identifier, auth: Authenticated, session: Database):
    return find_project(session, project_id, auth.user_id)


@app.put('/api/projects/{project_id}', response_model=ProjectRead)
def update_project(project_id: Identifier, body: ProjectInput, auth: Authenticated, session: Database):
    project = find_project(session, project_id, auth.user_id, owner=True)
    project.name, project.description = body.name, body.description
    session.commit()
    session.refresh(project)
    return project


@app.delete('/api/projects/{project_id}', status_code=204)
def delete_project(project_id: Identifier, auth: Authenticated, session: Database):
    session.delete(find_project(session, project_id, auth.user_id, owner=True))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "Delete the project's issues before deleting the project.") from None
    return Response(status_code=204)


@app.get('/api/projects/{project_id}/issues', response_model=list[IssueRead])
def issues(project_id: Identifier, auth: Authenticated, session: Database):
    find_project(session, project_id, auth.user_id)
    return session.scalars(select(Issue).where(Issue.project_id == project_id).order_by(Issue.id.desc())).all()


@app.post('/api/projects/{project_id}/issues', response_model=IssueRead, status_code=201)
def create_issue(project_id: Identifier, body: IssueInput, auth: Authenticated, session: Database):
    find_project(session, project_id, auth.user_id)
    issue = Issue(project_id=project_id, **body.model_dump())
    session.add(issue)
    session.commit()
    session.refresh(issue)
    return issue


@app.get('/api/projects/{project_id}/issues/{issue_id}', response_model=IssueRead)
def issue(project_id: Identifier, issue_id: Identifier, auth: Authenticated, session: Database):
    return find_issue(session, project_id, issue_id, auth.user_id)


@app.put('/api/projects/{project_id}/issues/{issue_id}', response_model=IssueRead)
def update_issue(project_id: Identifier, issue_id: Identifier, body: IssueInput, auth: Authenticated, session: Database):
    issue = find_issue(session, project_id, issue_id, auth.user_id)
    for field, value in body.model_dump().items():
        setattr(issue, field, value)
    session.commit()
    session.refresh(issue)
    return issue


@app.delete('/api/projects/{project_id}/issues/{issue_id}', status_code=204)
def delete_issue(project_id: Identifier, issue_id: Identifier, auth: Authenticated, session: Database):
    session.delete(find_issue(session, project_id, issue_id, auth.user_id))
    session.commit()
    return Response(status_code=204)
