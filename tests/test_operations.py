import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.models import Issue, User
from scripts.backup import restore
from scripts.check_support import fingerprints, scratch_database
from scripts.seed_demo import seed


def test_demo_is_repeatable_on_fresh_data_and_never_overwrites_accounts(engine):
    with scratch_database('clean') as url:
        demo_engine = create_engine(url)
        try:
            result = seed(demo_engine, 'test-demo-password')
            assert result['issues'] == 31
            with Session(demo_engine) as session:
                assert len(session.scalars(select(Issue).where(Issue.project_id == result['project_id'])).all()) == 24
                user = session.get(User, result['owner_id'])
                assert user.password_hash != 'test-demo-password'
            before = fingerprints(demo_engine)
            with pytest.raises(ValueError, match='already exists'):
                seed(demo_engine, 'another-test-password')
            assert fingerprints(demo_engine) == before
        finally:
            demo_engine.dispose()


def test_restore_refuses_application_and_nonempty_targets(engine):
    with pytest.raises(ValueError, match='dedicated database'):
        restore('postgresql+psycopg://localhost/issue_tracker', 'unused.dump')
    with scratch_database('restore') as url:
        occupied = create_engine(url)
        try:
            before = fingerprints(occupied)
            with pytest.raises(ValueError, match='empty'):
                restore(url, 'unused.dump')
            assert fingerprints(occupied) == before
        finally:
            occupied.dispose()
