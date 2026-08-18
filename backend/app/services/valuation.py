from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from statistics import fmean, stdev
from typing import Literal

from app.contracts import Metric
from app.providers.base import NormalizedObservation


Period = Literal["day", "week", "month"]


@dataclass(frozen=True)
class ValuationSummary:
    latest: float | None
    average: float | None
    minimum: float | None
    maximum: float | None
    percentile: float | None
    standard_deviation: float | None


def summarize(metric: Metric, points: list[NormalizedObservation]) -> ValuationSummary:
    values = [point.value for point in points if not (metric is Metric.PE and point.value <= 0)]
    if not values:
        return ValuationSummary(None, None, None, None, None, None)
    latest = values[-1]
    return ValuationSummary(
        latest, fmean(values), min(values), max(values),
        sum(value <= latest for value in values) / len(values),
        stdev(values) if len(values) > 1 else None,
    )


def aggregate(points: list[NormalizedObservation], period: Period) -> list[NormalizedObservation]:
    if period == "day":
        return points
    buckets: dict[date, NormalizedObservation] = {}
    for point in points:
        buckets[_bucket_start(point.observed_on, period)] = point
    return [buckets[key] for key in sorted(buckets)]


def _bucket_start(observed_on: date, period: Period) -> date:
    if period == "week":
        return date.fromisocalendar(observed_on.isocalendar().year, observed_on.isocalendar().week, 1)
    return observed_on.replace(day=1)
