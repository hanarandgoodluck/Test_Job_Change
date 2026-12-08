-- 003_job_source_keyword.sql
-- 记录这条岗位是用哪个关键词搜出来的：行情按「城市 + 关键词」分组时要用，
-- 否则只能按城市笼统统计，分位数没有意义。

ALTER TABLE job ADD COLUMN source_keyword TEXT;

CREATE INDEX IF NOT EXISTS idx_job_city_keyword ON job (city, source_keyword);