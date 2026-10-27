"""PostgreSQL-backed local inbox worker. Run separately from the API."""
import argparse
import json
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.database import get_engine
from backend.models import Activity, Comment, Issue, Membership, Notification, NotificationJob, Workspace
from backend.monitoring import heartbeat

MAX_ATTEMPTS = 5


def deliver_inbox(session, job):
    if session.scalar(select(Notification.id).where(Notification.job_id == job.id)) is None:
        session.add(Notification(job_id=job.id))


def run_once(engine, deliver=deliver_inbox, now=None):
    now = now or datetime.now(timezone.utc)
    with Session(engine) as session, session.begin():
        # Consistent workspace -> job lock order avoids deadlocks with API writes.
        # SKIP LOCKED lets another worker handle a different workspace immediately.
        wid = session.scalar(select(Workspace.id).join(NotificationJob, NotificationJob.workspace_id == Workspace.id)
            .where(NotificationJob.state == 'pending', NotificationJob.available_at <= now)
            .order_by(NotificationJob.available_at, NotificationJob.id).limit(1)
            .with_for_update(of=Workspace, skip_locked=True))
        if wid is None:
            return False
        job = session.scalar(select(NotificationJob).where(NotificationJob.workspace_id == wid,
            NotificationJob.state == 'pending', NotificationJob.available_at <= now)
            .order_by(NotificationJob.available_at, NotificationJob.id).limit(1).with_for_update(skip_locked=True))
        if job is None:
            return False
        issue = session.get(Issue, job.issue_id) if job.issue_id else None
        membership = session.get(Membership, (wid, job.recipient_id))
        reason = None
        if membership is None:
            reason = 'Recipient no longer has workspace access.'
        elif issue is None or job.project_id is None:
            reason = 'The issue or project was deleted.'
        elif job.kind == 'assignment' and issue.assignee_id != job.recipient_id:
            reason = 'The issue is no longer assigned to this recipient.'
        elif job.kind == 'comment':
            activity = session.get(Activity, job.activity_id)
            if session.get(Comment, activity.details['comment_id']) is None:
                reason = 'The comment was deleted before delivery.'
        if reason:
            job.state, job.last_error = 'cancelled', reason
            return True
        job.attempts += 1
        try:
            with session.begin_nested():
                deliver(session, job)
                session.flush()
        except Exception as error:
            # Never retain provider/driver exception messages or user content.
            job.last_error = f'Delivery failed ({type(error).__name__}).'[:200]
            job.state = 'failed' if job.attempts >= MAX_ATTEMPTS else 'pending'
            job.available_at = now + timedelta(seconds=2 ** job.attempts)
        else:
            job.state, job.last_error, job.delivered_at = 'delivered', None, now
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='Process at most one eligible job and exit.')
    parser.add_argument('--drain', action='store_true', help='Process currently due jobs and exit; do not wait for retries.')
    parser.add_argument('--poll-seconds', type=float, default=1)
    args = parser.parse_args()
    if not 0.1 <= args.poll_seconds <= 60:
        parser.error('--poll-seconds must be between 0.1 and 60.')
    engine = get_engine()
    last_heartbeat = 0
    if not args.once and not args.drain:
        print(f'Notification worker started; polling every {args.poll_seconds:g} second(s). Press Ctrl+C to stop.', flush=True)
    try:
        while True:
            try:
                if not args.once and not args.drain and time.monotonic() - last_heartbeat >= 10:
                    heartbeat(engine)
                    last_heartbeat = time.monotonic()
                processed = run_once(engine)
            except SQLAlchemyError:
                if args.once or args.drain:
                    raise SystemExit('Worker database operation failed; no delivery was confirmed.') from None
                print('Worker database operation failed; retrying shortly.', flush=True)
                time.sleep(args.poll_seconds)
                continue
            if args.once:
                print(json.dumps({'processed': processed})); return
            if args.drain and not processed:
                return
            if not processed:
                time.sleep(args.poll_seconds)
    except KeyboardInterrupt:
        pass
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
