-- 004_job_detail.sql
-- 列表页只给 6 维的证据，剩下 4 维（WLB、团队资源、公司稳定性、行业）必须进详情页。
-- 这里存详情页专属字段，detail_fetched_at 为空表示「还没抓过详情」。

ALTER TABLE job ADD COLUMN company_size TEXT;       -- 100-499人 / 20-99人
ALTER TABLE job ADD COLUMN company_stage TEXT;      -- 未融资 / A轮 / 已上市
ALTER TABLE job ADD COLUMN company_industry TEXT;   -- 计算机软件
ALTER TABLE job ADD COLUMN company_intro TEXT;      -- 公司介绍正文
ALTER TABLE job ADD COLUMN welfare TEXT;            -- 福利标签，JSON 数组
ALTER TABLE job ADD COLUMN address TEXT;            -- 工作地址（比"渝中区"更细）
ALTER TABLE job ADD COLUMN detail_fetched_at TEXT;  -- 详情抓取时间

CREATE INDEX IF NOT EXISTS idx_job_detail_pending ON job (detail_fetched_at, id);