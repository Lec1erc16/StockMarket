# AGENTS.md — StockMarket 协作开发规范

> 本文件用于让 AI 助手（及新成员）快速了解项目约定，遵循后方可改代码。

## 项目概述
StockMarket 是一个股票交易模拟器（Python + MySQL + Tkinter），分 v1.0 现金交易与 v2.0 负债系统两阶段。v1.0 已预留 v2.0 扩展点，**改动时务必保持扩展点契约不被破坏**。

## 目录结构
```
src/
  gui/        Tkinter 界面（仅调用 services）
  services/   业务逻辑（含 v2.0 扩展点：AssetCalculator/LiquidationPolicy/close_hooks）
  dao/        数据访问（pymysql 仓储）
  models/     数据实体（DTO，仅承载数据）
  config/    配置
  utils/     工具
tests/       单元测试
docs/        文档（需求/架构/数据库/分工/金融知识手册）
main.py      入口
```

## 分层规则（强制）
- GUI 层禁止直接 import dao / 操作数据库，只调 services。
- services 层通过 dao 访问数据库，不感知 SQL 细节。
- models 层无业务逻辑、无数据库访问。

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
- 异常：services 层抛业务异常，GUI 层捕获并弹窗，禁止吞没。
- 行情线程与 UI 通过 `queue.Queue` 通信，**禁止跨线程直接操作 Tk 控件**。

## 测试要求
核心纯逻辑必须有单元测试：
- `FeeCalculator`（佣金/印花税/最低 5 元）
- `MarketEngine._gbm_next`（GBM 公式）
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
