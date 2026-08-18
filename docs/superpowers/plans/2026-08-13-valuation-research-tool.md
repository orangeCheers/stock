---
change: build-valuation-research-tool
design-doc: docs/superpowers/specs/2026-08-13-valuation-research-tool-design.md
base-ref: b0a0974311682fa6ee17649ecad601915403225f
language: zh-CN
---

# 本地估值研究工具实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个本机浏览器访问的单用户研究工具，可检索 A 股指数、ETF 和个股，使用 AkShare 数据生成可解释的历史估值与价格双轴图。

**Architecture:** `frontend/` 中的 React/Vite 单页应用只负责查询状态、交互和 ECharts 绘图；`backend/` 中的 FastAPI 负责 AkShare 调用、口径判定、SQLite 持久化、刷新降级和统计。两端仅通过 `/api` JSON DTO 通信，前端不读取 SQLite，也不重算后端统计值。

**Tech Stack:** Python 3.12、FastAPI、Pydantic v2、SQLAlchemy 2、Alembic、AkShare、pytest；React 18、TypeScript、Vite、TanStack Query、ECharts、Vitest、Playwright；SQLite。

**Spec:** `docs/superpowers/specs/2026-08-13-valuation-research-tool-design.md`

## Global Constraints

- 应用是本机单用户 Web 工具；不实现登录、账户、下单、投资建议或向外上传市场数据。
- 前端为 React + Vite + TypeScript + ECharts，后端为 Python + FastAPI + SQLite；数据源首个实现为 AkShare。
- 后端的 API、服务层和存储层不能泄漏 AkShare `DataFrame` 或原始上游字段名。
- 指数、ETF、个股必须以 `index`、`etf`、`stock` 明确标识；价格/点位可用但净值及估值序列可选。
- 个股 PE 只接受正盈利对应的有效观测；ETF 仅可显示来源明确且基金层面适用的估值，跟踪指数估值必须标为“跟踪指数”。
- 所有分析须剔除空、非有限、口径不适用和不可解析日期；百分位为“不高于当前值的有效观察数 / 全部有效观察数”，标准差为样本标准差。
- 统计缺少当前值或样本不足时，必须返回 `unavailable` 和具体原因，绝不返回 `0` 或占位统计。
- 刷新失败不得删除最后成功的快照或规范化序列；有缓存时返回 `stale`，无缓存时返回 `unavailable`。
- 所有 API 响应都必须含 `availability`、`lastSuccessfulAt`、`source`、`coverage` 和可选 `reason`；领域错误码仅可为 `source_unavailable`、`rate_limited`、`parse_failed`、`not_supported`、`insufficient_data`。
- SQLite 迁移只追加或进行可逆转换，`series_observations` 必须唯一约束 `(instrument_id, metric, observed_on, source)`。
- 图表左轴为估值、右轴为价格/点位，前端只渲染后端已按范围和周期对齐的点；加载中固定图表尺寸，过期缓存要持续显示更新时间与失败提示。

---

## 目标文件结构

| 路径 | 职责 |
| --- | --- |
| `backend/app/contracts.py` | 跨路由使用的领域枚举、Pydantic DTO 与固定错误码。 |
| `backend/app/db/models.py`、`backend/alembic/versions/0001_initial.py` | SQLite 表、约束与首个可重复迁移。 |
| `backend/app/repositories/*.py` | 仅负责 SQLite 查询、事务及持久化。 |
| `backend/app/providers/base.py`、`backend/app/providers/akshare_provider.py` | 市场数据提供者契约和 AkShare 字段映射实现。 |
| `backend/app/services/*.py` | 目录检索、缓存刷新、统计分析、偏好业务规则。 |
| `backend/app/api/*.py`、`backend/app/main.py` | FastAPI 依赖装配及版本化 HTTP 路由。 |
| `backend/tests/` | 单元、数据库和 API 集成测试；不依赖真实 AkShare 网络。 |
| `frontend/src/api/client.ts`、`frontend/src/api/types.ts` | 受类型约束的 API 请求和 DTO 复述。 |
| `frontend/src/features/search/`、`controls/`、`analysis/` | 可独立测试的搜索、控制、摘要/状态和图表特性模块。 |
| `frontend/src/App.tsx`、`frontend/src/main.tsx` | 查询状态协调、路由根及应用入口。 |
| `frontend/src/**/*.test.tsx`、`frontend/e2e/*.spec.ts` | 组件、状态和浏览器端到端验证。 |
| `scripts/dev.ps1`、`README.md` | 一条本地启动命令和数据/限制说明。 |

## 任务顺序

```text
1 工程骨架与契约
  -> 2 SQLite 迁移与仓储
  -> 3 AkShare 适配器
  -> 4 刷新/缓存服务
  -> 5 统计分析服务
  -> 6 FastAPI 搜索、偏好与分析 API
  -> 7 React 应用骨架与搜索
  -> 8 控制、偏好与刷新
  -> 9 ECharts 图表、统计与状态
  -> 10 端到端验收、开发脚本与文档
```

