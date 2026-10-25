"""Invitations, issue assignment, comments, and retained issue history."""
from alembic import op
import sqlalchemy as sa

revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('issues', sa.Column('assignee_id', sa.Integer, nullable=True))
    op.create_foreign_key('fk_issues_assignee', 'issues', 'users', ['assignee_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_issues_assignee_id', 'issues', ['assignee_id'])
    op.create_table('invitations',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('workspace_id', sa.Integer, sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
        sa.Column('username', sa.String(32), nullable=False),
        sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index('ix_invitations_workspace_id', 'invitations', ['workspace_id'])
    op.create_table('comments',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('issue_id', sa.Integer, sa.ForeignKey('issues.id', ondelete='CASCADE'), nullable=False),
        sa.Column('author_id', sa.Integer, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('body', sa.Text, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('length(trim(body)) > 0', name='comment_not_blank'))
    op.create_index('ix_comments_issue_id', 'comments', ['issue_id'])
    op.create_table('activities',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('workspace_id', sa.Integer, sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
        sa.Column('project_id', sa.Integer, sa.ForeignKey('projects.id', ondelete='SET NULL'), nullable=True),
        sa.Column('issue_id', sa.Integer, sa.ForeignKey('issues.id', ondelete='SET NULL'), nullable=True),
        sa.Column('issue_number', sa.Integer, nullable=False),
        sa.Column('actor_id', sa.Integer, sa.ForeignKey('users.id', ondelete='SET NULL'), nullable=True),
        sa.Column('action', sa.String(40), nullable=False),
        sa.Column('details', sa.JSON, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    for field in ['workspace_id', 'project_id', 'issue_id']:
        op.create_index('ix_activities_' + field, 'activities', [field])
    op.execute("""INSERT INTO activities (workspace_id, project_id, issue_id, issue_number, actor_id, action, details)
        SELECT p.workspace_id, i.project_id, i.id, i.id, NULL, 'issue_imported',
        '{"note":"Existing issue; earlier changes were not recorded."}'::json
        FROM issues i JOIN projects p ON p.id=i.project_id""")


def downgrade():
    op.drop_table('activities')
    op.drop_table('comments')
    op.drop_table('invitations')
    op.drop_index('ix_issues_assignee_id', 'issues')
    op.drop_constraint('fk_issues_assignee', 'issues', type_='foreignkey')
    op.drop_column('issues', 'assignee_id')
