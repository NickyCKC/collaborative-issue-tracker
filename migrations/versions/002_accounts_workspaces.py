"""Accounts, expiring sessions, and workspace membership; preserve existing data."""
from alembic import op
import sqlalchemy as sa

revision = '002'
down_revision = '001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'users', sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('username', sa.String(32), nullable=False, unique=True),
        sa.Column('password_hash', sa.Text, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        'login_sessions', sa.Column('token_hash', sa.String(64), primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('csrf_token', sa.String(64), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('ix_login_sessions_user_id', 'login_sessions', ['user_id'])
    op.create_index('ix_login_sessions_expires_at', 'login_sessions', ['expires_at'])
    op.create_table(
        'memberships',
        sa.Column('workspace_id', sa.Integer, sa.ForeignKey('workspaces.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('role', sa.String(10), nullable=False),
        sa.CheckConstraint("role IN ('owner', 'member')", name='membership_role'),
    )
    op.create_index('ix_memberships_user_id', 'memberships', ['user_id'])
    # Migration 001 seeded ID 1 explicitly; advance the sequence before creation.
    op.execute("SELECT setval(pg_get_serial_sequence('workspaces', 'id'), (SELECT COALESCE(MAX(id), 1) FROM workspaces))")


def downgrade():
    op.drop_table('memberships')
    op.drop_table('login_sessions')
    op.drop_table('users')
