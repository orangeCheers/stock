---
comet_change: build-valuation-research-tool
role: technical-design
canonical_spec: openspec
---

# 本地估值研究工具技术设计

## 1. 架构与进程边界

应用在用户电脑上以两个协作进程运行，由一个开发命令统一启动：Vite 提供 React 单页应用，FastAPI 提供本机 HTTP API。浏览器只处理交互和绘图；所有外部数据访问、SQLite 写入、估值口径与统计计算都在 FastAPI 中执行。

```text
React + ECharts
  search / controls / chart / status
             |
          HTTP JSON
             |
FastAPI application
  routers -> services -> repositories
             |             |
      AkShare adapter     SQLite
```

前后端之间使用版本化的 JSON 数据传输对象，而不是共享数据库访问。这样数据模型变化、缓存行为和统计口径只在后端维护；前端能以加载、有效、过期和不可用等稳定状态渲染。

## 2. 后端模块

### 2.1 API 路由

- `GET /api/instruments/search?q=`：按代码、名称和拼音首字母返回带类型的候选标的。
- `POST /api/instruments/{id}/refresh`：请求刷新目录、价格和可用估值数据；返回刷新结果或保留缓存后的降级状态。
- `GET /api/analysis/{id}`：接收指标、时间范围、周期和参考阈值，返回已对齐的图表序列、统计结果和来源元数据。
- `GET` / `PUT /api/preferences`：读取和保存最近标的、指标、时间范围、周期和参考线偏好。

每个响应都包含 `availability`、`lastSuccessfulAt`、`source`、`coverage` 和可选 `reason`。错误使用稳定的分类，例如 `source_unavailable`、`rate_limited`、`parse_failed`、`not_supported` 与 `insufficient_data`；它们是可显示的领域状态，不直接暴露 AkShare 或上游的原始异常。

### 2.2 数据源适配器

定义 `MarketDataProvider` 契约，输出目录候选、价格序列、净值序列、估值序列和基本面输入。`AkShareProvider` 是首个实现，负责所有 AkShare 调用、字段映射、分页和上游错误转换。服务层不得引用 AkShare 的 DataFrame 或字段名。

每个适配器结果都带：来源名称、来源函数或版本标识、拉取时间、观测频率、原始字段说明和适用的口径。原始响应作为快照保存，标准化对象作为分析查询输入。以后加入需要 API Key 的来源时，只增加新适配器和优先级规则，不改变 API、计算器或表结构。

### 2.3 服务层

- `InstrumentCatalogService`：合并本地目录与适配器发现结果，维护代码、名称、市场、类型和拼音检索键。
- `RefreshService`：判断缓存是否有效，协调请求、验证结果、写入快照与标准化数据，并创建用户可见的刷新状态。
- `AnalysisService`：查询限定范围的数据，按周期聚合，对齐价格与估值日期，并组成图表响应。
- `ValuationService`：判断指标可用性，计算当前值、分位、均值、样本标准差和参考线。
- `PreferenceService`：保存并校验单用户最近一次有效设置。

## 3. SQLite 数据模型

迁移至少创建以下逻辑实体：

| 表 | 关键字段 | 作用 |
| --- | --- | --- |
| `instruments` | id, code, name, pinyin_key, market, type | 标的统一标识与本地检索 |
| `source_snapshots` | id, instrument_id, source, fetched_at, payload, checksum | 原始响应的可追溯缓存 |
| `series_observations` | instrument_id, metric, observed_on, value, source, frequency | 标准化价格、净值、估值和基本面序列 |
| `refresh_states` | instrument_id, source, last_success_at, last_attempt_at, status, error_code | 缓存时效和失败降级状态 |
| `preferences` | key, value, updated_at | 最近标的与图表控制设置 |

`series_observations` 对 `(instrument_id, metric, observed_on, source)` 建立唯一约束。刷新在一个事务内写入快照、替换或合并规范化观测，并在成功后更新 `last_success_at`。失败刷新只更新尝试信息和错误分类，绝不删除最后成功快照或已标准化序列。

## 4. 标的与指标规则

