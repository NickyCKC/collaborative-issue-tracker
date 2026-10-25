"""Owner-managed invitations and membership; tokens are shown only once."""
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, select

from backend.access import Identifier, find_membership
from backend.activity import record_activity
from backend.auth import Authenticated, Database, token_hash
from backend.models import Invitation, Issue, Membership, Project, User, Workspace
from backend.schemas import AcceptInvitation, InvitationCreated, InvitationInput, InvitationRead, RoleInput, WorkspaceRead

router = APIRouter(prefix='/api', tags=['Team'])


@router.get('/workspaces/{workspace_id}/invitations', response_model=list[InvitationRead])
def invitations(workspace_id: Identifier, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id, owner=True)
    return session.scalars(select(Invitation).where(Invitation.workspace_id == workspace_id,
        Invitation.accepted_at.is_(None), Invitation.revoked_at.is_(None),
        Invitation.expires_at > datetime.now(timezone.utc)).order_by(Invitation.id.desc())).all()


@router.post('/workspaces/{workspace_id}/invitations', response_model=InvitationCreated, status_code=201)
def invite(workspace_id: Identifier, body: InvitationInput, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id, owner=True, lock=True)
    target = session.scalar(select(User).where(User.username == body.username))
    if target and session.get(Membership, (workspace_id, target.id)):
        raise HTTPException(409, 'This account is already a workspace member.')
    pending = session.scalar(select(Invitation).where(Invitation.workspace_id == workspace_id,
        Invitation.username == body.username, Invitation.accepted_at.is_(None),
        Invitation.revoked_at.is_(None), Invitation.expires_at > datetime.now(timezone.utc)))
    if pending:
        raise HTTPException(409, 'An active invitation already exists. Revoke it before creating another.')
    token = secrets.token_urlsafe(32)
    item = Invitation(workspace_id=workspace_id, username=body.username, token_hash=token_hash(token),
                      expires_at=datetime.now(timezone.utc) + timedelta(hours=48))
    session.add(item)
    session.commit()
    return InvitationCreated(**InvitationRead.model_validate(item).model_dump(), token=token)


@router.delete('/workspaces/{workspace_id}/invitations/{invitation_id}', status_code=204)
def revoke_invitation(workspace_id: Identifier, invitation_id: Identifier, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id, owner=True, lock=True)
    item = session.get(Invitation, invitation_id)
    if item is None or item.workspace_id != workspace_id:
        raise HTTPException(404, 'Invitation not found.')
    item.revoked_at = datetime.now(timezone.utc)
    session.commit()
    return Response(status_code=204)


@router.post('/invitations/accept', response_model=WorkspaceRead)
def accept_invitation(body: AcceptInvitation, auth: Authenticated, session: Database):
    item = session.scalar(select(Invitation).where(Invitation.token_hash == token_hash(body.token)))
    if item is None:
        raise HTTPException(400, 'Invitation is invalid or expired.')
    # Match the workspace-first lock order used by all membership changes.
    workspace = session.scalar(select(Workspace).where(Workspace.id == item.workspace_id).with_for_update())
    session.refresh(item, with_for_update=True)
    if item.accepted_at or item.revoked_at or item.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(400, 'Invitation is invalid or expired.')
    user = session.get(User, auth.user_id)
    if user.username != item.username:
        raise HTTPException(403, 'Sign in with the username named in this invitation.')
    membership = session.get(Membership, (item.workspace_id, auth.user_id), populate_existing=True)
    if membership is None:
        membership = Membership(workspace_id=item.workspace_id, user_id=auth.user_id, role='member')
        session.add(membership)
    item.accepted_at = datetime.now(timezone.utc)
    session.commit()
    return WorkspaceRead(id=workspace.id, name=workspace.name, role=membership.role, version=workspace.version)


@router.put('/workspaces/{workspace_id}/members/{user_id}')
def change_role(workspace_id: Identifier, user_id: Identifier, body: RoleInput, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id, owner=True, lock=True)
    target = session.get(Membership, (workspace_id, user_id), populate_existing=True)
    if target is None:
        raise HTTPException(404, 'Member not found.')
    if target.role == 'owner' and body.role != 'owner':
        owners = session.scalar(select(func.count()).select_from(Membership).where(Membership.workspace_id == workspace_id, Membership.role == 'owner'))
        if owners <= 1:
            raise HTTPException(409, 'A workspace must retain at least one Owner.')
    target.role = body.role
    session.commit()
    return {'user_id': user_id, 'role': target.role}


@router.delete('/workspaces/{workspace_id}/members/{user_id}', status_code=204)
def remove_member(workspace_id: Identifier, user_id: Identifier, auth: Authenticated, session: Database):
    find_membership(session, workspace_id, auth.user_id, owner=True, lock=True)
    target = session.get(Membership, (workspace_id, user_id), populate_existing=True)
    if target is None:
        raise HTTPException(404, 'Member not found.')
    if target.role == 'owner':
        owners = session.scalar(select(func.count()).select_from(Membership).where(Membership.workspace_id == workspace_id, Membership.role == 'owner'))
        if owners <= 1:
            raise HTTPException(409, 'A workspace must retain at least one Owner.')
    username = session.get(User, user_id).username
    assigned = session.scalars(select(Issue).join(Project).where(Project.workspace_id == workspace_id, Issue.assignee_id == user_id)).all()
    for issue in assigned:
        issue.assignee_id = None
        record_activity(session, issue, auth.user_id, 'assignee_removed', {'assignee': {'before': username, 'after': None}})
    session.delete(target)
    session.commit()
    return Response(status_code=204)
