# AGENTS.md — StockMarket 协作开发规范

> 本文件用于让 AI 助手（及新成员）快速了解项目约定，遵循后方可改代码。

## 项目概述
StockMarket 是一个 Web 股票交易模拟器（FastAPI + MySQL，前端规划为 Vue 3 + Element Plus + Nginx），分 v1.0 现金交易与 v2.0 负债系统两阶段。v1.0 已预留 v2.0 扩展点，**改动时务必保持扩展点契约不被破坏**。

## 目录结构
```
src/
  api/        FastAPI 表现层（REST、JWT、WebSocket、Pydantic schemas）
  services/   业务逻辑（含 v2.0 扩展点：AssetCalculator/LiquidationPolicy/close_hooks）
  dao/        数据访问（pymysql 仓储）
  models/     数据实体（DTO，仅承载数据）
  config/    配置
  utils/     工具
tests/       单元测试
docs/        文档（需求/架构/接口/数据库/分工/金融知识手册）
main.py      入口
```

## 分层规则（强制）
- API routers 禁止编写 SQL；通过 services 执行业务，通过 deps/dao 读取纯查询数据。
- services 层通过 dao 访问数据库，不感知 SQL 细节。
- models 层无业务逻辑、无数据库访问。
- API 契约使用 `src/api/schemas/` 中的 Pydantic 模型，不直接返回密码哈希、salt 等内部字段。

## 金融精度（强制）
- 金额一律使用 `Decimal`，**禁止 float 参与资金运算**。
- 价格按分取整（`quantize(Decimal("0.01"))`）。
- PR 评审必查浮点参与资金运算，一律打回。

## v2.0 扩展点契约（不可破坏）
- `AssetCalculator.total_liabilities()` v1.0 必须返回 `Decimal(0)`；`margin_ratio()` 返回 `None`。
- `LiquidationPolicy` 工厂按 `user.margin_enabled` 选择策略，v1.0 该字段恒 0。
- `close_hooks.hook_interest_accrual / hook_margin_call` v1.0 必须保持 no-op。
- `TradeCommand.trade_type` v1.0 恒 `CASH`。
- `system_config` 表中 v2.0 键值已预写入，v1.0 不读取。
- `users / positions / trade_log` 表的 v2.0 预留字段（`margin_enabled` / `position_type` / `loan_amount` / `interest_accrued` / `total_liabilities` / `trade_type`）v1.0 必须保持默认值。

## 编码规范
- Python 3.10+ 语法（`X | None` 类型注解）。
- 不加无意义注释；公共接口写 docstring。
- 异常：services 层抛业务异常，API 层转换为统一 HTTP 错误响应，禁止吞没。
- 行情线程通过 `event_callback` 与 WebSocket Hub 通信；跨线程进入 asyncio 必须使用线程安全调度。
- JWT 密钥必须从 `STOCKMARKET_JWT_SECRET` 读取，禁止硬编码或提交 `.env`。
- 密码预哈希密钥只允许读取 `STOCKMARKET_JWT_SECRET`；随后必须继续使用 bcrypt 逐用户随机盐。修改 JWT 密钥会使已有密码无法验证。
- 开发期允许跨域；生产期必须配置明确来源并通过 Nginx 使用 HTTPS/WSS。

## 测试要求
核心纯逻辑必须有单元测试：
- `FeeCalculator`（佣金/印花税/最低 5 元）
- 三因子行情模型（确定性市场/行业/个股因子、价格为正、按分取整）
- 日内行情状态机（tick 0 开盘、tick 10 收盘、周末日历、暂停/恢复）
- 行情事务与恢复（全市场 tick 原子提交、盘中重跑、收盘只提交一次）
- `CashAccountPolicy.check_bankruptcy / liquidate`（破产阈值）
- `AssetCalculator`（总资产/总负债=0/margin_ratio=None）

运行：`pytest tests/`

## 数据库变更
- 统一由架构师维护 `docs/数据库设计.sql`。
- 任何建表/改表需先更新该文件并 review，再在代码中使用。
- 启动前需先执行 `docs/数据库设计.sql` 初始化。

## Git 约定
- 分支：`main`（受保护）/ `dev` / `feat/<模块>`
- 提交信息：`<type>: <subject>`（feat / fix / docs / test / refactor）
- 不提交数据库密码、`.env` 等敏感信息。
- 默认不自动提交，需用户明确要求。

## 启动方式
```
pip install -r requirements.txt
# 先执行 docs/数据库设计.sql 建库
python main.py
```
