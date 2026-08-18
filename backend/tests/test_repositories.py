from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.contracts import Availability, ErrorCode, InstrumentType, Metric
from app.db.base import Base
from app.db.models import SourceSnapshot
from app.repositories.instruments import InstrumentRepository
from app.repositories.observations import (
    NormalizedObservation,
    ObservationRepository,
    SourceSnapshotInput,
)
from app.repositories.preferences import PreferenceRepository
from app.repositories.refresh_states import RefreshStateRepository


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


@pytest.fixture
def instrument(session: Session):
    created = InstrumentRepository().create(
        session,
        code="000300",
        name="CSI 300",
        instrument_type=InstrumentType.INDEX,
    )
    session.commit()
    return created


def test_duplicate_observation_is_rejected(session: Session, instrument) -> None:
    repository = ObservationRepository()
    repository.insert_observation(
        session,
        instrument.id,
        Metric.PE,
        date(2024, 1, 2),
        12.5,
        "akshare",
        "daily",
    )

    with pytest.raises(IntegrityError):
        repository.insert_observation(
            session,
            instrument.id,
            Metric.PE,
            date(2024, 1, 2),
            12.6,
            "akshare",
            "daily",
        )


def test_successful_refresh_replaces_only_its_source_series(
    session: Session, instrument
) -> None:
    repository = ObservationRepository()
    refreshed_at = datetime(2024, 1, 31, tzinfo=timezone.utc)

    repository.replace_source_series(
        session,
        instrument.id,
        "akshare",
        [NormalizedObservation(Metric.PE, date(2024, 1, 2), 12.5, "daily")],
        SourceSnapshotInput(payload="{\"rows\": 1}", checksum="first", fetched_at=refreshed_at),
    )
    repository.replace_source_series(
        session,
        instrument.id,
        "akshare",
        [NormalizedObservation(Metric.PE, date(2024, 1, 3), 12.8, "daily")],
        SourceSnapshotInput(payload="{\"rows\": 1}", checksum="second", fetched_at=refreshed_at),
    )

    observations = repository.list_range(
        session, instrument.id, Metric.PE, date(2024, 1, 1), date(2024, 1, 31)
    )
    refresh_state = RefreshStateRepository().get(session, instrument.id, "akshare")

    assert [observation.observed_on for observation in observations] == [date(2024, 1, 3)]
    assert session.scalar(select(func.count()).select_from(SourceSnapshot)) == 2
    assert refresh_state is not None
    assert refresh_state.last_successful_at == refreshed_at
    assert refresh_state.status == Availability.FRESH.value


def test_refresh_persists_observation_scope_and_source_identifier(session: Session, instrument) -> None:
    repository = ObservationRepository()
    repository.replace_source_series(
        session,
        instrument.id,
        "akshare",
        [NormalizedObservation(Metric.PE, date(2024, 1, 2), 12.5, "daily", "tracking_index")],
        SourceSnapshotInput(
            payload="{}", checksum="scope", fetched_at=datetime(2024, 1, 2, tzinfo=timezone.utc), source_identifier="index_value"
        ),
    )

    observation = repository.list_range(session, instrument.id, Metric.PE, date(2024, 1, 1), date(2024, 1, 3))[0]
    snapshot = session.scalar(select(SourceSnapshot).where(SourceSnapshot.instrument_id == instrument.id))
    assert observation.scope == "tracking_index"
    assert snapshot.source_identifier == "index_value"


def test_failed_refresh_keeps_last_successful_observations(
    session: Session, instrument
) -> None:
    repository = ObservationRepository()
    repository.replace_source_series(
        session,
        instrument.id,
        "akshare",
        [NormalizedObservation(Metric.PE, date(2024, 1, 2), 12.5, "daily")],
        SourceSnapshotInput(
            payload="{\"rows\": 1}",
            checksum="success",
            fetched_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
        ),
    )
    before = repository.list_range(
        session, instrument.id, Metric.PE, date(2024, 1, 1), date(2024, 1, 31)
    )

    RefreshStateRepository().record_failure(
        session, instrument.id, "akshare", ErrorCode.SOURCE_UNAVAILABLE
    )

    assert (
        repository.list_range(
            session, instrument.id, Metric.PE, date(2024, 1, 1), date(2024, 1, 31)
        )
        == before
    )
    state = RefreshStateRepository().get(session, instrument.id, "akshare")
    assert state.error_code == ErrorCode.SOURCE_UNAVAILABLE.value
    assert state.status == Availability.STALE.value


def test_failed_first_refresh_is_unavailable(session: Session, instrument) -> None:
    RefreshStateRepository().record_failure(
        session, instrument.id, "akshare", ErrorCode.SOURCE_UNAVAILABLE
    )

    state = RefreshStateRepository().get(session, instrument.id, "akshare")

    assert state is not None
    assert state.status == Availability.UNAVAILABLE.value


def test_preference_put_replaces_existing_value(session: Session) -> None:
    repository = PreferenceRepository()

    repository.put(session, "default_metric", Metric.PE.value)
    repository.put(session, "default_metric", Metric.PB.value)

    preference = repository.get(session, "default_metric")

    assert preference is not None
    assert preference.value == Metric.PB.value
