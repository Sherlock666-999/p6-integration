-- 包你發台股網 | 實績正式服務專用庫 | MySQL 8.4
-- 在獨立的本機 MySQL 實例核對主機、連接埠及建置帳號後，由管理者執行一次：
-- CREATE DATABASE twstock_core CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
-- 只在此空庫依序匯入 schema.sql。若已存在同名資料表，請停止並檢查。
-- 匯入工具請設定遇錯停止。此檔不移除或重建既有物件。所有時間均採台北當地時間。
SET NAMES utf8mb4;
USE twstock_core;

CREATE TABLE stocks (
    stock_id VARCHAR(10) NOT NULL COMMENT '股票代號，保留前導零',
    name VARCHAR(40) NOT NULL COMMENT '股票簡稱',
    market VARCHAR(20) NOT NULL COMMENT '交易市場',
    industry VARCHAR(40) NOT NULL COMMENT '產業類別',
    full_name VARCHAR(120) NOT NULL COMMENT '公司全名',
    profile VARCHAR(500) NULL COMMENT '公司簡介',
    capital BIGINT UNSIGNED NULL COMMENT '股本，元',
    founded_on DATE NULL COMMENT '設立日期',
    source VARCHAR(48) NOT NULL COMMENT '資料來源',
    PRIMARY KEY (stock_id),
    KEY ix_stocks_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='股票與公司基本資料';

CREATE TABLE daily_prices (
    stock_id VARCHAR(10) NOT NULL COMMENT '股票代號',
    trade_date DATE NOT NULL COMMENT '交易日',
    open_price DECIMAL(12,4) NOT NULL COMMENT '開盤價，元',
    high_price DECIMAL(12,4) NOT NULL COMMENT '最高價，元',
    low_price DECIMAL(12,4) NOT NULL COMMENT '最低價，元',
    close_price DECIMAL(12,4) NOT NULL COMMENT '收盤價，元',
    volume BIGINT UNSIGNED NOT NULL COMMENT '當日成交量，股',
    source VARCHAR(48) NOT NULL COMMENT '資料來源',
    PRIMARY KEY (stock_id, trade_date),
    CONSTRAINT fk_daily_stock FOREIGN KEY (stock_id) REFERENCES stocks (stock_id),
    CONSTRAINT ck_daily_prices CHECK (
        low_price > 0 AND open_price BETWEEN low_price AND high_price
        AND close_price BETWEEN low_price AND high_price
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='每日開高低收與成交量';

CREATE TABLE minute_prices (
    stock_id VARCHAR(10) NOT NULL COMMENT '股票代號',
    bar_time DATETIME NOT NULL COMMENT '來源分鐘時間戳，台北時間',
    open_price DECIMAL(12,4) NOT NULL COMMENT '分鐘開盤價，元',
    high_price DECIMAL(12,4) NOT NULL COMMENT '分鐘最高價，元',
    low_price DECIMAL(12,4) NOT NULL COMMENT '分鐘最低價，元',
    close_price DECIMAL(12,4) NOT NULL COMMENT '分鐘收盤價，元',
    volume BIGINT UNSIGNED NOT NULL COMMENT '該分鐘成交量，股',
    source VARCHAR(48) NOT NULL COMMENT '資料來源',
    PRIMARY KEY (stock_id, bar_time),
    CONSTRAINT fk_minute_stock FOREIGN KEY (stock_id) REFERENCES stocks (stock_id),
    CONSTRAINT ck_minute_prices CHECK (
        low_price > 0 AND open_price BETWEEN low_price AND high_price
        AND close_price BETWEEN low_price AND high_price
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='每分鐘開高低收與成交量';

CREATE TABLE fundamentals (
    stock_id VARCHAR(10) NOT NULL COMMENT '股票代號',
    pe_date DATE NULL COMMENT '本益比基準日',
    valuation_date DATE NULL COMMENT '估值基準日',
    period_end DATE NOT NULL COMMENT '財務資料期末日',
    eps DECIMAL(12,4) NULL COMMENT '每股盈餘，元',
    bvps DECIMAL(12,4) NULL COMMENT '每股淨值，元',
    pe_ratio DECIMAL(12,4) NULL COMMENT '本益比，倍',
    pb_ratio DECIMAL(12,4) NULL COMMENT '股價淨值比，倍',
    dividend_yield DECIMAL(12,4) NULL COMMENT '現金殖利率，百分比',
    gross_margin DECIMAL(12,4) NULL COMMENT '毛利率，百分比',
    net_margin DECIMAL(12,4) NULL COMMENT '稅後淨利率，百分比',
    roe DECIMAL(12,4) NULL COMMENT '股東權益報酬率，百分比',
    source VARCHAR(48) NOT NULL COMMENT '資料來源',
    PRIMARY KEY (stock_id, period_end),
    CONSTRAINT fk_fund_stock FOREIGN KEY (stock_id) REFERENCES stocks (stock_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='各期財務與估值指標';

CREATE TABLE monthly_revenues (
    stock_id VARCHAR(10) NOT NULL COMMENT '股票代號',
    revenue_month DATE NOT NULL COMMENT '營收月份，以當月首日表示',
    revenue BIGINT UNSIGNED NOT NULL COMMENT '月營收，元',
    mom_pct DECIMAL(12,4) NULL COMMENT '較上月增減率，百分比',
    yoy_pct DECIMAL(12,4) NULL COMMENT '較去年同月增減率，百分比',
    source VARCHAR(48) NOT NULL COMMENT '資料來源',
    PRIMARY KEY (stock_id, revenue_month),
    CONSTRAINT fk_revenue_stock FOREIGN KEY (stock_id) REFERENCES stocks (stock_id),
    CONSTRAINT ck_revenue_month CHECK (DAYOFMONTH(revenue_month) = 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='每月營收與成長率';

CREATE TABLE institutional (
    stock_id VARCHAR(10) NOT NULL COMMENT '股票代號',
    trade_date DATE NOT NULL COMMENT '交易日',
    foreign_net BIGINT NULL COMMENT '外資買賣超，股',
    trust_net BIGINT NULL COMMENT '投信買賣超，股',
    dealer_net BIGINT NULL COMMENT '自營商買賣超，股',
    source VARCHAR(48) NOT NULL COMMENT '資料來源',
    PRIMARY KEY (stock_id, trade_date),
    CONSTRAINT fk_institutional_stock FOREIGN KEY (stock_id) REFERENCES stocks (stock_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='三大法人每日買賣超';

CREATE TABLE news (
    id INT UNSIGNED NOT NULL COMMENT '訊息編號',
    stock_id VARCHAR(10) NULL COMMENT '股票代號，國際新聞留空',
    category ENUM('international','company','announcement') NOT NULL COMMENT '國際新聞、個股新聞或公司公告',
    title VARCHAR(160) NOT NULL COMMENT '訊息標題',
    summary VARCHAR(600) NOT NULL COMMENT '訊息摘要',
    link VARCHAR(300) NULL COMMENT '原始出處',
    published_at DATETIME NOT NULL COMMENT '發布時間，台北時間',
    source VARCHAR(48) NOT NULL COMMENT '資料來源',
    PRIMARY KEY (id),
    KEY ix_news_stock_time (stock_id, published_at),
    KEY ix_news_category_time (category, published_at),
    CONSTRAINT fk_news_stock FOREIGN KEY (stock_id) REFERENCES stocks (stock_id),
    CONSTRAINT ck_news_scope CHECK (
        (category = 'international' AND stock_id IS NULL)
        OR (category IN ('company', 'announcement') AND stock_id IS NOT NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='國際新聞、個股新聞與公告';

CREATE TABLE predictions (
    stock_id VARCHAR(10) NOT NULL COMMENT '股票代號',
    as_of DATETIME NOT NULL COMMENT '資料時點，台北時間',
    session_type ENUM('intraday','overnight') NOT NULL COMMENT '盤中或盤後情境',
    target_date DATE NOT NULL COMMENT '預測目標日',
    predicted_open DECIMAL(12,4) NULL COMMENT '預測開盤價，元',
    range_low DECIMAL(22,14) NULL COMMENT '預測區間下限，元',
    range_high DECIMAL(22,14) NULL COMMENT '預測區間上限，元',
    buy_price DECIMAL(12,4) NULL COMMENT '參考買入價，元',
    win_3d DECIMAL(23,20) NULL COMMENT '持有3日獲利機率，小數比率',
    win_5d DECIMAL(23,20) NULL COMMENT '持有5日獲利機率，小數比率',
    return_3d DECIMAL(23,20) NULL COMMENT '持有3日估計報酬率，小數比率',
    return_5d DECIMAL(23,20) NULL COMMENT '持有5日估計報酬率，小數比率',
    touch_prob DECIMAL(23,20) NULL COMMENT '觸及參考價機率，小數比率',
    summary VARCHAR(300) NOT NULL COMMENT '快照摘要',
    source VARCHAR(48) NOT NULL COMMENT '資料來源',
    generated_at DATETIME(6) NOT NULL COMMENT '實際產生時間',
    payload LONGTEXT NOT NULL COMMENT '原模型輸出，保留JSON小數原文',
    CONSTRAINT ck_payload CHECK (JSON_VALID(payload)),
    PRIMARY KEY (stock_id, as_of, session_type),
    CONSTRAINT fk_prediction_stock FOREIGN KEY (stock_id) REFERENCES stocks (stock_id),
    CONSTRAINT ck_prediction_date CHECK (target_date >= DATE(as_of)),
    CONSTRAINT ck_prediction_bounds CHECK (
        range_low <= range_high AND range_low > 0 AND range_high > 0
        AND predicted_open > 0 AND buy_price > 0
    ),
    CONSTRAINT ck_prediction_prob CHECK (
        win_3d BETWEEN 0 AND 1 AND win_5d BETWEEN 0 AND 1
        AND touch_prob BETWEEN 0 AND 1
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci COMMENT='既有模型實際輸出';


CREATE TABLE settlements (
    stock_id VARCHAR(10) NOT NULL,
    as_of DATETIME NOT NULL,
    session_type ENUM('intraday','overnight') NOT NULL,
    horizon INT NOT NULL,
    outcome JSON NOT NULL,
    settled_at DATETIME(6) NOT NULL,
    PRIMARY KEY(stock_id,as_of,session_type,horizon),
    FOREIGN KEY(stock_id,as_of,session_type) REFERENCES predictions(stock_id,as_of,session_type)
);

CREATE TABLE update_log (
    received DATETIME(6) NOT NULL,
    feed VARCHAR(48) NOT NULL,
    result VARCHAR(120) NOT NULL,
    PRIMARY KEY(received,feed)
);
