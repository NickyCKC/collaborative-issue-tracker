"""Transactional notification jobs and a durable local inbox."""
from alembic import op
import sqlalchemy as sa

revision = '006'
down_revision = '005'
branch_labels = depends_on = None


def upgrade():
    op.create_table('notification_jobs',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('workspace_id', sa.Integer, sa.ForeignKey('workspaces.id', ondelete='CASCADE'), nullable=False),
        sa.Column('project_id', sa.Integer, sa.ForeignKey('projects.id', ondelete='SET NULL'), nullable=True),
        sa.Column('issue_id', sa.Integer, sa.ForeignKey('issues.id', ondelete='SET NULL'), nullable=True),
        sa.Column('issue_number', sa.Integer, nullable=False),
        sa.Column('activity_id', sa.Integer, sa.ForeignKey('activities.id', ondelete='CASCADE'), nullable=False),
        sa.Column('recipient_id', sa.Integer, sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('kind', sa.String(20), nullable=False),
        sa.Column('state', sa.String(12), nullable=False, server_default='pending'),
        sa.Column('attempts', sa.Integer, nullable=False, server_default='0'),
        sa.Column('available_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('last_error', sa.String(200), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('delivered_at', sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint('activity_id', 'recipient_id', name='notification_event_recipient'),
        sa.CheckConstraint("state IN ('pending', 'delivered', 'failed', 'cancelled')", name='notification_job_state'),
        sa.CheckConstraint("kind IN ('assignment', 'comment')", name='notification_job_kind'),
        sa.CheckConstraint('attempts BETWEEN 0 AND 5', name='notification_attempts'))
    op.create_index('ix_notification_jobs_workspace_id', 'notification_jobs', ['workspace_id'])
    op.create_index('ix_notification_jobs_recipient_id', 'notification_jobs', ['recipient_id'])
    op.create_index('ix_notification_jobs_due', 'notification_jobs', ['state', 'available_at', 'id'])
    op.create_table('notifications',
        sa.Column('id', sa.Integer, primary_key=True),
        sa.Column('job_id', sa.Integer, sa.ForeignKey('notification_jobs.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('read_at', sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_table('notifications')
    op.drop_table('notification_jobs')
