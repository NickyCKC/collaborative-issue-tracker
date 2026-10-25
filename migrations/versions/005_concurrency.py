"""Version preconditions and durable creation keys."""
from alembic import op
import sqlalchemy as sa

revision = '005'
down_revision = '004'
branch_labels = depends_on = None


def upgrade():
    for table in ['workspaces', 'projects', 'issues', 'comments']:
        op.add_column(table, sa.Column('version', sa.Integer, nullable=False, server_default='1'))
    op.create_table('creation_requests',
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('key_hash', sa.String(64), primary_key=True),
        sa.Column('scope', sa.String(100), nullable=False),
        sa.Column('payload_hash', sa.String(64), nullable=False),
        sa.Column('resource_id', sa.Integer, nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False))
    op.create_index('ix_creation_requests_expires_at', 'creation_requests', ['expires_at'])


def downgrade():
    op.drop_table('creation_requests')
    for table in ['comments', 'issues', 'projects', 'workspaces']:
        op.drop_column(table, 'version')
