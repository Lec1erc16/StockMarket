-- ============================================================
-- StockMarket 数据库设计 v1.0
-- 兼容 v2.0 负债系统的扩展表与字段已预留（以注释标注）
-- MySQL 8.0
-- ============================================================

DROP DATABASE IF EXISTS stockmarket;
CREATE DATABASE stockmarket DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE stockmarket;

-- ------------------------------------------------------------
-- 1. 系统配置表（含 v2.0 负债参数，v1.0 仅读前 6 项）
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
('time_speed',        '60',      '虚拟时间倍速：真实1分钟=1交易日');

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
    code            VARCHAR(10)   NOT NULL UNIQUE,
    name            VARCHAR(50)   NOT NULL,
    industry        VARCHAR(50)   DEFAULT NULL,
    current_price   DECIMAL(12,2) NOT NULL,
    init_price      DECIMAL(12,2) NOT NULL,
    mu              DECIMAL(8,4)  NOT NULL COMMENT '漂移率',
    sigma           DECIMAL(8,4)  NOT NULL COMMENT '波动率',
    prev_close      DECIMAL(12,2) NOT NULL COMMENT '前收盘价（涨跌停基准）',
    updated_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 4. 行情（每日开高低收）
-- ------------------------------------------------------------
CREATE TABLE quotes (
    id              BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    stock_id        INT           NOT NULL,
    trade_date      INT           NOT NULL COMMENT '虚拟交易日序列号',
    open            DECIMAL(12,2) NOT NULL,
    high            DECIMAL(12,2) NOT NULL,
    low             DECIMAL(12,2) NOT NULL,
    close           DECIMAL(12,2) NOT NULL,
    volume          BIGINT        NOT NULL DEFAULT 0,
    UNIQUE KEY uk_stock_date (stock_id, trade_date),
    CONSTRAINT fk_quotes_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 5. 持仓表（预留 position_type / loan_amount / interest_accrued）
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
-- 6. 委托/成交订单表（v1.0市价即时成交，status恒FILLED）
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
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_ord_user FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT fk_ord_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 7. 交易流水表（预留 total_liabilities）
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
    trade_date      INT           NOT NULL,
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_tl_user FOREIGN KEY (user_id) REFERENCES users(id),
    CONSTRAINT fk_tl_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- 8. 破产清算记录表
-- ------------------------------------------------------------
CREATE TABLE liquidations (
    id              BIGINT        NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id         INT           NOT NULL,
    total_assets    DECIMAL(18,2) NOT NULL,
    threshold       DECIMAL(8,4)  NOT NULL COMMENT '触发阈值',
    cash_before     DECIMAL(18,2) NOT NULL COMMENT '清算前现金',
    reason          VARCHAR(50)   NOT NULL COMMENT 'CASH_THRESHOLD / INSOLVENT',
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_liq_user FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

-- ============================================================
-- 以下为 v2.0 负债系统扩展表（v1.0 不创建，注释保留）
-- ============================================================

-- 9. 【v2.0】负债账户汇总表
-- CREATE TABLE margin_accounts (
--     user_id           INT NOT NULL PRIMARY KEY,
--     margin_enabled    TINYINT(1) NOT NULL DEFAULT 1,
--     total_loan        DECIMAL(18,2) NOT NULL DEFAULT 0 COMMENT '融资本金合计',
--     total_short_value DECIMAL(18,2) NOT NULL DEFAULT 0 COMMENT '融券市值合计',
--     margin_ratio      DECIMAL(8,4) GENERATED ALWAYS AS ( ... ) VIRTUAL,
--     updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
--     CONSTRAINT fk_ma_user FOREIGN KEY (user_id) REFERENCES users(id)
-- ) ENGINE=InnoDB;

-- 10. 【v2.0】融资融券明细表
-- CREATE TABLE margin_positions (
--     id                BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
--     user_id           INT NOT NULL,
--     stock_id          INT NOT NULL,
--     type              ENUM('FINANCE','SHORT') NOT NULL,
--     qty               INT NOT NULL,
--     loan_amount       DECIMAL(18,2) NOT NULL,
--     interest_accrued  DECIMAL(18,2) NOT NULL DEFAULT 0,
--     open_price        DECIMAL(12,4) NOT NULL,
--     status            ENUM('OPEN','CLOSED') NOT NULL DEFAULT 'OPEN',
--     opened_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
--     closed_at         DATETIME DEFAULT NULL,
--     CONSTRAINT fk_mp_user FOREIGN KEY (user_id) REFERENCES users(id),
--     CONSTRAINT fk_mp_stock FOREIGN KEY (stock_id) REFERENCES stocks(id)
-- ) ENGINE=InnoDB;

-- 11. 【v2.0】每日利息记录表
-- CREATE TABLE interest_log (
--     id                BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
--     margin_position_id BIGINT NOT NULL,
--     daily_interest    DECIMAL(18,6) NOT NULL,
--     trade_date        INT NOT NULL,
--     created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
--     CONSTRAINT fk_il_pos FOREIGN KEY (margin_position_id) REFERENCES margin_positions(id)
-- ) ENGINE=InnoDB;

-- 12. 【v2.0】强制平仓记录表
-- CREATE TABLE forced_liquidations (
--     id                BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
--     user_id           INT NOT NULL,
--     margin_position_id BIGINT NOT NULL,
--     trigger_ratio     DECIMAL(8,4) NOT NULL COMMENT '触发时的维持担保比例',
--     close_price       DECIMAL(12,4) NOT NULL,
--     loss              DECIMAL(18,2) NOT NULL COMMENT '本次强平损失',
--     closed_at         DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
--     CONSTRAINT fk_fl_user FOREIGN KEY (user_id) REFERENCES users(id),
--     CONSTRAINT fk_fl_pos FOREIGN KEY (margin_position_id) REFERENCES margin_positions(id)
-- ) ENGINE=InnoDB;

-- ============================================================
-- 索引建议
-- ============================================================
-- CREATE INDEX idx_trade_log_user_date ON trade_log(user_id, trade_date);
-- CREATE INDEX idx_trade_log_stock     ON trade_log(stock_id);
-- CREATE INDEX idx_quotes_date         ON quotes(trade_date);
-- CREATE INDEX idx_orders_user        ON orders(user_id, created_at);