### Task 1: 工程骨架和稳定领域契约

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/app/contracts.py`
- Create: `backend/app/config.py`
- Create: `backend/app/main.py`
- Create: `backend/tests/test_contracts.py`
- Create: `frontend/package.json`
- Create: `frontend/tsconfig.json`
- Create: `frontend/vite.config.ts`
- Create: `frontend/src/api/types.ts`
- Create: `frontend/src/api/types.test.ts`

**Interfaces:**
- Produces Python 枚举 `InstrumentType`、`Metric`、`Availability`、`ErrorCode`，和 DTO `InstrumentDto`、`ObservationDto`、`CoverageDto`、`SourceMetaDto`、`AnalysisResponseDto`。
- Produces TypeScript 中同名的字符串联合类型和 `AnalysisResponse`；API JSON 字段为 camelCase，日期与时间均为 ISO-8601 字符串。

- [x] **Step 1: 写出后端契约的失败测试**

```python
# backend/tests/test_contracts.py
from app.contracts import AnalysisResponseDto, Availability, ErrorCode

def test_analysis_response_requires_standard_status_metadata() -> None:
    response = AnalysisResponseDto.model_validate({
        "availability": "fresh", "lastSuccessfulAt": "2026-08-13T09:00:00Z",
        "source": {"name": "akshare", "identifier": "index_value_hist_funddb"},
        "coverage": {"start": "2020-01-01", "end": "2026-08-13", "count": 100},
        "series": [], "statistics": {},
    })
    assert response.availability is Availability.FRESH
    assert ErrorCode.INSUFFICIENT_DATA.value == "insufficient_data"
```

- [x] **Step 2: 运行失败测试，确认契约尚不存在**

Run: `python -m pytest backend/tests/test_contracts.py -q`

Expected: FAIL，提示 `ModuleNotFoundError: No module named 'app'`。

- [x] **Step 3: 创建后端依赖、配置和最小 DTO 实现**

```python
# backend/app/contracts.py
class Availability(str, Enum):
    FRESH = "fresh"; STALE = "stale"; LOADING = "loading"; UNAVAILABLE = "unavailable"

class ErrorCode(str, Enum):
    SOURCE_UNAVAILABLE = "source_unavailable"; RATE_LIMITED = "rate_limited"
    PARSE_FAILED = "parse_failed"; NOT_SUPPORTED = "not_supported"; INSUFFICIENT_DATA = "insufficient_data"

class AnalysisResponseDto(BaseModel):
    availability: Availability
    last_successful_at: datetime | None = Field(alias="lastSuccessfulAt")
    source: SourceMetaDto
    coverage: CoverageDto
    reason: ErrorCode | None = None
    series: list[ChartPointDto]
    statistics: dict[Metric, StatisticDto]
```

`pyproject.toml` 固定 `fastapi`、`uvicorn[standard]`、`pydantic`、`sqlalchemy`、`alembic`、`akshare`、`httpx`、`pytest`；配置模块从 `VALUATION_DB_PATH`（默认 `backend/data/valuation.db`）生成 SQLite URL。`main.py` 创建带 `/api/health` 的 `FastAPI` 实例，健康响应为 `{"status": "ok"}`。

- [x] **Step 4: 创建 Vite TypeScript 骨架和镜像 DTO 类型**

```ts
// frontend/src/api/types.ts
export type Availability = "fresh" | "stale" | "loading" | "unavailable";
export type InstrumentType = "index" | "etf" | "stock";
export type Metric = "pe" | "pb" | "dividend_yield" | "price" | "nav";
export type ErrorCode = "source_unavailable" | "rate_limited" | "parse_failed" | "not_supported" | "insufficient_data";
export interface AnalysisResponse { availability: Availability; lastSuccessfulAt: string | null; source: SourceMeta; coverage: Coverage; reason?: ErrorCode; series: ChartPoint[]; statistics: Partial<Record<Metric, Statistic>>; }
```

- [x] **Step 5: 运行后端和前端类型测试**

Run: `python -m pytest backend/tests/test_contracts.py -q; npm --prefix frontend run test -- --run src/api/types.test.ts`

Expected: 两项 PASS；前端测试断言 `Availability`、`Metric` 和 `ErrorCode` 的固定字面量可被构造。

- [x] **Step 6: 提交工程骨架**

```bash
git add backend frontend
git commit -m "feat: scaffold valuation tool contracts"
```

### Task 2: SQLite 迁移、数据模型和仓储事务

**Files:**
- Create: `backend/alembic.ini`
- Create: `backend/alembic/env.py`
- Create: `backend/alembic/versions/0001_initial.py`
- Create: `backend/app/db/base.py`
- Create: `backend/app/db/models.py`
- Create: `backend/app/repositories/instruments.py`
- Create: `backend/app/repositories/observations.py`
- Create: `backend/app/repositories/refresh_states.py`
- Create: `backend/app/repositories/preferences.py`
- Create: `backend/tests/test_repositories.py`

**Interfaces:**
- Consumes: Task 1 的 `InstrumentType`、`Metric`、`Availability` 和 `ErrorCode`。
- Produces `ObservationRepository.replace_source_series(session, instrument_id, source, observations, snapshot)`，在单事务内保存快照、按来源替换观测并更新状态。
- Produces `RefreshStateRepository.get(instrument_id, source)` 和 `PreferenceRepository.get(key)` / `put(key, value)`。

- [x] **Step 1: 写出 SQLite 约束和失败回滚的测试**

```python
def test_duplicate_observation_is_rejected(session) -> None:
    repo.insert_observation(session, instrument.id, Metric.PE, date(2024, 1, 2), 12.5, "akshare", "daily")
    with pytest.raises(IntegrityError):
        repo.insert_observation(session, instrument.id, Metric.PE, date(2024, 1, 2), 12.6, "akshare", "daily")

