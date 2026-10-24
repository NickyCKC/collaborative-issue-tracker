"""Local operator recovery only; passwords are read without echo, never as arguments."""
import argparse
from getpass import getpass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.auth import passwords
from backend.database import get_engine
from backend.models import LoginSession, User
from backend.schemas import Credentials


def reset_password(session: Session, username: str, password: str):
    credentials = Credentials(username=username, password=password)
    user = session.scalar(select(User).where(User.username == credentials.username))
    if user is None:
        raise ValueError('Registered username not found.')
    user.password_hash = passwords.hash(credentials.password)
    session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    session.commit()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('username')
    args = parser.parse_args()
    password = getpass('New password (12–128 characters): ')
    if password != getpass('Repeat new password: '):
        parser.exit(1, 'Passwords do not match. Nothing changed.\n')
    if not 12 <= len(password) <= 128:
        parser.exit(1, 'Password must contain 12–128 characters. Nothing changed.\n')
    with Session(get_engine()) as session:
        try:
            reset_password(session, args.username, password)
        except ValueError:
            parser.exit(1, 'Could not reset the account. Check the username and input rules.\n')
    print('Password reset. All existing sessions for this account are revoked.')
