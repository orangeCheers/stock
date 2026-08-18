from uuid import uuid4

from sqlalchemy import or_, select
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
        pinyin_key: str | None = None,
    ) -> Instrument:
        instrument = Instrument(
            id=str(uuid4()),
            code=code,
            name=name,
            instrument_type=instrument_type.value,
            pinyin_key=pinyin_key,
        )
        session.add(instrument)
        session.flush()
        return instrument

    def get_by_code(self, session: Session, code: str) -> Instrument | None:
        return session.scalar(select(Instrument).where(Instrument.code == code))

    def get_by_id(self, session: Session, instrument_id: str) -> Instrument | None:
        return session.get(Instrument, instrument_id)

    def update_catalog_entry(
        self, session: Session, instrument: Instrument, *, name: str, instrument_type: InstrumentType, pinyin_key: str | None
    ) -> Instrument:
        instrument.name = name
        instrument.instrument_type = instrument_type.value
        if pinyin_key:
            instrument.pinyin_key = pinyin_key
        session.flush()
        return instrument

    def search(self, session: Session, query: str) -> list[Instrument]:
        pattern = f"%{query.lower()}%"
        return list(session.scalars(select(Instrument).where(or_(Instrument.code.ilike(pattern), Instrument.name.ilike(pattern), Instrument.pinyin_key.ilike(pattern))).order_by(Instrument.code)))
