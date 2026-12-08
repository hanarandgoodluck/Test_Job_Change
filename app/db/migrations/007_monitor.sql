-- M4 蹲岗通知。
-- monitor_task 原来只有 platform/track/cron 这些占位字段，真正跑起来需要的
-- 「搜什么、多久搜一次、一天最多搜几次、什么级别的岗位才值得吵醒你」都不在，
-- 这里补齐；另外加两张表记录「跑过什么」和「推过什么」。

ALTER TABLE monitor_task ADD COLUMN keyword TEXT;
ALTER TABLE monitor_task ADD COLUMN city TEXT;
ALTER TABLE monitor_task ADD COLUMN scan_limit INTEGER DEFAULT 50;
ALTER TABLE monitor_task ADD COLUMN interval_minutes INTEGER DEFAULT 60;
ALTER TABLE monitor_task ADD COLUMN quota_tier TEXT DEFAULT 'standard';
ALTER TABLE monitor_task ADD COLUMN notify_min_grade TEXT DEFAULT 'B';
ALTER TABLE monitor_task ADD COLUMN last_new INTEGER DEFAULT 0;
ALTER TABLE monitor_task ADD COLUMN last_total INTEGER DEFAULT 0;
ALTER TABLE monitor_task ADD COLUMN last_status TEXT;
ALTER TABLE monitor_task ADD COLUMN last_error TEXT;
ALTER TABLE monitor_task ADD COLUMN fail_count INTEGER DEFAULT 0;
ALTER TABLE monitor_task ADD COLUMN circuit_open_at TEXT;
ALTER TABLE monitor_task ADD COLUMN last_task_id INTEGER;

ALTER TABLE notify_channel ADD COLUMN last_sent_at TEXT;
ALTER TABLE notify_channel ADD COLUMN last_error TEXT;

-- 每次蹲岗的运行记录：新增了几条、那几条是什么、为什么跳过
CREATE TABLE IF NOT EXISTS monitor_run (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id INTEGER NOT NULL,
    platform TEXT,
    keyword TEXT,
    city TEXT,
    status TEXT,              -- running / success / failed / skipped
    scan_task_id INTEGER,     -- 对应的采集任务（task 表）
    created INTEGER DEFAULT 0,
    new_jobs TEXT,            -- JSON: [{job_id,title,company,grade,total,salary}]
    message TEXT,
    started_at TEXT,
    finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_monitor_run_task ON monitor_run(task_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_monitor_run_started ON monitor_run(started_at);

-- 推送流水：哪条渠道、推了什么、成没成
CREATE TABLE IF NOT EXISTS notify_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id INTEGER,
    kind TEXT,
    title TEXT,
    body TEXT,
    status TEXT,              -- success / failed
    error TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_notify_log_created ON notify_log(created_at DESC);