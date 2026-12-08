-- Offer 对比（M5）。
-- 原表只有 cash_total / work_days / daily_hours / commute_min 五个数，
-- 但真要比两个 offer，缺的是「月薪 × 几薪」「大小周还是双休」「单程通勤多少」
-- 「试用期打几折」这些能落到日历上的信息。表是空的（0 行），直接重建比
-- 一条条 ALTER 干净。

DROP TABLE IF EXISTS offer;

CREATE TABLE offer (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id            INTEGER,              -- 可选：从岗位库带过来的才填
    company           TEXT NOT NULL,
    title             TEXT,
    city              TEXT,
    base_monthly      INTEGER NOT NULL DEFAULT 0,   -- 月薪（税前）
    months_per_year   INTEGER NOT NULL DEFAULT 12,  -- 几薪：12/13/14/15/16
    bonus_year        INTEGER NOT NULL DEFAULT 0,   -- 年终奖/签字费（额外，不含在几薪里）
    equity_year       INTEGER NOT NULL DEFAULT 0,   -- 股票/期权按年折算
    work_system       TEXT NOT NULL DEFAULT 'double', -- double 双休 / bigsmall 大小周 / single 单休 / sixhalf 5.5天
    overtime_hours    REAL NOT NULL DEFAULT 0,      -- 工作日平均加班（小时/天）
    commute_min       INTEGER NOT NULL DEFAULT 0,   -- 单程通勤（分钟）
    remote_days       INTEGER NOT NULL DEFAULT 0,   -- 每周远程天数
    probation_months  INTEGER NOT NULL DEFAULT 0,   -- 试用期月数
    probation_ratio   REAL NOT NULL DEFAULT 0.8,    -- 试用期工资比例
    status            TEXT NOT NULL DEFAULT 'pending', -- pending / accepted / rejected
    notes             TEXT,
    created_at        TEXT NOT NULL,
    updated_at        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_offer_status ON offer(status, id DESC);