from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Protocol

from app.contracts import ErrorCode, InstrumentType, Metric


@dataclass(frozen=True)
class ProviderInstrument:
    code: str
    name: str
    type: InstrumentType
    market: str = "CN"
    pinyin_key: str | None = None


@dataclass(frozen=True)
class NormalizedObservation:
    metric: Metric
    observed_on: date
    value: float
    frequency: str
    scope: str | None = None


@dataclass(frozen=True)
class ProviderSourceMeta:
    name: str
    identifier: str


@dataclass(frozen=True)
class ProviderFetchResult:
    observations: list[NormalizedObservation]
    source_meta: ProviderSourceMeta
    raw_payload: str
    fetched_at: datetime
    valuation_scopes: dict[Metric, str] = field(default_factory=dict)


class ProviderFailure(Exception):
    def __init__(self, code: ErrorCode, message: str | None = None) -> None:
        self.code = code
        super().__init__(message or code.value)


class MarketDataProvider(Protocol):
    name: str

    def search(self, query: str) -> list[ProviderInstrument]: ...

    def fetch(self, instrument: ProviderInstrument) -> ProviderFetchResult: ...