def test_failed_refresh_keeps_last_successful_observations(session) -> None:
    before = repo.list_range(session, instrument.id, Metric.PE, date(2024, 1, 1), date(2024, 1, 31))
    refresh_repo.record_failure(session, instrument.id, "akshare", ErrorCode.SOURCE_UNAVAILABLE)
    assert repo.list_range(session, instrument.id, Metric.PE, date(2024, 1, 1), date(2024, 1, 31)) == before
```

- [x] **Step 2: 运行仓储测试，确认模型尚不存在**

Run: `python -m pytest backend/tests/test_repositories.py -q`

Expected: FAIL，提示迁移、模型或仓储模块不存在。

- [x] **Step 3: 编写 Alembic 首个迁移和 SQLAlchemy 模型**

```python
# backend/app/db/models.py
class SeriesObservation(Base):
    __tablename__ = "series_observations"
    __table_args__ = (UniqueConstraint("instrument_id", "metric", "observed_on", "source", name="uq_observation_identity"),)
    instrument_id: Mapped[str] = mapped_column(ForeignKey("instruments.id"), primary_key=True)
    metric: Mapped[str] = mapped_column(primary_key=True)
    observed_on: Mapped[date] = mapped_column(primary_key=True)
    value: Mapped[float] = mapped_column(nullable=False)
    source: Mapped[str] = mapped_column(primary_key=True)
    frequency: Mapped[str] = mapped_column(nullable=False)
```

迁移创建 `instruments`、`source_snapshots`、`series_observations`、`refresh_states`、`preferences` 及索引；`source_snapshots` 包含 `payload`、`checksum`、`fetched_at`，`refresh_states` 具有成功与尝试时间、状态和 `error_code`。

- [x] **Step 4: 实现聚焦的仓储和事务边界**

```python
def replace_source_series(self, session: Session, instrument_id: str, source: str, observations: list[NormalizedObservation], snapshot: SourceSnapshotInput) -> None:
    with session.begin():
        session.add(SourceSnapshot(...))
        session.execute(delete(SeriesObservation).where(SeriesObservation.instrument_id == instrument_id, SeriesObservation.source == source))
        session.add_all(SeriesObservation(... ) for observation in observations)
        self.refresh_states.record_success(session, instrument_id, source, snapshot.fetched_at)
```

失败路径只调用 `record_failure` 更新 `last_attempt_at`、`status` 和 `error_code`，不得调用删除方法。

- [x] **Step 5: 运行迁移和仓储测试**

Run: `alembic -c backend/alembic.ini upgrade head; python -m pytest backend/tests/test_repositories.py -q`

Expected: PASS；断言唯一约束生效、成功写入具有快照和观测、失败刷新保留旧观测。

- [x] **Step 6: 提交存储层**

```bash
git add backend/alembic.ini backend/alembic backend/app/db backend/app/repositories backend/tests/test_repositories.py
git commit -m "feat: add SQLite market data cache"
```

### Task 3: 市场数据提供者契约和 AkShare 适配器

**Files:**
- Create: `backend/app/providers/base.py`
- Create: `backend/app/providers/akshare_provider.py`
- Create: `backend/tests/fixtures/akshare/index.csv`
- Create: `backend/tests/fixtures/akshare/etf.csv`
- Create: `backend/tests/fixtures/akshare/stock.csv`
- Create: `backend/tests/test_akshare_provider.py`

**Interfaces:**
- Consumes: Task 1 DTO 枚举和 `NormalizedObservation` 存储输入。
- Produces `MarketDataProvider.search(query) -> list[ProviderInstrument]`，`fetch(instrument) -> ProviderFetchResult`；结果含目录、价格、净值、估值、基本面、`source_meta`、`raw_payload`。
- `AkShareProvider` 将上游异常转换为 `ProviderFailure(code: ErrorCode)`。

- [x] **Step 1: 使用录制夹具为三种标的写失败测试**

```python
def test_stock_negative_earnings_pe_is_marked_inapplicable() -> None:
    provider = AkShareProvider(client=FixtureAkShareClient("stock.csv"))
    result = provider.fetch(ProviderInstrument(code="000001", name="测试银行", type=InstrumentType.STOCK))
    assert all(point.metric is not Metric.PE for point in result.observations if point.value <= 0)

def test_etf_tracking_index_valuation_preserves_scope() -> None:
    result = provider.fetch(ProviderInstrument(code="510300", name="沪深300ETF", type=InstrumentType.ETF))
    assert result.valuation_scopes[Metric.PE] == "tracking_index"
```

- [x] **Step 2: 运行适配器测试，确认契约未实现**

Run: `python -m pytest backend/tests/test_akshare_provider.py -q`

Expected: FAIL，提示 `app.providers` 或 `AkShareProvider` 不存在。

- [x] **Step 3: 定义不泄漏 DataFrame 的提供者抽象**

```python
class MarketDataProvider(Protocol):
    name: str
    def search(self, query: str) -> list[ProviderInstrument]: ...
    def fetch(self, instrument: ProviderInstrument) -> ProviderFetchResult: ...

@dataclass(frozen=True)
class NormalizedObservation:
    metric: Metric; observed_on: date; value: float; frequency: str; scope: str | None = None
