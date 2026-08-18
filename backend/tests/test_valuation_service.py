from datetime import date

import pytest

from app.contracts import Metric
from app.providers.base import NormalizedObservation
from app.services.valuation import aggregate, summarize


def test_summarize_excludes_inapplicable_negative_pe() -> None:
    result = summarize(Metric.PE, [
        NormalizedObservation(Metric.PE, date(2024, 1, 2), -5.0, "daily"),
        NormalizedObservation(Metric.PE, date(2024, 1, 3), 10.0, "daily"),
        NormalizedObservation(Metric.PE, date(2024, 1, 4), 20.0, "daily"),
    ])

    assert result.latest == 20.0
    assert result.average == 15.0
    assert result.percentile == 1.0
    assert result.standard_deviation == pytest.approx(7.0710678119)


def test_weekly_aggregation_keeps_last_observation() -> None:
    points = [
        NormalizedObservation(Metric.PRICE, date(2024, 1, 1), 10.0, "daily"),
        NormalizedObservation(Metric.PRICE, date(2024, 1, 5), 12.0, "daily"),
    ]

    assert [point.value for point in aggregate(points, "week")] == [12.0]
