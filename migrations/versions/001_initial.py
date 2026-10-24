"""Development workspace, projects, and issues.

Schema is explicit so later model changes cannot alter this historical migration.
"""
from alembic import op
import sqlalchemy as sa

revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('workspaces', sa.Column('id', sa.Integer, primary_key=True), sa.Column('name', sa.String(80), nullable=False))
    op.execute("INSERT INTO workspaces (id, name) VALUES (1, 'Development workspace')")
    op.create_table(
        'projects',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('workspace_id', sa.Integer, sa.ForeignKey('workspaces.id'), nullable=False),
        sa.Column('name', sa.String(80), nullable=False),
        sa.Column('description', sa.Text, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('length(trim(name)) > 0', name='project_name_not_blank'),
    )
    op.create_index('ix_projects_workspace_id', 'projects', ['workspace_id'])
    op.create_table(
        'issues',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('project_id', sa.Integer, sa.ForeignKey('projects.id', ondelete='RESTRICT'), nullable=False),
        sa.Column('title', sa.String(160), nullable=False),
        sa.Column('description', sa.Text, nullable=False),
        sa.Column('status', sa.String(20), nullable=False),
        sa.Column('priority', sa.String(10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('length(trim(title)) > 0', name='issue_title_not_blank'),
        sa.CheckConstraint("status IN ('todo', 'in_progress', 'done')", name='issue_status'),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high')", name='issue_priority'),
    )
    op.create_index('ix_issues_project_id', 'issues', ['project_id'])


def downgrade():
    op.drop_table('issues')
    op.drop_table('projects')
    op.drop_table('workspaces')
