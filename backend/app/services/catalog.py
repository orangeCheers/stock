from sqlalchemy.orm import Session

from app.contracts import InstrumentDto
from app.providers.base import MarketDataProvider
from app.repositories.instruments import InstrumentRepository


class InstrumentCatalogService:
    def __init__(self, session: Session, provider: MarketDataProvider, instruments: InstrumentRepository) -> None:
        self._session, self._provider, self._instruments = session, provider, instruments

    def search(self, query: str) -> list[InstrumentDto]:
        normalized = query.strip().lower()
        rows = self._instruments.search(self._session, normalized)
        if not rows:
            for item in self._provider.search(normalized):
                existing = self._instruments.get_by_code(self._session, item.code)
                if existing is None:
                    self._instruments.create(self._session, code=item.code, name=item.name, instrument_type=item.type, pinyin_key=item.pinyin_key)
                else:
                    self._instruments.update_catalog_entry(self._session, existing, name=item.name, instrument_type=item.type, pinyin_key=item.pinyin_key)
            self._session.commit()
            rows = self._instruments.search(self._session, normalized)
        return [InstrumentDto(code=row.code, name=row.name, type=row.instrument_type) for row in rows]