```

- [x] **Step 4: 实现 AkShare 客户端封装、字段映射与错误分类**

```python
def _map_exception(error: Exception) -> ProviderFailure:
    if "频繁" in str(error) or "429" in str(error):
        return ProviderFailure(ErrorCode.RATE_LIMITED)
    if isinstance(error, (KeyError, ValueError)):
        return ProviderFailure(ErrorCode.PARSE_FAILED)
    return ProviderFailure(ErrorCode.SOURCE_UNAVAILABLE)
```

每个映射器显式解析日期、过滤 `math.isfinite(value)` 以外的数据、写入 `daily` 频率和来源函数标识。ETF 若只有跟踪指数估值，在每点 `scope="tracking_index"`；不能映射为基金估值。

- [x] **Step 5: 运行适配器夹具测试**

Run: `python -m pytest backend/tests/test_akshare_provider.py -q`

Expected: PASS；验证代码/名称/拼音检索、日期转换、三类标的、估值口径和五类错误分类。

- [ ] **Step 6: 提交数据源边界**

```bash
git add backend/app/providers backend/tests/fixtures/akshare backend/tests/test_akshare_provider.py
git commit -m "feat: add AkShare market data provider"
```

### Task 4: 刷新状态机和目录缓存服务

**Files:**
- Create: `backend/app/services/catalog.py`
- Create: `backend/app/services/refresh.py`
- Create: `backend/tests/test_refresh_service.py`

**Interfaces:**
- Consumes: Task 2 仓储、Task 3 `MarketDataProvider`、`ProviderFailure` 和 `ProviderFetchResult`。
- Produces `RefreshService.refresh(instrument_id, force: bool) -> RefreshOutcome`，其中 `RefreshOutcome.availability` 是 `fresh`、`stale` 或 `unavailable`。
- Produces `InstrumentCatalogService.search(query) -> list[InstrumentDto]`，按代码、名称、`pinyin_key` 搜索并合并可缓存的提供者目录。

- [ ] **Step 1: 为五种缓存状态写失败测试**

```python
@pytest.mark.parametrize(("has_cache", "provider_fails", "expected"), [
    (False, False, Availability.FRESH), (True, False, Availability.FRESH),
    (True, True, Availability.STALE), (False, True, Availability.UNAVAILABLE),
])
def test_refresh_returns_domain_availability(has_cache, provider_fails, expected, services) -> None:
    outcome = services.refresh.refresh("index-000300", force=True)
    assert outcome.availability is expected
```

- [ ] **Step 2: 运行服务测试，确认状态机未实现**

Run: `python -m pytest backend/tests/test_refresh_service.py -q`

Expected: FAIL，提示 `RefreshService` 不存在。

- [ ] **Step 3: 实现 TTL 判定和刷新流程**

```python
def refresh(self, instrument_id: str, force: bool = False) -> RefreshOutcome:
    state = self.states.get(instrument_id, self.provider.name)
    if not force and self._is_fresh(state, self.ttl_for(instrument_id)):
        return RefreshOutcome.from_cache(state, Availability.FRESH)
    try:
        result = self.provider.fetch(self.catalog.require(instrument_id))
        self.observations.replace_source_series(self.session, instrument_id, self.provider.name, result.observations, result.snapshot)
        return RefreshOutcome.from_fetch(result, Availability.FRESH)
    except ProviderFailure as failure:
        self.states.record_failure(self.session, instrument_id, self.provider.name, failure.code)
        return RefreshOutcome.from_failure(state, failure.code)
```

`from_failure` 在 `last_success_at` 存在时返回 `stale` 并保留该时间，否则返回 `unavailable`。目录使用独立、较长 TTL；日线及估值使用短 TTL。

- [ ] **Step 4: 实现目录归并和拼音匹配**

```python
def search(self, query: str) -> list[InstrumentDto]:
    normalized = query.strip().lower()
    local = self.instruments.search_code_name_or_pinyin(normalized)
    return [InstrumentDto.model_validate(row) for row in local]
```

首次目录为空时调用 `provider.search()`，写入 `code`、`name`、`market`、`type` 和 `pinyin_key` 后再执行本地搜索；刷新失败时仍返回已存在本地目录。

- [ ] **Step 5: 运行刷新和目录服务测试**

Run: `python -m pytest backend/tests/test_refresh_service.py -q`

Expected: PASS；覆盖首次成功、有效缓存、强制刷新成功、有缓存失败、无缓存失败和三种检索键。

- [ ] **Step 6: 提交缓存服务**

```bash
git add backend/app/services/catalog.py backend/app/services/refresh.py backend/tests/test_refresh_service.py
git commit -m "feat: add cached market refresh service"
```

### Task 5: 估值可用性、时间序列对齐和统计服务

**Files:**
- Create: `backend/app/services/valuation.py`
- Create: `backend/app/services/analysis.py`
- Create: `backend/tests/test_valuation_service.py`
- Create: `backend/tests/test_analysis_service.py`

**Interfaces:**
- Consumes: Task 1 契约和 Task 2 按日期范围读取的观测仓储。
- Produces `ValuationService.evaluate(instrument, metric, observations) -> MetricEvaluation`，含 `available`、`reason`、`current_value`、`percentile`、`mean`、`sample_stddev`。
- Produces `AnalysisService.get(request: AnalysisRequestDto) -> AnalysisResponseDto`，返回按周期聚合并与价格对齐的 `ChartPointDto`。

- [ ] **Step 1: 写出统计、日期对齐和不可用口径的失败测试**

```python
def test_percentile_and_sample_standard_deviation_use_valid_observations() -> None:
    evaluation = service.evaluate(index, Metric.PE, observations([4.0, 6.0, 8.0]))
    assert evaluation.current_value == 8.0
    assert evaluation.percentile == pytest.approx(1.0)
    assert evaluation.sample_stddev == pytest.approx(2.0)

