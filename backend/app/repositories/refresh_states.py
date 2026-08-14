from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.contracts import Availability, ErrorCode
from app.db.base import session_transaction
from app.db.models import RefreshState


class RefreshStateRepository:
    def get(self, session: Session, instrument_id: str, source: str) -> RefreshState | None:
        return session.get(RefreshState, (instrument_id, source))

    def record_success(
        self, session: Session, instrument_id: str, source: str, succeeded_at: datetime
    ) -> RefreshState:
        with session_transaction(session):
            state = self.get(session, instrument_id, source)
            if state is None:
                state = RefreshState(
                    instrument_id=instrument_id,
                    source=source,
                    status=Availability.FRESH.value,
                )
                session.add(state)
            state.last_successful_at = succeeded_at
            state.last_attempt_at = succeeded_at
            state.status = Availability.FRESH.value
            state.error_code = None
            session.flush()
            return state

    def record_failure(
        self,
        session: Session,
        instrument_id: str,
        source: str,
        error_code: ErrorCode,
        attempted_at: datetime | None = None,
    ) -> RefreshState:
        with session_transaction(session):
            state = self.get(session, instrument_id, source)
            if state is None:
                state = RefreshState(
                    instrument_id=instrument_id,
                    source=source,
                    status=Availability.UNAVAILABLE.value,
                )
                session.add(state)
            state.last_attempt_at = attempted_at or datetime.now(timezone.utc)
            state.status = (
                Availability.STALE.value
                if state.last_successful_at is not None
                else Availability.UNAVAILABLE.value
            )
            state.error_code = error_code.value
            session.flush()
            return state
