from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.contracts import Metric
from app.db.base import session_transaction
from app.db.models import SeriesObservation, SourceSnapshot
from app.providers.base import NormalizedObservation
from app.repositories.refresh_states import RefreshStateRepository


@dataclass(frozen=True)
class SourceSnapshotInput:
    payload: str
    checksum: str
    fetched_at: datetime
    source_identifier: str | None = None


class ObservationRepository:
    def __init__(self, refresh_states: RefreshStateRepository | None = None) -> None:
        self._refresh_states = refresh_states or RefreshStateRepository()

    def insert_observation(
        self,
        session: Session,
        instrument_id: str,
        metric: Metric,
        observed_on: date,
        value: float,
        source: str,
        frequency: str,
    ) -> SeriesObservation:
        observation = SeriesObservation(
            instrument_id=instrument_id,
            metric=metric.value,
            observed_on=observed_on,
            value=value,
            source=source,
            frequency=frequency,
        )
        session.add(observation)
        session.flush()
        return observation

    def list_range(
        self,
        session: Session,
        instrument_id: str,
        metric: Metric,
        start: date,
        end: date,
    ) -> list[SeriesObservation]:
        statement = (
            select(SeriesObservation)
            .where(
                SeriesObservation.instrument_id == instrument_id,
                SeriesObservation.metric == metric.value,
                SeriesObservation.observed_on.between(start, end),
            )
            .order_by(SeriesObservation.observed_on)
        )
        return list(session.scalars(statement))

    def replace_source_series(
        self,
        session: Session,
        instrument_id: str,
        source: str,
        observations: list[NormalizedObservation],
        snapshot: SourceSnapshotInput,
    ) -> None:
        with session_transaction(session):
            session.add(
                SourceSnapshot(
                    instrument_id=instrument_id,
                    source=source,
                    source_identifier=snapshot.source_identifier,
                    payload=snapshot.payload,
                    checksum=snapshot.checksum,
                    fetched_at=snapshot.fetched_at,
                )
            )
            session.execute(
                delete(SeriesObservation).where(
                    SeriesObservation.instrument_id == instrument_id,
                    SeriesObservation.source == source,
                )
            )
            session.add_all(
                SeriesObservation(
                    instrument_id=instrument_id,
                    metric=observation.metric.value,
                    observed_on=observation.observed_on,
                    value=observation.value,
                    source=source,
                    frequency=observation.frequency,
                    scope=observation.scope,
                )
                for observation in observations
            )
            self._refresh_states.record_success(
                session, instrument_id, source, snapshot.fetched_at
            )