标的类型为 `index`、`etf` 或 `stock`。所有类型都可以有价格或指数点位序列；净值、PE、PB、股息率和基本面输入是可选序列。可用性由“类型允许 + 数据存在 + 口径可信 + 当前范围有足够有效观测”共同决定。

- 指数：优先使用来源给出的历史估值序列；允许展示点位、PE、PB、股息率。
- 个股：价格和基本面可用时展示适用估值。PE 只接受正盈利对应的有效观测；负盈利、零分母或未知口径的 PE 明确标为不可用。
- ETF：默认展示价格和可用净值。只有来源明确提供可信且基金层面适用的估值序列时才展示 PE/PB；跟踪指数估值必须标明“跟踪指数”口径，不能伪装为基金估值。

计算范围内先剔除空值、非有限数、口径不适用值和日期无法解析值。当前值取范围内最新有效观测；百分位定义为不高于当前值的有效观测数除以全部有效观测数；标准差采用样本标准差。若没有当前值或有效样本不足，相关统计返回 `unavailable` 与具体原因，不返回零或占位数。

## 5. 刷新与缓存状态机

首次请求没有缓存时，后端进入 `loading` 并获取数据。成功后进入 `fresh`；有效缓存直接进入 `fresh` 并免除重复请求。用户可手动刷新，刷新过程中现有数据保持可读。

```text
no cache -> loading -> fresh
fresh -> refresh requested -> fresh
fresh -> refresh failed -> stale (last successful cache retained)
no cache -> refresh failed -> unavailable
```

缓存 TTL 按数据类型配置，例如目录较长、日线与估值较短。API 返回的状态独立于 HTTP 成功码：存在旧缓存时刷新失败仍可返回可分析数据和 `stale` 状态；无缓存且失败时返回可渲染的 `unavailable` 响应。前端不根据“请求是否抛异常”猜测数据是否可用。

## 6. 前端界面与状态

页面由搜索栏、选中标的标题、控制条、统计侧栏、图表区和数据状态条组成。控制条支持指标、时间范围、周期、显示均值/参考线、机会值、危险值和刷新命令。控制值在发送请求前校验，并只在后端确认有效后持久化。

图表使用 ECharts：左侧 Y 轴显示估值，右侧 Y 轴显示价格或点位；时间轴共享缩放窗口。估值序列、均值、机会值和危险值使用独立可识别图例；价格曲线不得与估值轴混用。图表接收后端已按选定周期与时间范围对齐的点，避免浏览器重算统计。ECharts 的内置导出能力提供图片导出。

当估值不可用时，仍可显示价格图与数据状态，估值区域改为原因说明。过期缓存用持续可见的更新时间和刷新失败提示表达，不能用正常的“最新”样式掩盖。加载状态保留固定图表尺寸，避免控件和文本跳动。

## 7. 测试策略

### 单元测试

- AkShare 字段映射、日期解析、频率标记和错误分类使用录制的夹具响应。
- 指标可用性、ETF 口径、负盈利 PE、日期对齐、分位、均值、标准差和无数据分支。
- 偏好校验和 API DTO 序列化。

### 集成测试

- SQLite 迁移、唯一约束、事务写入、原始快照保留和查询范围过滤。
- 首次拉取、有效缓存命中、手动刷新成功、刷新失败但有缓存、刷新失败且无缓存。
- FastAPI 路由的检索、分析和偏好端点，并以依赖注入替换真实 AkShare 调用。

### 端到端测试

- 通过搜索选择指数、ETF、个股，并验证清晰类型标签和最近选择恢复。
- 切换指标、时间范围、周期和参考线，验证图表、统计与持久化偏好同步。
- 验证过期缓存和估值不可用时，价格继续显示且原因可见。
- 使用固定 API 夹具验证图表双轴、图例、缩放与图片导出可用。

## 8. 本地运行与交付

项目提供一个跨平台脚本启动 FastAPI 与 Vite，并在本机地址打开浏览器。开发和测试依赖分别锁定在 Python 与 Node 包管理文件中；SQLite 数据文件路径可配置，并在启动说明中明确。应用不上传市场数据、不提供账户、下单或投资建议。

发生升级时，数据库迁移只追加或可逆转换，不破坏现有快照。停止本地服务即为运行层回滚；用户 SQLite 数据库保留，可按备份文件恢复。
