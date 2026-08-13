# Task 1 Report: 工程骨架和稳定领域契约

## 实现

- 新增 FastAPI 后端包、`/api/health` 健康检查和 SQLite URL 配置；`VALUATION_DB_PATH` 默认解析为 `backend/data/valuation.db`。
- 定义后端 `InstrumentType`、`Metric`、`Availability`、`ErrorCode`，以及 `InstrumentDto`、`ObservationDto`、`CoverageDto`、`SourceMetaDto`、`AnalysisResponseDto` 与支持性图表/统计 DTO。
- Pydantic DTO 使用 camelCase JSON 别名，并采用 `date` 与 `datetime`，由 Pydantic 序列化为 ISO-8601 字符串。
- 新增 Vite/TypeScript 测试骨架和镜像 API 类型；前端测试构造全部固定的 Availability、Metric、ErrorCode 字面量。
- 新增最小 `.gitignore` 规则，防止依赖缓存和 Python 字节码进入提交；提交包含 `frontend/package-lock.json` 以固定测试依赖。

## 测试

首轮失败测试：

```text
python -m pytest backend/tests/test_contracts.py -q
ERROR: ModuleNotFoundError: No module named 'app'
```

最终验证：

```text
frontend\\node_modules\\.bin\\tsc.cmd --project frontend\\tsconfig.json --noEmit
exit 0

npm.cmd --prefix frontend run test -- --run src/api/types.test.ts
1 test file passed, 1 test passed

python -m pytest backend/tests/test_contracts.py -q
1 passed
```

附加检查：使用 FastAPI `TestClient` 请求 `/api/health`，响应精确为 `{"status": "ok"}`。

## 改动文件

- `.gitignore`
- `backend/pyproject.toml`
- `backend/app/__init__.py`
- `backend/app/contracts.py`
- `backend/app/config.py`
- `backend/app/main.py`
- `backend/tests/conftest.py`
- `backend/tests/test_contracts.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `frontend/tsconfig.json`
- `frontend/vite.config.ts`
- `frontend/src/api/types.ts`
- `frontend/src/api/types.test.ts`

## 自审

- 后端和前端均包含简报要求的全部枚举字面量。
- `AnalysisResponseDto` 和 `AnalysisResponse` 都包含标准状态元数据、来源、覆盖范围、序列、统计与可选错误原因。
- 所有 API JSON 中的多词字段均使用 camelCase；日期和时间契约为 ISO-8601 字符串。
- 已执行 `git diff --cached --check`，无格式错误；未暂存既有 OpenSpec/Comet 变更或 `node_modules`/`__pycache__`。

## 风险信号

- Python 测试环境发出既有 `pytest-asyncio` 配置弃用警告，与本任务无关。
- 首次沙盒内 npm 安装在 128.9 秒超时；经批准在沙盒外安装成功。npm 提示 `esbuild` 安装脚本未获全局 allow-scripts 批准，但 Vitest 和 TypeScript 编译均已实际通过。
