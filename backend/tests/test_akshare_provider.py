from __future__ import annotations

import csv
from pathlib import Path

import pytest

from app.contracts import ErrorCode, InstrumentType, Metric
from app.providers.akshare_provider import AkShareProvider, LiveAkShareClient
from app.providers.base import ProviderFailure, ProviderInstrument


class FixtureAkShareClient:
    def __init__(self, fixture_name: str) -> None:
        self._fixture_name = fixture_name

    def search(self, query: str) -> list[dict[str, str]]:
        return [
            {"code": "000300", "name": "沪深300", "type": "index", "pinyin_key": "hushen300"},
            {"code": "510300", "name": "沪深300ETF", "type": "etf", "pinyin_key": "hushen300etf"},
            {"code": "000001", "name": "测试银行", "type": "stock", "pinyin_key": "ceshiyinhang"},
        ]

    def fetch_index(self, code: str) -> list[dict[str, str]]:
        return self._rows(code)

    def fetch_etf(self, code: str) -> list[dict[str, str]]:
        return self._rows(code)

    def fetch_stock(self, code: str) -> list[dict[str, str]]:
        return self._rows(code)

    def _rows(self, code: str) -> list[dict[str, str]]:
        fixture_path = Path(__file__).parent / "fixtures" / "akshare" / self._fixture_name
        with fixture_path.open(encoding="utf-8", newline="") as fixture_file:
            return list(csv.DictReader(fixture_file))


class FailingAkShareClient:
    def __init__(self, failure: Exception) -> None:
        self._failure = failure

    def fetch_stock(self, code: str) -> list[dict[str, str]]:
        raise self._failure


class Frame:
    def __init__(self, rows: list[dict[str, str]]) -> None:
        self._rows = rows

    def to_dict(self, orient: str) -> list[dict[str, str]]:
        assert orient == "records"
        return self._rows


class LiveClientFixture:
    def __init__(self, valuation_failure: bool = False) -> None:
        self.index_symbol: str | None = None
        self._valuation_failure = valuation_failure

    def stock_zh_index_spot_em(self) -> Frame:
        return Frame([{"代码": "000300", "名称": "沪深300"}])

    def fund_etf_spot_em(self) -> Frame:
        return Frame([])

    def stock_zh_a_spot_em(self) -> Frame:
        return Frame([])

    def stock_zh_index_value_csindex(self, symbol: str) -> Frame:
        if self._valuation_failure:
            raise OSError("valuation source unavailable")
        return Frame([{"日期": "2024-01-02", "市盈率1": "12.34"}])

    def stock_zh_index_daily_em(self, symbol: str) -> Frame:
        self.index_symbol = symbol
        return Frame([{"日期": "2024-01-02", "收盘": "3300.50"}])


def test_search_matches_code_name_and_pinyin() -> None:
    provider = AkShareProvider(client=FixtureAkShareClient("index.csv"))

    assert [item.code for item in provider.search("510300")] == ["510300"]
    assert [item.code for item in provider.search("沪深")] == ["000300", "510300"]
    assert [item.code for item in provider.search("ceshi")] == ["000001"]


def test_live_catalog_generates_pinyin_keys() -> None:
    client = LiveClientFixture()
    live_client = object.__new__(LiveAkShareClient)
    live_client._ak = client
    provider = AkShareProvider(client=live_client)

    assert [item.pinyin_key for item in provider.search("hushen")] == ["hushen300"]


def test_live_index_client_uses_market_prefixed_code_and_merges_valuation() -> None:
    client = LiveClientFixture()
    live_client = object.__new__(LiveAkShareClient)
    live_client._ak = client
    provider = AkShareProvider(client=live_client)

    result = provider.fetch(
        ProviderInstrument(code="000300", name="沪深300", type=InstrumentType.INDEX)
    )

    assert client.index_symbol == "sh000300"
    assert result.source_meta.identifier == "stock_zh_index_value_csindex+stock_zh_index_daily_em"
    assert {(point.metric, point.value) for point in result.observations} >= {
        (Metric.PRICE, 3300.5),
        (Metric.PE, 12.34),
    }


def test_live_index_client_keeps_price_when_valuation_history_is_unavailable() -> None:
    client = LiveClientFixture(valuation_failure=True)
    live_client = object.__new__(LiveAkShareClient)
    live_client._ak = client
    provider = AkShareProvider(client=live_client)

    result = provider.fetch(
        ProviderInstrument(code="000300", name="沪深300", type=InstrumentType.INDEX)
    )

    assert result.source_meta.identifier == "stock_zh_index_daily_em"
    assert [(point.metric, point.value) for point in result.observations] == [
        (Metric.PRICE, 3300.5)
    ]


def test_index_fixture_maps_price_and_valuation_points() -> None:
    provider = AkShareProvider(client=FixtureAkShareClient("index.csv"))

    result = provider.fetch(
        ProviderInstrument(code="000300", name="沪深300", type=InstrumentType.INDEX)
    )

    assert result.source_meta.identifier == "stock_zh_index_value_csindex+stock_zh_index_daily_em"
    assert result.observations[0].observed_on.isoformat() == "2024-01-02"
    assert {(point.metric, point.value) for point in result.observations} >= {
        (Metric.PRICE, 3300.5),
        (Metric.PE, 12.34),
        (Metric.DIVIDEND_YIELD, 2.1),
    }
    assert not any(
        point.metric is Metric.PE and point.observed_on.isoformat() == "2024-01-04"
        for point in result.observations
    )


def test_etf_tracking_index_valuation_preserves_scope() -> None:
    provider = AkShareProvider(client=FixtureAkShareClient("etf.csv"))

    result = provider.fetch(
        ProviderInstrument(code="510300", name="沪深300ETF", type=InstrumentType.ETF)
    )

    assert {(point.metric, point.value) for point in result.observations} >= {
        (Metric.PRICE, 3.8),
        (Metric.NAV, 3.792),
    }
    assert result.valuation_scopes[Metric.PE] == "tracking_index"
    assert all(
        point.scope == "tracking_index"
        for point in result.observations
        if point.metric in {Metric.PE, Metric.PB, Metric.DIVIDEND_YIELD}
    )


def test_stock_negative_earnings_pe_is_omitted() -> None:
    provider = AkShareProvider(client=FixtureAkShareClient("stock.csv"))

    result = provider.fetch(
        ProviderInstrument(code="000001", name="测试银行", type=InstrumentType.STOCK)
    )

    assert [point.value for point in result.observations if point.metric is Metric.PE] == [6.8]
    assert any(point.metric is Metric.PB and point.value == 0.62 for point in result.observations)


@pytest.mark.parametrize(
    ("failure", "expected_code"),
    [
        (RuntimeError("429 too many requests"), ErrorCode.RATE_LIMITED),
        (ValueError("bad number"), ErrorCode.PARSE_FAILED),
        (NotImplementedError("unsupported symbol"), ErrorCode.NOT_SUPPORTED),
        (LookupError("no observations"), ErrorCode.INSUFFICIENT_DATA),
        (OSError("connection reset"), ErrorCode.SOURCE_UNAVAILABLE),
    ],
)
def test_upstream_failures_are_normalized(failure: Exception, expected_code: ErrorCode) -> None:
    provider = AkShareProvider(client=FailingAkShareClient(failure))

    with pytest.raises(ProviderFailure) as raised:
        provider.fetch(
            ProviderInstrument(code="000001", name="测试银行", type=InstrumentType.STOCK)
        )

    assert raised.value.code is expected_code
