"""全局配置。所有路径与运行参数集中在这里，其他模块只读不写。"""

import os
from pathlib import Path

# 项目根目录（app/config.py → app → 根）
BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = Path(os.getenv("ZEQI_DATA_DIR", BASE_DIR / "data"))
DB_PATH = DATA_DIR / "zeqi.db"
LOG_DIR = DATA_DIR / "logs"
BACKUP_DIR = DATA_DIR / "backups"
BROWSER_DIR = DATA_DIR / "browser"
TOKEN_PATH = DATA_DIR / ".token"

MIGRATIONS_DIR = Path(__file__).resolve().parent / "db" / "migrations"
FRONT_DIST = BASE_DIR / "front" / "dist"

# 只绑本机回环，绝不对公网暴露
HOST = os.getenv("ZEQI_HOST", "127.0.0.1")
PORT = int(os.getenv("ZEQI_PORT", "7788"))

APP_NAME = "Test Job Change"
APP_VERSION = "0.1.0"

# 蹲岗调度器默认随应用启动；跑离线自测/脚本时用 ZEQI_NO_SCHEDULER=1 关掉，
# 否则脚本里 create_app() 会顺手开一个定时线程去抢浏览器。
ENABLE_SCHEDULER = os.getenv("ZEQI_NO_SCHEDULER", "") not in ("1", "true", "yes")

# 采集强度三档的默认值（M4 使用）
MONITOR_PRESETS = {
    "conservative": {"list_interval": (8, 15), "detail_budget": 20, "cycle_hours": 6},
    "balanced": {"list_interval": (4, 8), "detail_budget": 50, "cycle_hours": 3},
    "aggressive": {"list_interval": (2, 4), "detail_budget": 100, "cycle_hours": 1},
}


def ensure_dirs() -> None:
    for d in (DATA_DIR, LOG_DIR, BACKUP_DIR, BROWSER_DIR):
        d.mkdir(parents=True, exist_ok=True)