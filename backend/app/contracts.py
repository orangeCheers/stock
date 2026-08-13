from datetime import date, datetime
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class InstrumentType(str, Enum):
    INDEX = "index"
    ETF = "etf"
    STOCK = "stock"


class Metric(str, Enum):
    PE = "pe"
    PB = "pb"
    DIVIDEND_YIELD = "dividend_yield"
    PRICE = "price"
    NAV = "nav"


class Availability(str, Enum):
    FRESH = "fresh"
    STALE = "stale"
    LOADING = "loading"
    UNAVAILABLE = "unavailable"


class ErrorCode(str, Enum):
    SOURCE_UNAVAILABLE = "source_unavailable"
    RATE_LIMITED = "rate_limited"
    PARSE_FAILED = "parse_failed"
    NOT_SUPPORTED = "not_supported"
    INSUFFICIENT_DATA = "insufficient_data"


class ApiModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class InstrumentDto(ApiModel):
    code: str
    name: str
    type: InstrumentType


class ObservationDto(ApiModel):
    instrument: InstrumentDto
    metric: Metric
    observed_at: datetime = Field(alias="observedAt")
    value: float


class CoverageDto(ApiModel):
    start: date
    end: date
    count: int


class SourceMetaDto(ApiModel):
    name: str
    identifier: str


class ChartPointDto(ApiModel):
    observed_at: datetime = Field(alias="observedAt")
    value: float | None


class StatisticDto(ApiModel):
    latest: float | None = None
    average: float | None = None
    minimum: float | None = None
    maximum: float | None = None


class AnalysisResponseDto(ApiModel):
    availability: Availability
    last_successful_at: datetime | None = Field(alias="lastSuccessfulAt")
    source: SourceMetaDto
    coverage: CoverageDto
    reason: ErrorCode | None = None
    series: list[ChartPointDto]
    statistics: dict[Metric, StatisticDto]
