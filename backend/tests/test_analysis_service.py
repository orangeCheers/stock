from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.contracts import InstrumentType
from app.contracts import Metric
from app.db.base import Base
from app.providers.base import NormalizedObservation
from app.repositories.instruments import InstrumentRepository
from app.repositories.observations import ObservationRepository
from app.services.analysis import AnalysisService, align_series


def test_align_series_keeps_missing_valuation_as_none() -> None:
    prices = [
        NormalizedObservation(Metric.PRICE, date(2024, 1, 2), 10.0, "daily"),
        NormalizedObservation(Metric.PRICE, date(2024, 1, 3), 11.0, "daily"),
    ]
    valuations = [NormalizedObservation(Metric.PE, date(2024, 1, 3), 12.0, "daily")]

    points = align_series(prices, valuations)

    assert [(point.observed_on, point.price, point.valuation) for point in points] == [
        (date(2024, 1, 2), 10.0, None),
        (date(2024, 1, 3), 11.0, 12.0),
    ]


def test_analysis_service_reads_cached_series_without_filling_missing_dates() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    instrument = InstrumentRepository().create(
        session, code="000300", name="CSI 300", instrument_type=InstrumentType.INDEX
    )
    repository = ObservationRepository()
    repository.insert_observation(session, instrument.id, Metric.PRICE, date(2024, 1, 2), 10.0, "fixture", "daily")
    repository.insert_observation(session, instrument.id, Metric.PE, date(2024, 1, 3), 12.0, "fixture", "daily")

    result = AnalysisService(session, repository).get(
        instrument.id, Metric.PE, date(2024, 1, 1), date(2024, 1, 4), "day"
    )

    assert [(point.price, point.valuation) for point in result.points] == [(10.0, None), (None, 12.0)]
    limited = AnalysisService(session, repository).get(
        instrument.id, Metric.PE, date(2024, 1, 1), date(2024, 1, 2), "day"
    )
    assert [(point.price, point.valuation) for point in limited.points] == [(10.0, None)]
    assert limited.summary.latest is None
