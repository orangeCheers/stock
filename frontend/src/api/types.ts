export type Availability = "fresh" | "stale" | "loading" | "unavailable";
export type InstrumentType = "index" | "etf" | "stock";
export type Metric = "pe" | "pb" | "dividend_yield" | "price" | "nav";
export type ErrorCode =
  | "source_unavailable"
  | "rate_limited"
  | "parse_failed"
  | "not_supported"
  | "insufficient_data";

export interface Instrument {
  code: string;
  name: string;
  type: InstrumentType;
}

export interface Observation {
  instrument: Instrument;
  metric: Metric;
  observedAt: string;
  value: number;
}

export interface Coverage {
  start: string;
  end: string;
  count: number;
}

export interface SourceMeta {
  name: string;
  identifier: string;
}

export interface ChartPoint {
  observedAt: string;
  value: number | null;
}

export interface Statistic {
  latest?: number | null;
  average?: number | null;
  minimum?: number | null;
  maximum?: number | null;
}

export interface AnalysisResponse {
  availability: Availability;
  lastSuccessfulAt: string | null;
  source: SourceMeta;
  coverage: Coverage;
  reason?: ErrorCode;
  series: ChartPoint[];
  statistics: Partial<Record<Metric, Statistic>>;
}
