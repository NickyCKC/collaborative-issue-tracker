"""Shared membership checks; workspace locks serialize membership-sensitive writes."""
from typing import Annotated

from fastapi import HTTPException, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Issue, Membership, Project, Workspace

Identifier = Annotated[int, Path(gt=0, le=2147483647)]


def find_membership(session: Session, workspace_id: int, user_id: int, owner: bool = False, lock: bool = False) -> Membership:
    if lock:
        session.scalar(select(Workspace).where(Workspace.id == workspace_id).with_for_update())
    membership = session.get(Membership, (workspace_id, user_id), populate_existing=True)
    if membership is None:
        raise HTTPException(404, 'Workspace not found.')
    if owner and membership.role != 'owner':
        raise HTTPException(403, 'Only workspace owners can perform this action.')
    return membership


def find_project(session: Session, project_id: int, user_id: int, owner: bool = False, lock: bool = False) -> Project:
    project = session.scalar(select(Project).join(Membership, Membership.workspace_id == Project.workspace_id)
                             .where(Project.id == project_id, Membership.user_id == user_id))
    if project is None:
        raise HTTPException(404, 'Project not found.')
    find_membership(session, project.workspace_id, user_id, owner, lock or owner)
    # A deletion or edit may have committed while this request waited for the lock.
    project = session.get(Project, project_id, populate_existing=True)
    if project is None:
        raise HTTPException(404, 'Project not found.')
    return project


def find_issue(session: Session, project_id: int, issue_id: int, user_id: int, lock: bool = False) -> Issue:
    find_project(session, project_id, user_id, lock=lock)
    issue = session.get(Issue, issue_id, populate_existing=True)
    if issue is None or issue.project_id != project_id:
        raise HTTPException(404, 'Issue not found in this project.')
    return issue