def test_etf_without_fund_scope_pe_is_unavailable() -> None:
    evaluation = service.evaluate(etf, Metric.PE, tracking_index_only_observations())
    assert evaluation.available is False
    assert evaluation.reason is ErrorCode.NOT_SUPPORTED
```

- [ ] **Step 2: 运行失败测试**

Run: `python -m pytest backend/tests/test_valuation_service.py backend/tests/test_analysis_service.py -q`

Expected: FAIL，提示估值或分析服务尚不存在。

- [ ] **Step 3: 实现口径过滤和统计计算**

```python
def _valid_values(self, instrument: Instrument, metric: Metric, points: list[Observation]) -> list[Observation]:
    return [p for p in points if math.isfinite(p.value) and self._allows(instrument, metric, p.scope)]

def _percentile(values: list[float], current: float) -> float:
    return sum(value <= current for value in values) / len(values)

def _sample_stddev(values: list[float]) -> float:
    return statistics.stdev(values)
```

个股 `Metric.PE` 仅保留 `value > 0` 且 `scope="positive_earnings"` 的点；ETF 对 PE/PB 只允许 `scope="fund"`；不足两个有效点返回 `INSUFFICIENT_DATA`。

- [ ] **Step 4: 实现范围过滤、周期聚合和价格对齐**

```python
def aggregate(points: list[Observation], period: Literal["day", "week", "month"]) -> list[Observation]:
    buckets: dict[date, Observation] = {}
    for point in points:
        buckets[bucket_start(point.observed_on, period)] = point
    return [buckets[key] for key in sorted(buckets)]
```

以每个桶中最新观测作为该周期值；每个 `ChartPointDto` 包含日期、可选 `valuation`、可选 `price` 和 `scope`，不得用前端补齐缺失估值。覆盖范围取实际有效日期与数量。

- [ ] **Step 5: 运行分析单元测试**

Run: `python -m pytest backend/tests/test_valuation_service.py backend/tests/test_analysis_service.py -q`

Expected: PASS；覆盖空/非有限过滤、最新当前值、百分位、样本标准差、日/周/月、日期错位、负盈利 PE、ETF 口径和样本不足。

- [ ] **Step 6: 提交分析内核**

```bash
git add backend/app/services/valuation.py backend/app/services/analysis.py backend/tests/test_valuation_service.py backend/tests/test_analysis_service.py
git commit -m "feat: add valuation analysis calculations"
```

### Task 6: FastAPI 检索、刷新、偏好和分析端点

**Files:**
- Create: `backend/app/api/dependencies.py`
- Create: `backend/app/api/instruments.py`
- Create: `backend/app/api/analysis.py`
- Create: `backend/app/api/preferences.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_api.py`

**Interfaces:**
- Consumes: Tasks 4-5 的服务；HTTP 契约：`GET /api/instruments/search?q=`、`POST /api/instruments/{id}/refresh`、`GET /api/analysis/{id}?metric=&range=&period=`、`GET|PUT /api/preferences`。
- Produces可由前端调用的 JSON API；所有业务失败作为标准 DTO 返回而非 AkShare 堆栈文本。

- [ ] **Step 1: 写出 TestClient 端点失败测试**

```python
def test_analysis_returns_stale_data_after_refresh_failure(client, seeded_services) -> None:
    response = client.get("/api/analysis/index-000300?metric=pe&range=3y&period=week")
    assert response.status_code == 200
    assert response.json()["availability"] == "stale"
    assert response.json()["reason"] == "source_unavailable"

def test_preferences_reject_invalid_metric(client) -> None:
    response = client.put("/api/preferences", json={"metric": "ev_ebitda"})
    assert response.status_code == 422
```

- [ ] **Step 2: 运行 API 测试，确认路由不存在**

Run: `python -m pytest backend/tests/test_api.py -q`

Expected: FAIL，至少一个端点为 404 或依赖模块缺失。

- [ ] **Step 3: 实现依赖注入与路由**

```python
@router.get("/analysis/{instrument_id}", response_model=AnalysisResponseDto)
def get_analysis(instrument_id: str, request: Annotated[AnalysisRequestDto, Depends()], service: AnalysisService = Depends(get_analysis_service)) -> AnalysisResponseDto:
    return service.get(request.model_copy(update={"instrument_id": instrument_id}))

@router.post("/instruments/{instrument_id}/refresh", response_model=RefreshOutcomeDto)
def refresh_instrument(instrument_id: str, service: RefreshService = Depends(get_refresh_service)) -> RefreshOutcomeDto:
    return service.refresh(instrument_id, force=True).to_dto()
```

在 `main.py` 注册三个 router、CORS（仅本机 Vite 地址）和应用启动迁移。测试通过依赖覆盖注入夹具提供者，禁止网络访问。

- [ ] **Step 4: 实现单用户偏好读写和输入校验**

```python
class PreferencesDto(BaseModel):
    instrument_id: str | None = Field(default=None, alias="instrumentId")
    metric: Metric = Metric.PE
    range: Literal["3y", "5y", "10y", "all"] = "5y"
    period: Literal["day", "week", "month"] = "week"
    show_reference_lines: bool = Field(default=True, alias="showReferenceLines")
