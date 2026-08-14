from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db.base import session_transaction
from app.db.models import Preference


class PreferenceRepository:
    def get(self, session: Session, key: str) -> Preference | None:
        return session.get(Preference, key)

    def put(self, session: Session, key: str, value: str) -> Preference:
        with session_transaction(session):
            preference = self.get(session, key)
            if preference is None:
                preference = Preference(key=key, value=value, updated_at=datetime.now(timezone.utc))
                session.add(preference)
            else:
                preference.value = value
                preference.updated_at = datetime.now(timezone.utc)
            session.flush()
            return preference
