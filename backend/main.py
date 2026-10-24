"""Local API: explicit project and issue operations, no authentication yet."""
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Response
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from backend.database import get_session
from backend.models import Issue, Project, Workspace
from backend.schemas import IssueInput, IssueRead, ProjectInput, ProjectRead, WorkspaceRead

app = FastAPI(title='Issue Tracker', version='0.1.0', docs_url='/api/docs', openapi_url='/api/openapi.json')
app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', 'testserver'])
Database = Annotated[Session, Depends(get_session)]
Identifier = Annotated[int, Path(gt=0, le=2147483647)]


def find_project(session: Session, project_id: int) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, 'Project not found.')
    return project


def find_issue(session: Session, project_id: int, issue_id: int) -> Issue:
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


@app.get('/api/workspace', response_model=WorkspaceRead)
def workspace(session: Database):
    item = session.get(Workspace, 1)
    if item is None:
        raise HTTPException(503, 'Database needs migrations. Run alembic upgrade head.')
    return item


@app.get('/api/projects', response_model=list[ProjectRead])
def projects(session: Database):
    return session.scalars(select(Project).where(Project.workspace_id == 1).order_by(Project.id)).all()


@app.post('/api/projects', response_model=ProjectRead, status_code=201)
def create_project(body: ProjectInput, session: Database):
    project = Project(workspace_id=1, **body.model_dump())
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@app.get('/api/projects/{project_id}', response_model=ProjectRead)
def project(project_id: Identifier, session: Database):
    return find_project(session, project_id)


@app.put('/api/projects/{project_id}', response_model=ProjectRead)
def update_project(project_id: Identifier, body: ProjectInput, session: Database):
    project = find_project(session, project_id)
    project.name, project.description = body.name, body.description
    session.commit()
    session.refresh(project)
    return project


@app.delete('/api/projects/{project_id}', status_code=204)
def delete_project(project_id: Identifier, session: Database):
    session.delete(find_project(session, project_id))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, 'Delete the project\'s issues before deleting the project.') from None
    return Response(status_code=204)


@app.get('/api/projects/{project_id}/issues', response_model=list[IssueRead])
def issues(project_id: Identifier, session: Database):
    find_project(session, project_id)
    return session.scalars(select(Issue).where(Issue.project_id == project_id).order_by(Issue.id.desc())).all()


@app.post('/api/projects/{project_id}/issues', response_model=IssueRead, status_code=201)
def create_issue(project_id: Identifier, body: IssueInput, session: Database):
    find_project(session, project_id)
    issue = Issue(project_id=project_id, **body.model_dump())
    session.add(issue)
    session.commit()
    session.refresh(issue)
    return issue


@app.get('/api/projects/{project_id}/issues/{issue_id}', response_model=IssueRead)
def issue(project_id: Identifier, issue_id: Identifier, session: Database):
    return find_issue(session, project_id, issue_id)


@app.put('/api/projects/{project_id}/issues/{issue_id}', response_model=IssueRead)
def update_issue(project_id: Identifier, issue_id: Identifier, body: IssueInput, session: Database):
    issue = find_issue(session, project_id, issue_id)
    for field, value in body.model_dump().items():
        setattr(issue, field, value)
    session.commit()
    session.refresh(issue)
    return issue


@app.delete('/api/projects/{project_id}/issues/{issue_id}', status_code=204)
def delete_issue(project_id: Identifier, issue_id: Identifier, session: Database):
    session.delete(find_issue(session, project_id, issue_id))
    session.commit()
    return Response(status_code=204)
