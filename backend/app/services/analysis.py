from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from app.contracts import Metric
from app.providers.base import NormalizedObservation
from app.repositories.observations import ObservationRepository
from app.services.valuation import Period, aggregate, summarize


@dataclass(frozen=True)
class AlignedPoint:
    observed_on: date
    price: float | None
    valuation: float | None
    scope: str | None = None


def align_series(
    prices: list[NormalizedObservation], valuations: list[NormalizedObservation]
) -> list[AlignedPoint]:
    price_by_date = {point.observed_on: point.value for point in prices}
    valuation_by_date = {point.observed_on: point for point in valuations}
    return [
        AlignedPoint(
            observed_on=observed_on,
            price=price_by_date.get(observed_on),
            valuation=valuation_by_date[observed_on].value if observed_on in valuation_by_date else None,
            scope=valuation_by_date[observed_on].scope if observed_on in valuation_by_date else None,
        )
        for observed_on in sorted(price_by_date.keys() | valuation_by_date.keys())
    ]


@dataclass(frozen=True)
class AnalysisResult:
    points: list[AlignedPoint]
    summary: object


class AnalysisService:
    def __init__(self, session: Session, observations: ObservationRepository) -> None:
        self._session = session
        self._observations = observations

    def get(self, instrument_id: str, metric: Metric, start: date, end: date, period: Period) -> AnalysisResult:
        def load(target: Metric) -> list[NormalizedObservation]:
            return [
                NormalizedObservation(Metric(item.metric), item.observed_on, item.value, item.frequency, item.scope)
                for item in self._observations.list_range(self._session, instrument_id, target, start, end)
            ]
        valuations = aggregate(load(metric), period)
        prices = aggregate(load(Metric.PRICE), period)
        return AnalysisResult(align_series(prices, valuations), summarize(metric, valuations))
