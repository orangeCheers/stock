from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contracts import InstrumentType
from app.db.models import Instrument


class InstrumentRepository:
    def create(
        self,
        session: Session,
        *,
        code: str,
        name: str,
        instrument_type: InstrumentType,
    ) -> Instrument:
        instrument = Instrument(
            id=str(uuid4()),
            code=code,
            name=name,
            instrument_type=instrument_type.value,
        )
        session.add(instrument)
        session.flush()
        return instrument

    def get_by_code(self, session: Session, code: str) -> Instrument | None:
        return session.scalar(select(Instrument).where(Instrument.code == code))
