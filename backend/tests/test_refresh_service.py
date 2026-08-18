from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.contracts import Availability, ErrorCode, InstrumentType, Metric
from app.db.base import Base
from app.providers.base import (
    NormalizedObservation,
    ProviderFailure,
    ProviderFetchResult,
    ProviderInstrument,
    ProviderSourceMeta,
)
from app.repositories.instruments import InstrumentRepository
from app.repositories.observations import ObservationRepository
from app.repositories.refresh_states import RefreshStateRepository
from app.services.refresh import RefreshService
from app.services.catalog import InstrumentCatalogService


class ControlledProvider:
    name = "fixture"

    def __init__(self, failure: ErrorCode | None = None) -> None:
        self.failure = failure

    def fetch(self, instrument: ProviderInstrument) -> ProviderFetchResult:
        if self.failure:
            raise ProviderFailure(self.failure)
        return ProviderFetchResult(
            observations=[NormalizedObservation(Metric.PE, date(2024, 1, 2), 12.5, "daily")],
            source_meta=ProviderSourceMeta("fixture", "fetch"),
            raw_payload='[{"date":"2024-01-02","pe":12.5}]',
            fetched_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
        )


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    database_session = sessionmaker(bind=engine)()
    try:
        yield database_session
    finally:
        database_session.close()
        engine.dispose()


def make_service(session: Session, provider: ControlledProvider) -> tuple[RefreshService, str]:
    instrument = InstrumentRepository().create(
        session, code="000300", name="CSI 300", instrument_type=InstrumentType.INDEX
    )
    session.commit()
    return (
        RefreshService(
            session=session,
            provider=provider,
            instruments=InstrumentRepository(),
            observations=ObservationRepository(),
            states=RefreshStateRepository(),
        ),
        instrument.id,
    )


def test_successful_refresh_writes_cache_and_returns_fresh(session: Session) -> None:
    service, instrument_id = make_service(session, ControlledProvider())

    outcome = service.refresh(instrument_id, force=True)

    assert outcome.availability is Availability.FRESH
    assert outcome.last_successful_at == datetime(2024, 1, 2, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("has_cache", "expected"),
    [(True, Availability.STALE), (False, Availability.UNAVAILABLE)],
)
def test_failed_refresh_preserves_cache_availability(
    session: Session, has_cache: bool, expected: Availability
) -> None:
    service, instrument_id = make_service(session, ControlledProvider())
    if has_cache:
        assert service.refresh(instrument_id, force=True).availability is Availability.FRESH
    service.provider = ControlledProvider(ErrorCode.SOURCE_UNAVAILABLE)

    outcome = service.refresh(instrument_id, force=True)

    assert outcome.availability is expected
    assert outcome.reason is ErrorCode.SOURCE_UNAVAILABLE


def test_catalog_fetches_provider_and_matches_pinyin(session: Session) -> None:
    provider = ControlledProvider()
    provider.search = lambda query: [
        ProviderInstrument("510300", "沪深300ETF", InstrumentType.ETF, pinyin_key="hushen300etf")
    ]
    catalog = InstrumentCatalogService(session, provider, InstrumentRepository())

    results = catalog.search("hushen")

    assert [(item.code, item.name, item.type) for item in results] == [
        ("510300", "沪深300ETF", InstrumentType.ETF)
    ]


def test_catalog_backfills_pinyin_for_existing_instrument(session: Session) -> None:
    InstrumentRepository().create(
        session, code="510300", name="沪深300ETF", instrument_type=InstrumentType.ETF
    )
    session.commit()
    provider = ControlledProvider()
    provider.search = lambda query: [
        ProviderInstrument("510300", "沪深300ETF", InstrumentType.ETF, pinyin_key="hushen300etf")
    ]
    catalog = InstrumentCatalogService(session, provider, InstrumentRepository())

    assert [item.code for item in catalog.search("hushen")] == ["510300"]


def test_refresh_reloads_expired_fresh_cache(session: Session) -> None:
    service, instrument_id = make_service(session, ControlledProvider())
    assert service.refresh(instrument_id, force=True).availability is Availability.FRESH
    service.provider = ControlledProvider(ErrorCode.SOURCE_UNAVAILABLE)
    service.ttl_seconds = 0

    outcome = service.refresh(instrument_id)

    assert outcome.availability is Availability.STALE