```

`PUT` 成功后回显经 Pydantic 校验的值；只保存 API 已认可的字段。搜索结果必须含 `type`、`availability`、`lastSuccessfulAt`、`source` 和 `coverage`。

- [ ] **Step 5: 运行 API 集成测试**

Run: `python -m pytest backend/tests/test_api.py -q`

Expected: PASS；覆盖三种标的检索、刷新降级、指标/时间/周期切换、日期错位、不可用原因和偏好校验/持久化。

- [ ] **Step 6: 提交 API 层**

```bash
git add backend/app/api backend/app/main.py backend/tests/test_api.py
git commit -m "feat: expose valuation research API"
```

### Task 7: React 应用骨架、搜索和最近标的

**Files:**
- Create: `frontend/src/main.tsx`
- Create: `frontend/src/App.tsx`
- Create: `frontend/src/api/client.ts`
- Create: `frontend/src/features/search/InstrumentSearch.tsx`
- Create: `frontend/src/features/search/RecentInstruments.tsx`
- Create: `frontend/src/features/search/search.test.tsx`
- Create: `frontend/src/styles.css`

**Interfaces:**
- Consumes: Task 6 的 `GET /api/instruments/search`、`GET /api/preferences`、`PUT /api/preferences` 和 Task 1 TypeScript DTO。
- Produces `selectedInstrumentId` 的应用状态；`InstrumentSearch` props 为 `onSelect(instrument: Instrument): void`。

- [ ] **Step 1: 写出搜索、类型标签和空态的失败组件测试**

```tsx
it("selects a typed ETF result and saves the selection", async () => {
  mockSearch([{ id: "etf-510300", code: "510300", name: "沪深300ETF", type: "etf" }]);
  render(<App />);
  await userEvent.type(screen.getByRole("searchbox"), "510300");
  await userEvent.click(await screen.findByText("沪深300ETF"));
  expect(screen.getByText("ETF")).toBeVisible();
  expect(mockPutPreferences).toHaveBeenCalledWith(expect.objectContaining({ instrumentId: "etf-510300" }));
});
```

- [ ] **Step 2: 运行前端测试，确认组件不存在**

Run: `npm --prefix frontend run test -- --run src/features/search/search.test.tsx`

Expected: FAIL，提示 `App` 或搜索组件不存在。

- [ ] **Step 3: 实现类型安全 API 客户端与查询根**

```ts
export async function searchInstruments(query: string): Promise<Instrument[]> {
  return request(`/api/instruments/search?q=${encodeURIComponent(query)}`);
}
export async function savePreferences(value: Preferences): Promise<Preferences> {
  return request("/api/preferences", { method: "PUT", body: JSON.stringify(value) });
}
```

在 `main.tsx` 放置 `QueryClientProvider`；`App` 先加载偏好，若有 `instrumentId` 则恢复最近选择。API 错误显示为可恢复的本地请求状态，不作出“数据已更新”的断言。

- [ ] **Step 4: 实现搜索与最近选择交互**

```tsx
<input aria-label="搜索标的" type="search" value={query} onChange={(event) => setQuery(event.target.value)} />
{results.map((item) => <button key={item.id} onClick={() => onSelect(item)}>{item.code} {item.name} <TypeBadge type={item.type} /></button>)}
```

搜索输入去除首尾空白；无匹配显示“未找到匹配标的”，未输入时展示 `RecentInstruments`。样式提供稳定的页面网格、标题区和固定最小图表容器，后续模块不得把页面区段包装成嵌套卡片。

- [ ] **Step 5: 运行前端组件测试**

Run: `npm --prefix frontend run test -- --run src/features/search/search.test.tsx`

Expected: PASS；覆盖指数、ETF、个股类型标签、代码搜索、名称搜索、无结果和最近选择恢复。

- [ ] **Step 6: 提交搜索界面**

```bash
git add frontend/src
git commit -m "feat: add instrument search interface"
```

### Task 8: 分析控制、有效偏好和手动刷新

**Files:**
- Create: `frontend/src/features/controls/AnalysisControls.tsx`
- Create: `frontend/src/features/controls/controls.test.tsx`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/api/client.ts`

**Interfaces:**
- Consumes: Task 6 `GET /api/analysis/{id}`、`POST /api/instruments/{id}/refresh`、偏好 API；Task 7 的 `selectedInstrumentId`。
- Produces `AnalysisOptions`：`metric`、`range`、`period`、`showReferenceLines`、`opportunityValue?`、`dangerValue?`；只在后端确认成功时保存。

- [ ] **Step 1: 写控制值、刷新中状态及偏好持久化的失败测试**

```tsx
it("does not persist an invalid threshold and keeps data readable while refreshes", async () => {
  render(<AnalysisControls instrumentId="index-000300" options={defaults} />);
  await userEvent.clear(screen.getByLabelText("机会值"));
  await userEvent.type(screen.getByLabelText("机会值"), "not-a-number");
  expect(mockPutPreferences).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "刷新数据" }));
  expect(screen.getByRole("button", { name: "刷新中" })).toBeDisabled();
});
```

