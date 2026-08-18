from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Protocol

from pypinyin import lazy_pinyin

from app.contracts import ErrorCode, InstrumentType, Metric
from app.providers.base import (
    NormalizedObservation,
    ProviderFailure,
    ProviderFetchResult,
    ProviderInstrument,
    ProviderSourceMeta,
)


class AkShareClient(Protocol):
    def search(self, query: str) -> list[dict[str, Any]]: ...

    def fetch_index(self, code: str) -> Any: ...

    def fetch_etf(self, code: str) -> Any: ...

    def fetch_stock(self, code: str) -> Any: ...


@dataclass(frozen=True)
class ClientFetchPayload:
    records: list[dict[str, Any]]
    source_identifier: str


class LiveAkShareClient:
    """Keeps AkShare and pandas objects at the integration boundary."""

    def __init__(self) -> None:
        import akshare as ak

        self._ak = ak

    def search(self, query: str) -> list[dict[str, Any]]:
        datasets = (
            (self._ak.stock_zh_index_spot_em(), InstrumentType.INDEX),
            (self._ak.fund_etf_spot_em(), InstrumentType.ETF),
            (self._ak.stock_zh_a_spot_em(), InstrumentType.STOCK),
        )
        catalog: list[dict[str, Any]] = []
        for frame, instrument_type in datasets:
            for row in frame.to_dict("records"):
                code = str(row.get("代码", "")).strip()
                name = str(row.get("名称", "")).strip()
                if code and name:
                    catalog.append(
                        {
                            "code": code,
                            "name": name,
                            "type": instrument_type.value,
                            "pinyin_key": _pinyin_key(name),
                        }
                    )
        return catalog

    def fetch_index(self, code: str) -> Any:
        price_history = self._ak.stock_zh_index_daily_em(symbol=_index_market_symbol(code))
        try:
            valuation_history = self._ak.stock_zh_index_value_csindex(symbol=code)
        except Exception:
            return ClientFetchPayload(
                records=_as_records(price_history),
                source_identifier="stock_zh_index_daily_em",
            )
        return ClientFetchPayload(
            records=_merge_records(valuation_history, price_history),
            source_identifier="stock_zh_index_value_csindex+stock_zh_index_daily_em",
        )

    def fetch_etf(self, code: str) -> Any:
        price_history = self._ak.fund_etf_hist_em(symbol=code, period="daily", adjust="")
        try:
            net_value_history = self._ak.fund_etf_fund_info_em(fund=code)
        except Exception:
            return ClientFetchPayload(
                records=_as_records(price_history), source_identifier="fund_etf_hist_em"
            )
        return ClientFetchPayload(
            records=_merge_records(price_history, net_value_history),
            source_identifier="fund_etf_hist_em+fund_etf_fund_info_em",
        )

    def fetch_stock(self, code: str) -> Any:
        return ClientFetchPayload(
            records=_as_records(self._ak.stock_value_em(symbol=code)),
            source_identifier="stock_value_em",
        )


