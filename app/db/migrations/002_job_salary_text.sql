-- 002_job_salary_text.sql
-- 保留薪资原文（"15-25K·14薪"），便于核对解析结果；解析失败时前端仍能显示原始文本

ALTER TABLE job ADD COLUMN salary_text TEXT;