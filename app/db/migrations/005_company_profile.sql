-- 005_company_profile.sql
-- 公司主页补全。列表页/详情页只能看到「规模 · 融资 · 行业」三个词，
-- 公司主页还能拿到工商信息（成立时间、注册资本、经营状态）和在招职位数，
-- 这些才是判断「这家公司靠不靠得住」的硬证据。

ALTER TABLE job ADD COLUMN company_url TEXT;

ALTER TABLE company ADD COLUMN url TEXT;
ALTER TABLE company ADD COLUMN size TEXT;
ALTER TABLE company ADD COLUMN stage TEXT;
ALTER TABLE company ADD COLUMN industry TEXT;
ALTER TABLE company ADD COLUMN intro TEXT;
ALTER TABLE company ADD COLUMN address TEXT;
ALTER TABLE company ADD COLUMN founded TEXT;        -- 成立时间 2016-08-16
ALTER TABLE company ADD COLUMN capital TEXT;        -- 注册资本
ALTER TABLE company ADD COLUMN biz_status TEXT;     -- 经营状态：存续 / 注销
ALTER TABLE company ADD COLUMN biz_type TEXT;       -- 企业类型
ALTER TABLE company ADD COLUMN legal_person TEXT;
ALTER TABLE company ADD COLUMN job_count INTEGER;   -- 在招职位数
ALTER TABLE company ADD COLUMN boss_count INTEGER;  -- 在招 BOSS 数
ALTER TABLE company ADD COLUMN enriched_at TEXT;
ALTER TABLE company ADD COLUMN failed_reason TEXT;

CREATE INDEX IF NOT EXISTS idx_company_key ON company (company_key);
CREATE INDEX IF NOT EXISTS idx_job_company_key ON job (company_key);