from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from sqlalchemy.orm import Session

from app.contracts import Availability, ErrorCode, InstrumentType
from app.providers.base import MarketDataProvider, ProviderFailure, ProviderInstrument
from app.repositories.instruments import InstrumentRepository
from app.repositories.observations import ObservationRepository, SourceSnapshotInput
from app.repositories.refresh_states import RefreshStateRepository


@dataclass(frozen=True)
class RefreshOutcome:
    availability: Availability
    last_successful_at: datetime | None
    reason: ErrorCode | None = None


class RefreshService:
    ttl_seconds = 3600
    def __init__(
        self,
        *,
        session: Session,
        provider: MarketDataProvider,
        instruments: InstrumentRepository,
        observations: ObservationRepository,
        states: RefreshStateRepository,
    ) -> None:
        self.session = session
        self.provider = provider
        self._instruments = instruments
        self._observations = observations
        self._states = states

    def refresh(self, instrument_id: str, force: bool = False) -> RefreshOutcome:
        instrument = self._instruments.get_by_id(self.session, instrument_id)
        if instrument is None:
            raise KeyError(f"Unknown instrument: {instrument_id}")
        state = self._states.get(self.session, instrument_id, self.provider.name)
        if (
            not force
            and state is not None
            and state.status == Availability.FRESH.value
            and state.last_successful_at is not None
            and state.last_successful_at + timedelta(seconds=self.ttl_seconds) > datetime.now(timezone.utc)
        ):
            return RefreshOutcome(Availability.FRESH, state.last_successful_at)

        try:
            result = self.provider.fetch(
                ProviderInstrument(
                    code=instrument.code,
                    name=instrument.name,
                    type=InstrumentType(instrument.instrument_type),
                )
            )
            self._observations.replace_source_series(
                self.session,
                instrument_id,
                self.provider.name,
                result.observations,
                SourceSnapshotInput(
                    payload=result.raw_payload,
                    checksum=sha256(result.raw_payload.encode()).hexdigest(),
                    fetched_at=result.fetched_at,
                    source_identifier=result.source_meta.identifier,
                ),
            )
            return RefreshOutcome(Availability.FRESH, result.fetched_at)
        except ProviderFailure as failure:
            updated = self._states.record_failure(
                self.session, instrument_id, self.provider.name, failure.code
            )
            return RefreshOutcome(Availability(updated.status), updated.last_successful_at, failure.code)
