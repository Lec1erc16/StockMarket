-- ============================================================
-- StockMarket 数据库设计 v1.1（日内行情状态机）
-- 兼容 v2.0 负债系统的扩展表与字段已预留（以注释标注）
-- MySQL 8.0.16+（依赖 CHECK 约束生效）
-- ============================================================

DROP DATABASE IF EXISTS stockmarket;
CREATE DATABASE stockmarket DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE stockmarket;

-- ------------------------------------------------------------
-- 1. 系统配置表（含 v2.0 负债参数）
-- ------------------------------------------------------------
CREATE TABLE system_config (
    `key`           VARCHAR(64)   NOT NULL PRIMARY KEY,
    `value`         VARCHAR(255)  NOT NULL,
    `description`   VARCHAR(255)  DEFAULT NULL,
    updated_by      INT           DEFAULT NULL,
    updated_at      DATETIME      DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- v1.0 配置
INSERT INTO system_config(`key`, `value`, `description`) VALUES
('init_cash',         '1000000', '初始资金（元）'),
('bankrupt_threshold','0.50',    '破产阈值（占初始资金比例）'),
('commission_rate',   '0.0003',  '佣金率'),
('commission_min',    '5',       '佣金最低（元）'),
('stamp_duty',        '0.0005',  '印花税率（卖出单边）'),
('daily_limit',       '0.10',    '每日涨跌停幅度'),
('market_start_date', '2026-07-20', '模拟市场起始日期'),
('market_session_seconds', '300', '每个模拟交易日的盘中秒数'),
('market_tick_seconds', '30',    '相邻价格tick的真实间隔秒数'),
('market_ticks_per_day', '10',   '每个交易日的价格演化tick数，不含tick 0'),
('market_close_seconds', '60',   '普通交易日收盘间隔秒数'),
('market_weekend_extra_seconds', '120','周五在普通间隔外增加的周末间隔秒数'),
('market_base_seed',  '20260720','确定性行情基础种子'),
('market_factor_weight', '0.50', '市场因子方差权重'),
('industry_factor_weight', '0.25', '行业因子方差权重'),
('stock_factor_weight', '0.25',  '个股因子方差权重'),
('trading_days_per_year', '252', '模型年化参数换算使用的交易日数');

-- 【v2.0 预留】v1.0 写入但暂不读取
INSERT INTO system_config(`key`, `value`, `description`) VALUES
('max_leverage',          '2.0',  '最高杠杆倍数'),
('margin_call_line',      '1.10', '强平线（维持担保比例）'),
('finance_rate',          '0.06', '融资年化利率'),
('short_rate',            '0.08', '融券年化利率'),
('margin_enabled_global', '0',    '负债功能全局开关');

-- ------------------------------------------------------------
-- 2. 用户表（预留 margin_enabled 负债开关）
-- ------------------------------------------------------------
CREATE TABLE users (
    id              INT           NOT NULL AUTO_INCREMENT PRIMARY KEY,
    username        VARCHAR(50)   NOT NULL UNIQUE,
    pwd_hash        VARCHAR(255)  NOT NULL,
    salt            VARCHAR(64)   NOT NULL COMMENT 'bcrypt逐用户随机盐副本；验证时从pwd_hash自动解析',
    role            ENUM('user','admin') NOT NULL DEFAULT 'user',
    cash            DECIMAL(18,2) NOT NULL DEFAULT 0,
    margin_enabled  TINYINT(1)    NOT NULL DEFAULT 0 COMMENT '[v2.0]是否开启负债，v1.0恒0',
    status          ENUM('ACTIVE','BANKRUPT','DISABLED') NOT NULL DEFAULT 'ACTIVE',
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 3. 股票池
-- ------------------------------------------------------------
CREATE TABLE stocks (
    id              INT           NOT NULL AUTO_INCREMENT PRIMARY KEY,
    code            VARCHAR(16)   NOT NULL UNIQUE,
    name            VARCHAR(50)   NOT NULL,
    market          VARCHAR(16)   NOT NULL DEFAULT 'CN' COMMENT 'CN/US_SIM；US_SIM按模拟人民币和A股规则交易',
    industry        VARCHAR(50)   DEFAULT NULL,
    current_price   DECIMAL(12,2) NOT NULL,
    init_price      DECIMAL(12,2) NOT NULL,
    mu              DECIMAL(8,4)  NOT NULL COMMENT '年化漂移率',
    sigma           DECIMAL(8,4)  NOT NULL COMMENT '年化波动率',
    market_beta     DECIMAL(8,4)  NOT NULL DEFAULT 1 COMMENT '市场因子敏感度',
    industry_beta   DECIMAL(8,4)  NOT NULL DEFAULT 1 COMMENT '行业因子敏感度',
    benchmark_date  DATE          NOT NULL,
    benchmark_open  DECIMAL(12,2) NOT NULL COMMENT '基准日不复权开盘价',
    benchmark_prev_close DECIMAL(12,2) NOT NULL COMMENT '基准日前一交易日不复权收盘价',
    prev_close      DECIMAL(12,2) NOT NULL COMMENT '前收盘价（涨跌停基准）',
    updated_at      DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
) ENGINE=InnoDB;

-- 基准行情来源：东方财富历史日K接口 push2his.eastmoney.com，klt=101，fqt=0（不复权）。
-- 接口模板：https://push2his.eastmoney.com/api/qt/stock/kline/get
--   ?secid={市场.代码}&klt=101&fqt=0&beg=20260717&end=20260720
--   &fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58
-- 核验日期：2026-07-24；benchmark_open 为 2026-07-20 开盘价，
-- benchmark_prev_close 为 2026-07-17 收盘价。美股原始美元价格数字按分取整后
-- 作为模拟人民币价格使用，不代表汇率折算结果。
INSERT INTO stocks(
    code, name, market, industry, current_price, init_price, mu, sigma,
    market_beta, industry_beta, benchmark_date, benchmark_open,
    benchmark_prev_close, prev_close
) VALUES
('600519', '贵州茅台', 'CN', '食品饮料', 1270.00, 1270.00, 0.0800, 0.1800, 0.8500, 1.1000, '2026-07-20', 1270.00, 1253.00, 1253.00),
('600036', '招商银行', 'CN', '银行', 37.95, 37.95, 0.0600, 0.2000, 1.0000, 1.1000, '2026-07-20', 37.95, 38.02, 38.02),
('601318', '中国平安', 'CN', '保险', 50.72, 50.72, 0.0600, 0.2200, 1.0500, 1.1000, '2026-07-20', 50.72, 50.70, 50.70),
('601857', '中国石油', 'CN', '石油石化', 10.37, 10.37, 0.0500, 0.1800, 0.9000, 1.1000, '2026-07-20', 10.37, 10.29, 10.29),
('600900', '长江电力', 'CN', '电力', 27.75, 27.75, 0.0500, 0.1400, 0.7000, 1.0500, '2026-07-20', 27.75, 27.99, 27.99),
('601088', '中国神华', 'CN', '煤炭', 43.90, 43.90, 0.0500, 0.1900, 0.8500, 1.1000, '2026-07-20', 43.90, 43.95, 43.95),
('600276', '恒瑞医药', 'CN', '医药', 52.97, 52.97, 0.1000, 0.2800, 0.9500, 1.1500, '2026-07-20', 52.97, 53.19, 53.19),
('600031', '三一重工', 'CN', '工程机械', 18.65, 18.65, 0.0700, 0.2400, 1.1000, 1.1000, '2026-07-20', 18.65, 18.65, 18.65),
('600309', '万华化学', 'CN', '化工', 70.07, 70.07, 0.0700, 0.2400, 1.0500, 1.1000, '2026-07-20', 70.07, 70.04, 70.04),
('601012', '隆基绿能', 'CN', '光伏', 11.75, 11.75, 0.0900, 0.3600, 1.2000, 1.2000, '2026-07-20', 11.75, 11.75, 11.75),
('601766', '中国中车', 'CN', '轨道交通', 5.68, 5.68, 0.0500, 0.1800, 0.8500, 1.0500, '2026-07-20', 5.68, 5.65, 5.65),
('601919', '中远海控', 'CN', '航运', 14.54, 14.54, 0.0600, 0.3000, 1.0500, 1.2000, '2026-07-20', 14.54, 14.54, 14.54),
('600019', '宝钢股份', 'CN', '钢铁', 5.76, 5.76, 0.0400, 0.1900, 0.9000, 1.1000, '2026-07-20', 5.76, 5.76, 5.76),
('000002', '万科A', 'CN', '房地产', 3.09, 3.09, 0.0300, 0.3200, 1.2000, 1.2000, '2026-07-20', 3.09, 3.10, 3.10),
('000725', '京东方A', 'CN', '面板', 6.15, 6.15, 0.0700, 0.2800, 1.1500, 1.1500, '2026-07-20', 6.15, 6.07, 6.07),
('002594', '比亚迪', 'CN', '新能源汽车', 93.49, 93.49, 0.1200, 0.3400, 1.2500, 1.2000, '2026-07-20', 93.49, 93.47, 93.47),
('300750', '宁德时代', 'CN', '动力电池', 354.00, 354.00, 0.1200, 0.3600, 1.3000, 1.2000, '2026-07-20', 354.00, 360.00, 360.00),
('002415', '海康威视', 'CN', '安防电子', 33.68, 33.68, 0.0800, 0.2600, 1.0500, 1.1000, '2026-07-20', 33.68, 33.15, 33.15),
('300059', '东方财富', 'CN', '金融科技', 19.80, 19.80, 0.1100, 0.3800, 1.3500, 1.1500, '2026-07-20', 19.80, 19.70, 19.70),
('002230', '科大讯飞', 'CN', '人工智能', 40.60, 40.60, 0.1200, 0.4000, 1.3000, 1.2500, '2026-07-20', 40.60, 41.12, 41.12),
('GOOGL', 'Alphabet', 'US_SIM', '互联网', 350.88, 350.88, 0.1200, 0.3000, 1.1500, 1.1500, '2026-07-20', 350.88, 346.77, 346.77),
('MSFT', 'Microsoft', 'US_SIM', '软件与云计算', 391.41, 391.41, 0.1100, 0.2600, 1.1000, 1.1500, '2026-07-20', 391.41, 393.82, 393.82),
('AAPL', 'Apple', 'US_SIM', '消费电子', 333.51, 333.51, 0.1000, 0.2800, 1.1000, 1.1500, '2026-07-20', 333.51, 333.74, 333.74),
('NVDA', 'NVIDIA', 'US_SIM', 'AI芯片', 205.87, 205.87, 0.1500, 0.4500, 1.4000, 1.3000, '2026-07-20', 205.87, 202.81, 202.81);

-- ------------------------------------------------------------
-- 4. 行情（每日开高低收）
-- ------------------------------------------------------------
CREATE TABLE quotes (
    id              BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    stock_id        INT           NOT NULL,
    trade_date      DATE          NOT NULL COMMENT '模拟交易日期',
    open            DECIMAL(12,2) NOT NULL,
    high            DECIMAL(12,2) NOT NULL,
    low             DECIMAL(12,2) NOT NULL,
    close           DECIMAL(12,2) NOT NULL,
    volume          BIGINT        NOT NULL DEFAULT 0,
    tick_count      TINYINT       NOT NULL DEFAULT 0 COMMENT '已完成的演化tick数，不含tick 0',
    status          ENUM('OPEN','CLOSED') NOT NULL DEFAULT 'OPEN',
    opened_at       DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    closed_at       DATETIME(6)   DEFAULT NULL,
    updated_at      DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    UNIQUE KEY uk_stock_date (stock_id, trade_date),
    KEY idx_quotes_date_status (trade_date, status, stock_id),
    CHECK (tick_count BETWEEN 0 AND 10),
    CHECK ((status = 'OPEN' AND closed_at IS NULL)
        OR (status = 'CLOSED' AND tick_count = 10 AND closed_at IS NOT NULL)),
    CHECK (open > 0 AND high >= open AND high >= close AND low <= open AND low <= close AND low > 0),
    CONSTRAINT fk_quotes_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 5. 日内分时行情（tick 0 为开盘点，tick 1~10 为价格演化）
-- ------------------------------------------------------------
CREATE TABLE quote_ticks (
    id              BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    stock_id        INT           NOT NULL,
    trade_date      DATE          NOT NULL,
    tick_no         TINYINT       NOT NULL,
    price           DECIMAL(12,2) NOT NULL,
    limit_state     ENUM('NONE','UP','DOWN') NOT NULL DEFAULT 'NONE',
    occurred_at     DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    UNIQUE KEY uk_tick_stock_date_no (stock_id, trade_date, tick_no),
    KEY idx_tick_date_no_stock (trade_date, tick_no, stock_id),
    CHECK (tick_no BETWEEN 0 AND 10),
    CHECK (price > 0),
    CONSTRAINT fk_tick_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 6. 行情状态机（单例行，数据库为恢复时唯一事实来源）
-- ------------------------------------------------------------
CREATE TABLE market_state (
    id                TINYINT       NOT NULL PRIMARY KEY,
    trade_date        DATE          NOT NULL,
    phase             ENUM('PRE_OPEN','TRADING','CLOSING','CLOSED') NOT NULL,
    run_mode          ENUM('RUNNING','PAUSED') NOT NULL,
    current_tick      TINYINT       NOT NULL DEFAULT 0,
    base_seed         BIGINT        NOT NULL,
    algorithm_version VARCHAR(16)   NOT NULL DEFAULT 'v1',
    generation        INT           NOT NULL DEFAULT 1 COMMENT '当前交易日重跑代次，仅审计使用',
    remaining_wait_ms BIGINT        DEFAULT NULL,
    next_action_at    DATETIME(6)   DEFAULT NULL,
    version           BIGINT        NOT NULL DEFAULT 0,
    updated_at        DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    CHECK (id = 1),
    CHECK (current_tick BETWEEN 0 AND 10),
    CHECK ((phase = 'PRE_OPEN' AND current_tick = 0)
        OR (phase = 'TRADING' AND current_tick BETWEEN 0 AND 9)
        OR (phase IN ('CLOSING','CLOSED') AND current_tick = 10)),
    CHECK (remaining_wait_ms IS NULL OR remaining_wait_ms >= 0)
) ENGINE=InnoDB;

-- next_action_at / remaining_wait_ms 与 phase / run_mode 的组合涉及墙钟时间，
-- 由 MarketEngine 在每次事务及启动恢复时强制校验，数据库只约束非负值。

INSERT INTO market_state(
    id, trade_date, phase, run_mode, current_tick, base_seed,
    algorithm_version, generation, version
) VALUES (1, '2026-07-20', 'PRE_OPEN', 'RUNNING', 0, 20260720, 'v1', 1, 0);

-- ------------------------------------------------------------
-- 7. 持仓表（预留 position_type / loan_amount / interest_accrued）
-- ------------------------------------------------------------
CREATE TABLE positions (
    user_id         INT           NOT NULL,
    stock_id        INT           NOT NULL,
    qty             INT           NOT NULL DEFAULT 0 COMMENT '持仓数量（股）',
    avg_cost        DECIMAL(12,4) NOT NULL DEFAULT 0 COMMENT '持仓均价',
    position_type   ENUM('LONG','FINANCE','SHORT') NOT NULL DEFAULT 'LONG'
                    COMMENT '[v2.0]持仓类型，v1.0恒LONG',
    loan_amount     DECIMAL(18,2) NOT NULL DEFAULT 0
                    COMMENT '[v2.0]融资负债本金，v1.0恒0',
    interest_accrued DECIMAL(18,2) NOT NULL DEFAULT 0
                    COMMENT '[v2.0]累计利息，v1.0恒0',
    updated_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, stock_id, position_type),
    CONSTRAINT fk_pos_user FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT fk_pos_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 8. 委托/成交订单表（v1.0市价即时成交，status恒FILLED）
-- ------------------------------------------------------------
CREATE TABLE orders (
    id              BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id         INT           NOT NULL,
    stock_id        INT           NOT NULL,
    direction       ENUM('BUY','SELL') NOT NULL,
    trade_type      ENUM('CASH','FINANCE','SHORT','LIQUIDATION') NOT NULL DEFAULT 'CASH'
                    COMMENT '[v2.0]交易类型，v1.0恒CASH',
    price           DECIMAL(12,4) NOT NULL,
    qty             INT           NOT NULL,
    fee             DECIMAL(18,2) NOT NULL DEFAULT 0,
    net_amount      DECIMAL(18,2) NOT NULL COMMENT '成交净额',
    status          ENUM('PENDING','FILLED','CANCELLED','REJECTED') NOT NULL DEFAULT 'FILLED',
    trade_date      DATE          NOT NULL COMMENT '成交对应的模拟交易日期',
    tick_no         TINYINT       NOT NULL COMMENT '成交时最新已提交tick',
    created_at      DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_orders_user_date (user_id, trade_date, created_at),
    KEY idx_orders_stock_date_tick (stock_id, trade_date, tick_no),
    CHECK (tick_no BETWEEN 0 AND 10),
    CONSTRAINT fk_ord_user FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT fk_ord_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 9. 交易流水表（预留 total_liabilities）
-- ------------------------------------------------------------
CREATE TABLE trade_log (
    id              BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id         INT           NOT NULL,
    stock_id        INT           NOT NULL,
    direction       ENUM('BUY','SELL') NOT NULL,
    trade_type      ENUM('CASH','FINANCE','SHORT','LIQUIDATION') NOT NULL DEFAULT 'CASH',
    price           DECIMAL(12,4) NOT NULL,
    qty             INT           NOT NULL,
    fee             DECIMAL(18,2) NOT NULL DEFAULT 0,
    net_amount      DECIMAL(18,2) NOT NULL,
    total_assets    DECIMAL(18,2) NOT NULL COMMENT '成交后总资产',
    total_liabilities DECIMAL(18,2) NOT NULL DEFAULT 0
                    COMMENT '[v2.0]成交后总负债，v1.0恒0',
    trade_date      DATE          NOT NULL,
    tick_no         TINYINT       NOT NULL COMMENT '成交时最新已提交tick',
    created_at      DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    KEY idx_trade_log_user_date (user_id, trade_date, created_at),
    KEY idx_trade_log_stock_date_tick (stock_id, trade_date, tick_no),
    CHECK (tick_no BETWEEN 0 AND 10),
    CONSTRAINT fk_tl_user FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT fk_tl_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 10. 破产清算记录表
-- ------------------------------------------------------------
CREATE TABLE liquidations (
    id              BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id         INT           NOT NULL,
    total_assets    DECIMAL(18,2) NOT NULL,
    threshold       DECIMAL(8,4)  NOT NULL COMMENT '触发阈值',
    cash_before     DECIMAL(18,2) NOT NULL COMMENT '清算前现金',
    reason          VARCHAR(50)   NOT NULL COMMENT 'CASH_THRESHOLD / INSOLVENT',
    trade_date      DATE          NOT NULL,
    created_at      DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    UNIQUE KEY uk_liquidation_user_date (user_id, trade_date),
    CONSTRAINT fk_liq_user FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- ============================================================
-- 以下为 v2.0 负债系统扩展表（v1.0 不创建，注释保留）
-- ============================================================

-- 11. 【v2.0】账户级负债为派生值，不创建可写汇总表。
-- 唯一事实来源为 positions.loan_amount / interest_accrued / SHORT qty；
-- AssetCalculator 按需聚合。若后续有性能需求，只允许建立从 positions 派生的
-- 只读 VIEW 或可重建缓存，不得形成第二套可独立写入的负债数据。

-- 12. 【v2.0】每日利息记录表（负债事实来源为 positions 预留字段）
-- CREATE TABLE interest_log (
--     id                BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
--     user_id           INT NOT NULL,
--     stock_id          INT NOT NULL,
--     position_type     ENUM('FINANCE','SHORT') NOT NULL,
--     daily_interest    DECIMAL(18,6) NOT NULL,
--     trade_date        DATE NOT NULL,
--     created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
--     UNIQUE KEY uk_interest_position_date (user_id, stock_id, position_type, trade_date),
--     CONSTRAINT fk_il_user FOREIGN KEY (user_id) REFERENCES users(id),
--     CONSTRAINT fk_il_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
-- ) ENGINE=InnoDB;

-- 13. 【v2.0】强制平仓记录表
-- CREATE TABLE forced_liquidations (
--     id                BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
--     user_id           INT NOT NULL,
--     stock_id          INT NOT NULL,
--     position_type     ENUM('FINANCE','SHORT') NOT NULL,
--     trigger_ratio     DECIMAL(8,4) NOT NULL COMMENT '触发时的维持担保比例',
--     close_price       DECIMAL(12,4) NOT NULL,
--     loss              DECIMAL(18,2) NOT NULL COMMENT '本次强平损失',
--     closed_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
--     CONSTRAINT fk_fl_user FOREIGN KEY (user_id) REFERENCES users(id),
--     CONSTRAINT fk_fl_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
-- ) ENGINE=InnoDB;

-- ============================================================
-- 补充索引
-- ============================================================
CREATE INDEX idx_trade_log_stock ON trade_log(stock_id);
CREATE INDEX idx_orders_user_created ON orders(user_id, created_at);
