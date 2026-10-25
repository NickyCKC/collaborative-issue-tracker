"""Index project-scoped issue ID pages without changing existing data."""
from alembic import op

revision = '004'
down_revision = '003'
branch_labels = depends_on = None


def upgrade():
    op.create_index('ix_issues_project_id_id', 'issues', ['project_id', 'id'])


def downgrade():
    op.drop_index('ix_issues_project_id_id', 'issues')