- [ ] **Step 2: 运行失败组件测试**

Run: `npm --prefix frontend run test -- --run src/features/controls/controls.test.tsx`

Expected: FAIL，提示控制组件尚不存在。

- [ ] **Step 3: 实现分段控件和数值校验**

```tsx
const finiteOrUndefined = (value: string): number | undefined => {
  if (value.trim() === "") return undefined;
  const numberValue = Number(value);
  return Number.isFinite(numberValue) ? numberValue : undefined;
};
```

使用按钮组切换 `PE`、`PB`、`股息率`，下拉框选择 `3y`/`5y`/`10y`/`all` 和 `day`/`week`/`month`，复选框切换参考线。机会/危险值只接受有限数；危险值小于机会值时在控件旁显示字段错误且不保存。

- [ ] **Step 4: 实现查询、刷新和后端确认后持久化**

```ts
const analysisQuery = useQuery({ queryKey: ["analysis", instrumentId, options], queryFn: () => getAnalysis(instrumentId, options) });
const refresh = useMutation({ mutationFn: () => refreshInstrument(instrumentId), onSuccess: () => queryClient.invalidateQueries({ queryKey: ["analysis", instrumentId] }) });
```

分析请求变化时携带完整选项；仅当新分析响应有效且偏好 PUT 成功后更新最近有效偏好。刷新 mutation 进行时保持上一次 `analysisQuery.data` 供图表读取。

- [ ] **Step 5: 运行控制组件测试**

Run: `npm --prefix frontend run test -- --run src/features/controls/controls.test.tsx`

Expected: PASS；覆盖指标、范围、周期、参考线、无效阈值、刷新禁用、保留数据和成功保存。

- [ ] **Step 6: 提交分析控制**

```bash
git add frontend/src/features/controls frontend/src/App.tsx frontend/src/api/client.ts
git commit -m "feat: add persisted analysis controls"
```

### Task 9: ECharts 双轴图、统计摘要和数据状态

**Files:**
- Create: `frontend/src/features/analysis/ValuationChart.tsx`
- Create: `frontend/src/features/analysis/StatisticsPanel.tsx`
- Create: `frontend/src/features/analysis/DataStatus.tsx`
- Create: `frontend/src/features/analysis/analysis.test.tsx`
- Modify: `frontend/src/App.tsx`
- Modify: `frontend/src/styles.css`

**Interfaces:**
- Consumes: Task 1 `AnalysisResponse`、Task 8 `AnalysisOptions`。
- Produces `ValuationChart({ analysis, options })` 和固定高度容器；估值不可用时仍调用价格序列配置，并由 `DataStatus` 显示 `reason`。

- [ ] **Step 1: 写出图表选项、不可用估值与过期状态的失败测试**

```tsx
it("uses separate axes and leaves price visible when PE is unavailable", () => {
  render(<ValuationChart analysis={unavailablePeAnalysis} options={defaults} />);
  const option = getLastEchartsOption();
  expect(option.yAxis).toHaveLength(2);
  expect(option.series.find((series) => series.name === "价格").yAxisIndex).toBe(1);
  expect(option.series.some((series) => series.name === "PE")).toBe(false);
  expect(screen.getByText("PE 数据不可用")).toBeVisible();
});
```

- [ ] **Step 2: 运行失败组件测试**

Run: `npm --prefix frontend run test -- --run src/features/analysis/analysis.test.tsx`

Expected: FAIL，提示图表或摘要组件不存在。

- [ ] **Step 3: 实现只消费后端对齐点的 ECharts 选项构建器**

```ts
const option: EChartsOption = {
  xAxis: { type: "time" },
  yAxis: [{ type: "value", name: metricLabel }, { type: "value", name: priceLabel }],
  dataZoom: [{ type: "inside" }, { type: "slider" }],
  toolbox: { feature: { saveAsImage: { name: "valuation-research" } } },
  series: [valuationSeries, priceSeries, meanLine, opportunityLine, dangerLine].filter(Boolean),
};
```

估值、均值、机会值、危险值均用左轴；价格/点位仅用右轴。只读取 `analysis.series`，不在浏览器聚合、对齐或重新计算均值/分位。图例可辨识所有显示序列。

- [ ] **Step 4: 实现摘要和状态呈现**

```tsx
<dl><dt>当前值</dt><dd>{formatStatistic(stat.currentValue)}</dd><dt>历史分位</dt><dd>{formatPercent(stat.percentile)}</dd><dt>均值</dt><dd>{formatStatistic(stat.mean)}</dd><dt>标准差</dt><dd>{formatStatistic(stat.sampleStddev)}</dd></dl>
```

`DataStatus` 始终显示来源、覆盖范围、最后成功时间；`stale` 显示“使用缓存数据，刷新未成功”，`unavailable` 显示由错误码映射的中文原因。加载时保留 `min-height: 420px`，不可用估值显示原因同时保留价格图。

- [ ] **Step 5: 运行图表与状态组件测试**

Run: `npm --prefix frontend run test -- --run src/features/analysis/analysis.test.tsx`

Expected: PASS；覆盖双 Y 轴、图例、缩放、导出配置、参考线开关、统计值、`stale` 更新时间和 ETF/负盈利 PE 不可用但价格可见。

- [ ] **Step 6: 提交图表和状态界面**

