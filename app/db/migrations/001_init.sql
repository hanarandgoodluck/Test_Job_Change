-- 001_init.sql · 择栖本地版初始结构
-- 时间统一存 TEXT（'YYYY-MM-DD HH:MM:SS'，本地时区），避免 SQLite 时区陷阱

-- ============ 岗位 ============

CREATE TABLE IF NOT EXISTS job (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  platform          TEXT    NOT NULL,
  platform_job_id   TEXT    NOT NULL,
  url               TEXT    NOT NULL DEFAULT '',
  title             TEXT    NOT NULL,
  company           TEXT    NOT NULL DEFAULT '',
  company_key       TEXT    NOT NULL DEFAULT '',
  salary_min        INTEGER,
  salary_max        INTEGER,
  salary_months     INTEGER DEFAULT 12,
  city              TEXT,
  district          TEXT,
  lng               REAL,
  lat               REAL,
  exp_req           TEXT,
  edu_req           TEXT,
  skills            TEXT,
  jd_text           TEXT,
  publish_at        TEXT,
  first_seen_at     TEXT    NOT NULL,
  last_seen_at      TEXT    NOT NULL,
  is_active         INTEGER NOT NULL DEFAULT 1,
  raw_hash          TEXT,
  content_hash      TEXT,
  created_at        TEXT    NOT NULL,
  updated_at        TEXT    NOT NULL,
  UNIQUE (platform, platform_job_id)
);
CREATE INDEX IF NOT EXISTS idx_job_city       ON job (city, is_active);
CREATE INDEX IF NOT EXISTS idx_job_company    ON job (company_key);
CREATE INDEX IF NOT EXISTS idx_job_first_seen ON job (first_seen_at DESC);

-- 原始快照：平台改版排查用，保留 7 天
CREATE TABLE IF NOT EXISTS job_raw (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  platform    TEXT NOT NULL,
  job_ref     TEXT NOT NULL,
  html_json   TEXT NOT NULL,
  captured_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_job_raw_ref ON job_raw (platform, job_ref);
CREATE INDEX IF NOT EXISTS idx_job_raw_at  ON job_raw (captured_at);

-- 跨平台重复岗位归组
CREATE TABLE IF NOT EXISTS job_dup_group (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  group_key       TEXT NOT NULL,
  job_id          INTEGER NOT NULL,
  is_primary      INTEGER NOT NULL DEFAULT 0,
  created_at      TEXT NOT NULL,
  UNIQUE (group_key, job_id)
);
CREATE INDEX IF NOT EXISTS idx_dup_key ON job_dup_group (group_key);

-- ============ 求职方向与简历 ============

CREATE TABLE IF NOT EXISTS job_track (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  name          TEXT    NOT NULL,
  city          TEXT,
  keyword       TEXT,
  salary_floor  INTEGER,
  weights       TEXT,
  axis_ratio    REAL    DEFAULT 0.5,
  redlines      TEXT,
  resume_id     INTEGER,
  is_active     INTEGER NOT NULL DEFAULT 1,
  created_at    TEXT    NOT NULL,
  updated_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS resume (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  name           TEXT    NOT NULL,
  raw_text       TEXT,
  sanitized_text TEXT,
  profile        TEXT,
  is_master      INTEGER NOT NULL DEFAULT 0,
  created_at     TEXT    NOT NULL,
  updated_at     TEXT    NOT NULL
);

-- ============ 评分 ============

CREATE TABLE IF NOT EXISTS job_score (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id        INTEGER NOT NULL,
  track_id      INTEGER NOT NULL,
  total         REAL    NOT NULL DEFAULT 0,
  grade         TEXT    NOT NULL DEFAULT 'D',
  axis_a        REAL,
  axis_b        REAL,
  penalty       REAL    DEFAULT 0,
  dims          TEXT,
  evidence_rate REAL,
  computed_at   TEXT    NOT NULL,
  UNIQUE (job_id, track_id)
);
CREATE INDEX IF NOT EXISTS idx_score_track ON job_score (track_id, total DESC);

CREATE TABLE IF NOT EXISTS job_score_history (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id      INTEGER NOT NULL,
  track_id    INTEGER NOT NULL,
  total       REAL,
  grade       TEXT,
  dims        TEXT,
  reason      TEXT,
  computed_at TEXT NOT NULL
);

-- ============ 投后：情报 / 漏斗 / Offer ============

CREATE TABLE IF NOT EXISTS intel (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id      INTEGER,
  company_key TEXT,
  kind        TEXT NOT NULL,
  content     TEXT NOT NULL,
  source      TEXT,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_intel_job ON intel (job_id);

CREATE TABLE IF NOT EXISTS application (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id     INTEGER NOT NULL,
  stage      TEXT NOT NULL DEFAULT 'contacted',
  notes      TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS offer (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id           INTEGER NOT NULL,
  cash_total       INTEGER,
  work_days        INTEGER,
  daily_hours      REAL,
  commute_min      INTEGER,
  effective_hourly REAL,
  verdict          TEXT,
  reason           TEXT,
  created_at       TEXT NOT NULL,
  updated_at       TEXT NOT NULL
);

-- ============ 公司背调缓存 ============

CREATE TABLE IF NOT EXISTS company (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  company_key TEXT NOT NULL UNIQUE,
  name        TEXT,
  research    TEXT,
  sources     TEXT,
  researched_at TEXT
);

-- ============ 任务与调度 ============

CREATE TABLE IF NOT EXISTS task (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  type       TEXT    NOT NULL,
  platform   TEXT,
  track_id   INTEGER,
  status     TEXT    NOT NULL DEFAULT 'pending',
  progress   INTEGER NOT NULL DEFAULT 0,
  message    TEXT,
  error      TEXT,
  payload    TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_task_status ON task (status, created_at DESC);

CREATE TABLE IF NOT EXISTS monitor_task (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  platform    TEXT NOT NULL,
  track_id    INTEGER,
  preset      TEXT NOT NULL DEFAULT 'balanced',
  cron        TEXT,
  enabled     INTEGER NOT NULL DEFAULT 0,
  last_run_at TEXT,
  next_run_at TEXT,
  created_at  TEXT NOT NULL,
  updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notify_channel (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  kind       TEXT NOT NULL,
  name       TEXT,
  config     TEXT,
  enabled    INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

-- ============ 设置 ============

CREATE TABLE IF NOT EXISTS app_setting (
  key        TEXT PRIMARY KEY,
  value      TEXT,
  updated_at TEXT NOT NULL
);