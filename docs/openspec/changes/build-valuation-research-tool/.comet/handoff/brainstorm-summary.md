# Brainstorm Summary

- Change: build-valuation-research-tool
- Date: 2026-08-13

## Confirmed Technical Design

- The product is a locally started, single-user web research tool.
- The frontend uses React, Vite, TypeScript, and ECharts in the browser.
- A local Python FastAPI service owns AkShare access, market-data normalization, valuation analysis, refresh work, and the HTTP API.
- SQLite stores local instrument records, raw source snapshots, normalized time series, refresh state, and user preferences.
- The first source adapter is AkShare. Its upstream failures are isolated from cached data and do not cause fabricated valuation values.

## Key Trade-offs and Risks

- Using Python for the backend keeps AkShare native and avoids a separate subprocess bridge from Node.js.
- The app needs two development processes, but a single local startup command will launch both.
- Public-source instability is mitigated with source metadata, last successful snapshots, manual refresh state, and explicit stale/unavailable states.
- ETF and loss-making stocks can lack meaningful PE/PB; the interface displays the reason instead of inferring a value.

## Testing Strategy

- Unit tests cover normalization, valuation calculations, availability decisions, and API contracts with fixture responses.
- Integration tests cover SQLite migration, caching, successful refresh, and refresh failures with and without a cache.
- Browser end-to-end tests cover search, instrument selection, chart controls, stale cache, and unavailable valuation states.

## Spec Patch

None.