class AkShareProvider:
    name = "akshare"

    _DATE_KEYS = ("日期", "数据日期", "date", "Date", "净值日期")
    _PRICE_KEYS = ("收盘", "收盘价", "当日收盘价", "close", "Close")
    _NAV_KEYS = ("单位净值", "unit_nav", "nav", "NAV")
    _VALUATION_KEYS = {
        Metric.PE: ("市盈率", "市盈率1", "市盈率-动态", "PE(TTM)", "pe", "PE"),
        Metric.PB: ("市净率", "pb", "PB"),
        Metric.DIVIDEND_YIELD: ("股息率", "股息率1", "股息收益率", "dividend_yield"),
    }
    _ETF_TRACKING_KEYS = {
        Metric.PE: ("跟踪指数市盈率", "tracking_index_pe"),
        Metric.PB: ("跟踪指数市净率", "tracking_index_pb"),
        Metric.DIVIDEND_YIELD: ("跟踪指数股息率", "tracking_index_dividend_yield"),
    }

    def __init__(self, client: AkShareClient | None = None) -> None:
        self._client = client or LiveAkShareClient()

    def search(self, query: str) -> list[ProviderInstrument]:
        normalized_query = query.strip().lower()
        try:
            records = self._client.search(normalized_query)
            matches = [self._instrument_from_record(row) for row in records]
        except ProviderFailure:
            raise
        except Exception as error:
            raise _map_exception(error) from error

        return [
            instrument
            for instrument in matches
            if not normalized_query
            or normalized_query in instrument.code.lower()
            or normalized_query in instrument.name.lower()
            or normalized_query in (instrument.pinyin_key or "").lower()
        ]

    def fetch(self, instrument: ProviderInstrument) -> ProviderFetchResult:
        try:
            method_name, raw_rows = self._fetch_rows(instrument)
            rows = _as_records(raw_rows)
            observations, scopes = self._normalize_rows(rows, instrument.type)
            if not observations:
                raise ProviderFailure(ErrorCode.INSUFFICIENT_DATA, "No usable observations")
            return ProviderFetchResult(
                observations=observations,
                source_meta=ProviderSourceMeta(name=self.name, identifier=method_name),
                raw_payload=json.dumps(rows, ensure_ascii=False, default=str, separators=(",", ":")),
                fetched_at=datetime.now(timezone.utc),
                valuation_scopes=scopes,
            )
        except ProviderFailure:
            raise
        except Exception as error:
            raise _map_exception(error) from error

    def _fetch_rows(self, instrument: ProviderInstrument) -> tuple[str, Any]:
        if instrument.type is InstrumentType.INDEX:
            fallback_identifier, raw_rows = (
                "stock_zh_index_value_csindex+stock_zh_index_daily_em",
                self._client.fetch_index(instrument.code),
            )
        elif instrument.type is InstrumentType.ETF:
            fallback_identifier, raw_rows = (
                "fund_etf_hist_em+fund_etf_fund_info_em",
                self._client.fetch_etf(instrument.code),
            )
        elif instrument.type is InstrumentType.STOCK:
            fallback_identifier, raw_rows = "stock_value_em", self._client.fetch_stock(instrument.code)
        else:
            raise ProviderFailure(ErrorCode.NOT_SUPPORTED, f"Unsupported instrument: {instrument.type}")

        if isinstance(raw_rows, ClientFetchPayload):
            return raw_rows.source_identifier, raw_rows.records
        return fallback_identifier, raw_rows

    def _normalize_rows(
        self, rows: list[dict[str, Any]], instrument_type: InstrumentType
    ) -> tuple[list[NormalizedObservation], dict[Metric, str]]:
        observations: list[NormalizedObservation] = []
        scopes: dict[Metric, str] = {}
        for row in rows:
            observed_on = _parse_date(_required_value(row, self._DATE_KEYS))
            observations.extend(_points_from_keys(row, observed_on, Metric.PRICE, self._PRICE_KEYS))
            observations.extend(_points_from_keys(row, observed_on, Metric.NAV, self._NAV_KEYS))
            for metric, keys in self._VALUATION_KEYS.items():
                if instrument_type is InstrumentType.ETF:
                    points = _points_from_keys(
                        row,
                        observed_on,
                        metric,
                        self._ETF_TRACKING_KEYS[metric],
                        scope="tracking_index",
                    )
                    if points:
                        scopes[metric] = "tracking_index"
                        observations.extend(points)
                else:
                    observations.extend(_points_from_keys(row, observed_on, metric, keys))
        return observations, scopes

    @staticmethod
    def _instrument_from_record(row: dict[str, Any]) -> ProviderInstrument:
        try:
            return ProviderInstrument(
                code=str(row["code"]),
                name=str(row["name"]),
                type=InstrumentType(str(row["type"])),
                market=str(row.get("market", "CN")),
                pinyin_key=str(row["pinyin_key"]) if row.get("pinyin_key") else None,
            )
        except (KeyError, ValueError, TypeError) as error:
            raise ProviderFailure(ErrorCode.PARSE_FAILED, str(error)) from error


def _as_records(raw_rows: Any) -> list[dict[str, Any]]:
    if hasattr(raw_rows, "to_dict"):
        raw_rows = raw_rows.to_dict("records")
    if not isinstance(raw_rows, list) or not all(isinstance(row, dict) for row in raw_rows):
        raise ValueError("AkShare response is not a list of records")
    return raw_rows


def _merge_records(*frames: Any) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for frame in frames:
        for row in _as_records(frame):
            observed_on = str(_required_value(row, AkShareProvider._DATE_KEYS))
            merged.setdefault(observed_on, {}).update(row)
    return [merged[observed_on] for observed_on in sorted(merged)]


def _index_market_symbol(code: str) -> str:
    normalized = code.lower()
    if normalized.startswith(("sh", "sz", "csi")):
        return normalized
    return f"sz{normalized}" if normalized.startswith("399") else f"sh{normalized}"


def _pinyin_key(name: str) -> str:
    return "".join(lazy_pinyin(name, errors=lambda value: value)).lower()


def _required_value(row: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            return row[key]
    raise KeyError(f"Missing required value: {keys[0]}")


def _points_from_keys(
    row: dict[str, Any],
    observed_on: date,
    metric: Metric,
    keys: tuple[str, ...],
    scope: str | None = None,
) -> list[NormalizedObservation]:
    for key in keys:
        if key in row and row[key] not in (None, ""):
            value = _parse_number(row[key])
            if value is None:
                return []
            if metric is Metric.PE and value <= 0:
                return []
            return [NormalizedObservation(metric, observed_on, value, "daily", scope)]
    return []


def _parse_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip().replace("/", "-"))


def _parse_number(value: Any) -> float | None:
    parsed = float(str(value).strip().replace(",", "").rstrip("%"))
    if not math.isfinite(parsed):
        return None
    return parsed


def _map_exception(error: Exception) -> ProviderFailure:
    message = str(error).lower()
    if "429" in message or "频繁" in str(error) or "rate limit" in message:
        return ProviderFailure(ErrorCode.RATE_LIMITED, str(error))
    if isinstance(error, NotImplementedError) or "unsupported" in message or "not support" in message:
        return ProviderFailure(ErrorCode.NOT_SUPPORTED, str(error))
    if isinstance(error, LookupError) or "no observations" in message or "empty" in message:
        return ProviderFailure(ErrorCode.INSUFFICIENT_DATA, str(error))
    if isinstance(error, (KeyError, TypeError, ValueError)):
        return ProviderFailure(ErrorCode.PARSE_FAILED, str(error))
    return ProviderFailure(ErrorCode.SOURCE_UNAVAILABLE, str(error))
