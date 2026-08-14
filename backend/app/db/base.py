from contextlib import contextmanager
from collections.abc import Iterator

from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    pass


@contextmanager
def session_transaction(session: Session) -> Iterator[None]:
    transaction = session.begin_nested() if session.in_transaction() else session.begin()
    with transaction:
        yield
