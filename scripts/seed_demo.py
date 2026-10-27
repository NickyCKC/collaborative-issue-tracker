"""Create a fictional demo without replacing or claiming existing accounts."""
import argparse
import os
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.auth import passwords
from backend.activity import record_activity
from backend.database import get_engine
from backend.models import Comment, Issue, Membership, Project, User, Workspace

TITLES = [
    'Handle expired checkout links', 'Improve empty search results', 'Support keyboard navigation',
    'Show clear validation messages', 'Remember the selected project', 'Review invitation expiry',
    'Explain notification delivery states', 'Prevent duplicate form submissions',
    'Add search examples', 'Improve narrow screen spacing', 'Verify member removal',
    'Document recovery steps', 'Review loading indicators', 'Check date formatting',
    'Add a release checklist', 'Review project descriptions', 'Test status changes',
    'Improve issue assignment', 'Check comment editing', 'Review retry messages',
    'Document API versions', 'Verify cursor navigation', 'Add a backup checklist', 'Review access boundaries',
]


def seed(engine, password, prefix='demo'):
    if not re.fullmatch(r'[a-z][a-z0-9_]{2,12}', prefix) or not 12 <= len(password) <= 128:
        raise ValueError('Use a 3-13 character lowercase prefix and a 12-128 character password.')
    names = [prefix + '_owner', prefix + '_member']
    with Session(engine) as session, session.begin():
        if session.scalar(select(User.id).where(User.username.in_(names))) is not None:
            raise ValueError('A demo username already exists. Choose a different prefix; existing accounts are never changed.')
        owner, member = [User(username=name, password_hash=passwords.hash(password)) for name in names]
        workspace = Workspace(name='Demo: Atlas Studio')
        session.add_all([owner, member, workspace]); session.flush()
        session.add_all([Membership(workspace_id=workspace.id, user_id=owner.id, role='owner'),
                         Membership(workspace_id=workspace.id, user_id=member.id, role='member')])
        projects = [Project(workspace_id=workspace.id, name=name, description='Fictional work for demonstrating team workflows.')
                    for name in ['Customer portal', 'Mobile checkout', 'Platform operations']]
        session.add_all(projects); session.flush()
        issues = []
        for index, title in enumerate(TITLES + ['Review mobile labels', 'Test mobile checkout', 'Clarify order confirmation',
            'Review touch targets', 'Check database readiness', 'Rehearse worker recovery', 'Review release notes']):
            project = projects[0 if index < 24 else 1 if index < 28 else 2]
            issue = Issue(project_id=project.id, title=title, description='Fictional example. Discuss scope, implement the change, and verify the result.',
                status=['todo', 'in_progress', 'done'][index % 3], priority=['high', 'medium', 'low'][index % 3],
                assignee_id=[member.id, owner.id, None][index % 3])
            session.add(issue); session.flush()
            record_activity(session, issue, owner.id, 'issue_created', {'title': title})
            issues.append(issue)
        note = Comment(issue_id=issues[0].id, author_id=member.id, body='Fictional review note: confirm the expected behavior before release.')
        session.add(note); session.flush()
        record_activity(session, issues[0], member.id, 'comment_created', {'comment_id': note.id})
        return dict(workspace_id=workspace.id, project_id=projects[0].id, issue_id=issues[0].id,
                    owner_id=owner.id, member_id=member.id, owner_username=names[0], member_username=names[1], issues=len(issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', default='demo')
    args = parser.parse_args()
    password = os.getenv('DEMO_PASSWORD', '')
    if not password:
        raise SystemExit('Set DEMO_PASSWORD first. It is never printed or saved by this script.')
    try:
        result = seed(get_engine(), password, args.prefix)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(f"Created fictional demo: 3 projects, {result['issues']} issues, Owner and Member accounts. Password was not printed.")


if __name__ == '__main__':
    main()