```bash
git add frontend/src/features/analysis frontend/src/App.tsx frontend/src/styles.css
git commit -m "feat: render valuation analysis chart"
```

### Task 10: 本地启动、浏览器验收与交付文档

**Files:**
- Create: `scripts/dev.ps1`
- Create: `frontend/e2e/valuation-research.spec.ts`
- Create: `frontend/playwright.config.ts`
- Create: `README.md`
- Modify: `backend/pyproject.toml`
- Modify: `frontend/package.json`

**Interfaces:**
- Consumes: Tasks 1-9 的后端和前端入口。
- Produces `powershell -ExecutionPolicy Bypass -File scripts/dev.ps1`，同时启动 Uvicorn 和 Vite；Playwright 可用固定 API 夹具完成浏览器验收。

- [ ] **Step 1: 写浏览器验收场景**

```ts
test("searches an ETF, handles unavailable valuation, and exports a chart", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("searchbox", { name: "搜索标的" }).fill("510300");
  await page.getByText("沪深300ETF").click();
  await expect(page.getByText("ETF")).toBeVisible();
  await expect(page.getByText("PE 数据不可用")).toBeVisible();
  await expect(page.getByText("价格")).toBeVisible();
  await expect(page.getByLabel("导出图片")).toBeVisible();
});
```

再增加指数正常估值、个股负盈利 PE、过期缓存、范围/周期/阈值切换、最近标的恢复五个独立测试；路由到固定 JSON 夹具或启动带依赖覆盖的测试 API，禁止 Playwright 访问真实 AkShare。

- [ ] **Step 2: 运行端到端测试，确认其在交付前失败或缺少配置**

Run: `npm --prefix frontend run e2e`

Expected: FAIL，直到 Playwright 配置、测试服务和界面选择器完善。

- [ ] **Step 3: 编写跨进程启动脚本和测试命令**

```powershell
$backend = Start-Process python -ArgumentList '-m','uvicorn','app.main:app','--app-dir','backend','--port','8000' -PassThru
$frontend = Start-Process npm -ArgumentList '--prefix','frontend','run','dev','--','--host','127.0.0.1','--port','5173' -PassThru
Write-Host 'Open http://127.0.0.1:5173'
Wait-Process -Id $backend.Id, $frontend.Id
```

脚本使用 `try/finally` 在任一进程退出后停止另一个进程；`vite.config.ts` 代理 `/api` 到 `http://127.0.0.1:8000`。包脚本提供 `lint`、`typecheck`、`test`、`e2e`。

- [ ] **Step 4: 编写实际使用说明**

README 必须给出 Python/Node 前置版本、依赖安装、首次迁移/启动、`VALUATION_DB_PATH` 数据库存放位置、备份 SQLite 文件的方式、AkShare 上游可能限流或变更口径、缓存及 `stale` 的含义。明确列出不支持登录、下单、投资建议；说明 ETF 跟踪指数估值不会伪装为基金估值。

- [ ] **Step 5: 运行完整质量门禁**

Run: `python -m pytest backend/tests -q; npm --prefix frontend run lint; npm --prefix frontend run typecheck; npm --prefix frontend run test -- --run; npm --prefix frontend run e2e`

Expected: 全部 PASS；记录每个命令的实际通过数量/结果到提交说明或 `docs/superpowers/reports/2026-08-13-valuation-research-tool-verification.md`。

- [ ] **Step 6: 验证本地故障流程和提交交付物**

Run: `powershell -ExecutionPolicy Bypass -File scripts/dev.ps1`

Expected: 空数据库启动后可搜索并刷新；已有缓存启动后无需网络仍显示数据；将测试提供者配置为 `source_unavailable` 后，手动刷新保留旧图并显示 `stale`；无缓存时显示 `unavailable`。

```bash
git add scripts/dev.ps1 frontend/e2e frontend/playwright.config.ts README.md docs/superpowers/reports backend/pyproject.toml frontend/package.json
git commit -m "docs: complete local valuation tool delivery"
```

## 覆盖自检

| OpenSpec tasks.md 项目 | 计划任务 |
| --- | --- |
| 1.1-1.3 项目、迁移、契约 | Task 1-2 |
| 2.1-2.4 AkShare、映射、缓存与夹具 | Task 3-4 |
| 3.1-3.6 检索、偏好、分析、统计和 API 测试 | Task 4-6 |
| 4.1-4.5 搜索、控制、图表、状态和界面验证 | Task 7-9 与 Task 10 |
| 5.1-5.3 本地故障流程、说明和质量门禁 | Task 10 |

已检查：计划没有 `TBD`、`TODO`、`implement later`、`fill in details`、`Add appropriate error handling` 或 `Write tests for the above` 等占位语；后续任务引用的接口均在前置任务的 Interfaces 中定义。

## 执行交接

Plan complete and saved to `docs/superpowers/plans/2026-08-13-valuation-research-tool.md`. Two execution options:

1. Subagent-Driven (recommended) - I dispatch a fresh subagent per task, review between tasks, fast iteration.
2. Inline Execution - Execute tasks in this session using `executing-plans`, batch execution with checkpoints.

`base-ref` 已记录为 `unavailable-no-git-repository`，因为 `E:\myFile\myProject\stock` 当前不存在 `.git`，`git rev-parse HEAD` 返回“not a git repository”。初始化或恢复 Git 仓库后，应在开始 Task 1 前将该字段替换为实际 HEAD 提交哈希。
