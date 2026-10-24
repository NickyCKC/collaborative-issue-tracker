"""Trusted local operator tool; no public membership-management API exists yet."""
import argparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.database import get_engine
from backend.models import Membership, User, Workspace


def grant_access(session: Session, workspace_id: int, username: str, claim_legacy: bool = False) -> str:
    user = session.scalar(select(User).where(User.username == username.strip().lower()))
    workspace = session.scalar(select(Workspace).where(Workspace.id == workspace_id).with_for_update())
    if user is None or workspace is None:
        raise ValueError('The registered user or workspace does not exist.')
    members = session.scalars(select(Membership).where(Membership.workspace_id == workspace_id)).all()
    if claim_legacy:
        if workspace_id != 1 or members:
            raise ValueError('Only the unclaimed legacy workspace (ID 1) can be claimed.')
        role = 'owner'
    else:
        if not any(member.role == 'owner' for member in members):
            raise ValueError('An owner must exist before local demo members are added.')
        existing = next((member for member in members if member.user_id == user.id), None)
        if existing:
            return existing.role
        role = 'member'
    session.add(Membership(workspace_id=workspace_id, user_id=user.id, role=role))
    session.commit()
    return role


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workspace_id', type=int)
    parser.add_argument('username', help='An existing registered username')
    parser.add_argument('--claim-legacy', action='store_true', help='Explicitly assign the unclaimed milestone-3 workspace to this user')
    args = parser.parse_args()
    with Session(get_engine()) as session:
        try:
            role = grant_access(session, args.workspace_id, args.username, args.claim_legacy)
        except ValueError as error:
            parser.exit(1, f'{error}\n')
    print(f'Local membership ready: workspace {args.workspace_id}, role {role}. Refresh the app.')
