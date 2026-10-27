"""Recovery digests, shared auth limits and worker liveness."""
from alembic import op
import sqlalchemy as sa

revision = '007'
down_revision = '006'
branch_labels = depends_on = None


def upgrade():
    op.add_column('users', sa.Column('recovery_hash', sa.String(64), nullable=True))
    op.create_table('auth_attempts',
        sa.Column('scope', sa.String(30), primary_key=True),
        sa.Column('identity_hash', sa.String(64), primary_key=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('attempts', sa.Integer, nullable=False))
    op.create_index('ix_auth_attempts_started_at', 'auth_attempts', ['started_at'])
    op.create_table('service_heartbeats',
        sa.Column('name', sa.String(32), primary_key=True),
        sa.Column('last_seen', sa.DateTime(timezone=True), nullable=False))


def downgrade():
    op.drop_table('service_heartbeats')
    op.drop_table('auth_attempts')
    op.drop_column('users', 'recovery_hash')
