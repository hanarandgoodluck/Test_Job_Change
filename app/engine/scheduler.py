"""蹲岗调度器：一条后台线程 + APScheduler，每 30 秒 tick 一次。

两件事，顺序不能反：
  1. **收尾**：把上一轮投出去的采集任务查一下，跑完了就统计新增、筛评级、推通知
  2. **投递**：到点且额度够的任务，塞进 BrowserWorker 队列

为什么自己不碰浏览器：整个项目只有 BrowserWorker 那一个线程能碰浏览器
（同一个 data/browser profile 不能被两个进程/线程同时打开），蹲岗只是
「按时间往队列里投任务」，所以它跟手动采集天然串行、天然不会互相抢锁。

为什么 tick 用 30 秒：间隔最小档是 30 分钟，30 秒粒度足够；再密就是空转。
"""

from __future__ import annotations

import threading
import traceback
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler

from . import backup, monitor, notify, store

TICK_SECONDS = 30

PLATFORM_LABEL = {"boss": "Boss直聘", "zhaopin": "智联招聘", "job51": "前程无忧", "liepin": "猎聘"}


class MonitorScheduler:
    _instance: "MonitorScheduler | None" = None
    _lock = threading.Lock()

    def __init__(self) -> None:
        self._scheduler: BackgroundScheduler | None = None
        self._last_tick: str | None = None
        self._last_error: str | None = None

    @classmethod
    def instance(cls) -> "MonitorScheduler":
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    # ---------------- 生命周期 ----------------

    def start(self) -> None:
        if self._scheduler and self._scheduler.running:
            return
        self._scheduler = BackgroundScheduler(timezone="Asia/Shanghai", daemon=True)
        self._scheduler.add_job(
            self.tick,
            "interval",
            seconds=TICK_SECONDS,
            id="monitor-tick",
            max_instances=1,
            coalesce=True,
        )
        # 备份跟蹲岗共用一个调度器，但互不干扰：备份挂了不该影响蹲岗，反之亦然
        self._scheduler.add_job(
            self.daily_backup,
            "cron",
            hour=3,
            minute=0,
            id="daily-backup",
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.start()

    def daily_backup(self) -> None:
        try:
            backup.ensure_daily()
        except Exception as exc:  # noqa: BLE001
            # 备份失败要让它在控制台叫一声，但绝不能把调度器掀翻
            print(f"[backup] 定时备份失败：{type(exc).__name__}: {exc}")

    def shutdown(self) -> None:
        if self._scheduler and self._scheduler.running:
            self._scheduler.shutdown(wait=False)
        self._scheduler = None

    def status(self) -> dict:
        return {
            "running": bool(self._scheduler and self._scheduler.running),
            "tick_seconds": TICK_SECONDS,
            "last_tick": self._last_tick,
            "last_error": self._last_error,
        }

    # ---------------- 一次 tick ----------------

    def tick(self) -> dict:
        """一次调度循环。异常一律吞掉并记在 last_error 上——定时线程挂掉就再也不跑了。"""
        result = {"finished": 0, "submitted": 0, "skipped": 0, "error": None}
        try:
            self._collect_finished(result)
            self._submit_due(result)
            self._last_error = None
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._last_error = f"{type(exc).__name__}: {exc}"
            result["error"] = self._last_error
        self._last_tick = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return result

    # ---------------- 收尾 ----------------

    def _collect_finished(self, result: dict) -> None:
        for run in monitor.running_runs():
            task_status = run.get("task_status")
            if task_status in (None, "pending", "running"):
                continue

            task = monitor.get_task(run["task_id"]) or {}
            new_jobs = monitor.jobs_created_since(
                int(run.get("job_floor") or 0),
                run.get("platform") or "",
                run.get("keyword") or "",
            )

            if task_status == "failed":
                message = run.get("task_message") or "采集失败"
                risk = any(k in message for k in ("验证", "登录", "风控"))
                # 冷却和熔断都在 bump_failure 里做，这里只管结果
                state = monitor.bump_failure(run["task_id"], message, risk=risk)
                monitor.finish_run(run["id"], "failed", 0, [], message)
                if state["circuit_open"]:
                    self._notify_circuit(run, message, risk)
                result["finished"] += 1
                continue

            # 成功：筛评级 + 推通知
            min_grade = (task.get("notify_min_grade") or "B").upper()[:1]
            picked = monitor.filter_by_grade(new_jobs, min_grade)
            created = len(new_jobs)
            note = f"新增 {created}"
            monitor.reset_fails(run["task_id"])
            monitor.record_success(run["task_id"], created, created, note)

            if picked:
                title, body = notify.format_jobs_message(
                    picked,
                    task.get("keyword") or "",
                    task.get("city") or "",
                    PLATFORM_LABEL.get(task.get("platform") or "", task.get("platform") or ""),
                )
                results = notify.notify_all(title, body, picked)
                if results:
                    ok = sum(1 for r in results if r.get("ok"))
                    note += f"，推送 {len(picked)} 条（{ok}/{len(results)} 个渠道成功）"
                else:
                    note += f"，够格 {len(picked)} 条但没配通知渠道"

            monitor.finish_run(run["id"], "success", created, picked, note)
            result["finished"] += 1

    def _notify_circuit(self, run: dict, message: str, risk: bool) -> None:
        platform = PLATFORM_LABEL.get(run.get("platform") or "", run.get("platform") or "")
        title = f"蹲岗已停手：{platform} {run.get('keyword') or ''}".strip()
        body = (
            f"原因：{message[:200]}\n"
            f"已自动停用这个任务（连续失败或撞到风控），处理完再点「恢复」。"
        )
        if risk:
            body += f"\n全局冷却 {monitor.RISK_COOLDOWN_MINUTES} 分钟，其它任务也会先等着。"
        notify.notify_all(title, body, [])

    # ---------------- 投递 ----------------

    def _submit_due(self, result: dict) -> None:
        from ..collectors.worker import BrowserWorker  # 延迟导入

        worker = BrowserWorker.instance()
        for task in monitor.due_tasks():
            quota = monitor.quota_state(task)
            if quota["blocked_reason"]:
                monitor.skip_run(task["id"], quota["blocked_reason"])
                result["skipped"] += 1
                continue

            if worker.busy():
                # 有任务在跑（可能是手动采集），这轮先不投，等下一 tick；
                # 不推进 next_run_at，所以不会丢掉这次机会
                continue

            floor = monitor.max_job_id()
            scan_task_id = worker.submit(
                "scan",
                task["platform"],
                {
                    "keyword": task.get("keyword") or "",
                    "city": task.get("city") or "全国",
                    "limit": int(task.get("scan_limit") or 50),
                },
            )
            monitor.mark_scheduled(task["id"], scan_task_id, monitor.next_run_after(task), job_floor=floor)
            result["submitted"] += 1


def start() -> None:
    MonitorScheduler.instance().start()


def status() -> dict:
    return MonitorScheduler.instance().status()