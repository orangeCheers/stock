import { describe, expect, it } from "vitest";
import type { Availability, ErrorCode, Metric } from "./types";

describe("API contract literals", () => {
  it("constructs the fixed availability, metric, and error code values", () => {
    const availability: Availability[] = ["fresh", "stale", "loading", "unavailable"];
    const metric: Metric[] = ["pe", "pb", "dividend_yield", "price", "nav"];
    const errorCode: ErrorCode[] = [
      "source_unavailable",
      "rate_limited",
      "parse_failed",
      "not_supported",
      "insufficient_data",
    ];

    expect(availability).toHaveLength(4);
    expect(metric).toHaveLength(5);
    expect(errorCode).toHaveLength(5);
  });
});
