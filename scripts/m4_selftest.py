"""M4 蹲岗自测（离线，不碰浏览器）。

跑法：
    cd F:\\test\\Test_Job_Change
    .\\.venv\\Scripts\\python.exe scripts\\m4_selftest.py

设计要点：**整个脚本跑在临时数据库上**（临时改 ZEQI_DATA_DIR），
不然创建的任务、运行记录、通知渠道会混进你自己的真实数据里，
清也不好清。测完删掉临时目录即可。
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TMP = Path(tempfile.mkdtemp(prefix="zeqi_m4_"))
os.environ["ZEQI_DATA_DIR"] = str(TMP)
os.environ["ZEQI_NO_SCHEDULER"] = "1"   # 别让自测顺手起定时线程

from app import create_app                # noqa: E402
from app.db import migrate                # noqa: E402
from app.db.conn import connect           # noqa: E402
from app.engine import monitor, notify, scheduler, store  # noqa: E402

PASS = 0
FAIL = 0


def check(name: str, cond, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [ok] {name}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {detail}")


def section(title: str) -> None:
    print(f"\n== {title} ==")


def main() -> int:
    migrate.upgrade()
    app = create_app()
    client = app.test_client()

    # ---------------- 1. 迁移 ----------------
    section("1. 迁移与表结构")
    conn = connect()
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(monitor_task)")}
    for col in ("keyword", "city", "scan_limit", "interval_minutes", "quota_tier",
                "notify_min_grade", "fail_count", "circuit_open_at", "last_task_id"):
        check(f"monitor_task.{col}", col in cols)
    run_cols = {r["name"] for r in conn.execute("PRAGMA table_info(monitor_run)")}
    check("monitor_run.job_floor", "job_floor" in run_cols)
    check("notify_log 存在", bool(conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='notify_log'").fetchone()))
    conn.close()

    # ---------------- 2. 额度 ----------------
    section("2. 三档额度")
    check("三档齐备", set(monitor.QUOTA_TIERS) == {"conservative", "standard", "aggressive"})
    task_id = monitor.create_task({
        "platform": "boss", "keyword": "软件测试", "city": "重庆",
        "quota_tier": "conservative", "interval_minutes": 5, "scan_limit": 30,
        "notify_min_grade": "A",
    })
    task = monitor.get_task(task_id)
    check("间隔被抬到档位下限",
          task["interval_minutes"] == monitor.QUOTA_TIERS["conservative"]["min_interval"],
          f"实际 {task['interval_minutes']}")
    q = monitor.quota_state(task)
    check("初始额度未用", q["used"] == 0 and q["remaining"] == 8, str(q))
    check("初始可跑", q["blocked_reason"] == "", q["blocked_reason"])

    # ---------------- 3. 投递与收尾 ----------------
    section("3. 投递 / 收尾 / 新增水位")
    before = monitor.max_job_id()
    scan_id = store.create_task("scan", "boss", {"keyword": "软件测试", "city": "重庆", "limit": 5})
    run_id = monitor.mark_scheduled(task_id, scan_id, datetime.now() + timedelta(minutes=120), job_floor=before)
    check("run 落库", run_id > 0)
    runs = monitor.running_runs()
    check("running_runs 能看到", any(r["id"] == run_id for r in runs), str(len(runs)))
    check("join 拿到采集任务状态", runs[0]["task_status"] == "pending", runs[0].get("task_status"))

    # 模拟采集写进 3 条新岗位（走真实入库路径 to_job_row，别自己拼列）
    from app.collectors.base import RawJob
    from app.engine.normalize import to_job_row

    for i in range(3):
        raw = RawJob(
            platform="boss", platform_job_id=f"selftest-{i}",
            url=f"https://example.com/job/{i}",
            title=f"软件测试工程师{i}", company="自测公司",
            salary_text="8千-1.2万", city="重庆", district="渝北区",
            exp_req="3-5年", edu_req="本科", tags=["Python", "自动化"],
        )
        store.upsert_job(to_job_row(raw, source_keyword="软件测试"))
    new_jobs = monitor.jobs_created_since(before, "boss", "软件测试")
    check("水位能筛出新增", len(new_jobs) == 3, f"实际 {len(new_jobs)}")
    check("新增带出空缺评分", new_jobs[0]["score_grade"] is None)

    picked = monitor.filter_by_grade(
        [{"score_grade": "S"}, {"score_grade": "A"}, {"score_grade": "C"}, {"score_grade": None}], "B")
    check("评级门槛 B 只要 S/A", len(picked) == 2, str(picked))
    check("未打分当 D 不推", all(j.get("score_grade") in ("S", "A") for j in picked))

    monitor.finish_run(run_id, "success", 3, new_jobs, "新增 3")
    check("收尾后 running 清空", not any(r["id"] == run_id for r in monitor.running_runs()))
    check("收尾写了 finished_at", all(r["finished_at"] for r in monitor.list_runs(5) if r["id"] == run_id))
    check("今日已用 1 次", monitor.runs_today("boss") == 1, str(monitor.runs_today("boss")))

    skipped = monitor.skip_run(task_id, "额度用完")
    check("skipped 不占额度", monitor.runs_today("boss") == 1, str(monitor.runs_today("boss")))
    check("skip 记了原因", monitor.list_runs(1)[0]["message"] == "额度用完")

    # ---------------- 4. 熔断 ----------------
    section("4. 熔断与冷却")
    state = monitor.bump_failure(task_id, "采集失败：网络抖动")
    check("第 1 次失败不熔断", state["circuit_open"] is False and state["fail_count"] == 1)
    monitor.bump_failure(task_id, "采集失败：网络抖动")
    state = monitor.bump_failure(task_id, "采集失败：网络抖动")
    check("连续 3 次熔断", state["circuit_open"] is True, str(state))
    task = monitor.get_task(task_id)
    check("熔断后自动停用", task["enabled"] == 0 and bool(task["circuit_open_at"]))
    check("熔断任务不进 due", all(t["id"] != task_id for t in monitor.due_tasks()))
    q = monitor.quota_state(task)
    check("熔断原因可见", "熔断" in q["blocked_reason"], q["blocked_reason"])

    monitor.reset_failure(task_id)
    task = monitor.get_task(task_id)
    check("人工恢复清了熔断", task["circuit_open_at"] is None and task["enabled"] == 1)

    # 撞风控：一次就熔断 + 全局冷却
    risk_task = monitor.create_task({"platform": "liepin", "keyword": "测试", "city": "重庆"})
    monitor.bump_failure(risk_task, "需要登录验证", risk=True)
    check("撞风控一次即熔断", monitor.get_task(risk_task)["circuit_open_at"] is not None)
    cd = monitor.global_cooldown_until()
    check("全局冷却已设置", cd is not None and cd > datetime.now())
    check("冷却期其它任务被挡", bool(monitor.quota_state(monitor.get_task(task_id))["blocked_reason"]))
    monitor.clear_global_cooldown()
    check("清冷却后恢复可跑", monitor.quota_state(monitor.get_task(task_id))["blocked_reason"] == "")

    # ---------------- 5. 通知 ----------------
    section("5. 通知渠道与消息")
    for kind in ("feishu", "bark", "webhook"):
        try:
            method, url, body = notify.build_payload(
                kind, {"webhook": "https://example.com/hook", "url": "https://api.day.app/abc"}, "标题", "正文",
                [{"title": "岗位"}])
            payload = json.loads(body.decode("utf-8"))
            check(f"{kind} 报文可解析", method == "POST" and url and payload, url)
        except Exception as exc:  # noqa: BLE001
            check(f"{kind} 报文可解析", False, f"{type(exc).__name__}: {exc}")
    _, bark_url, _ = notify.build_payload("bark", {"url": "https://api.day.app/abc/"}, "t", "b")
    check("Bark 地址补 /push", bark_url == "https://api.day.app/abc/push", bark_url)
    feishu_body = json.loads(notify.build_payload(
        "feishu", {"webhook": "https://x"}, "t", "b")[2].decode("utf-8"))
    check("飞书用 text 类型", feishu_body["msg_type"] == "text")

    title, body = notify.format_jobs_message(
        [{"title": "软件测试", "company": "某司", "salary_text": "8千-1.2万", "score_grade": "A", "score_total": 78.4},
         {"title": "自动化测试", "company": "另一家", "salary_text": "", "score_grade": "B", "score_total": 70}],
        "软件测试", "重庆", "Boss直聘")
    check("消息含条数", "2 个新岗位" in title, title)
    check("消息含评级与薪资", "[A 78]" in body and "面议" in body, body[:80])

    r = notify.send("feishu", {"webhook": ""}, "t", "b")
    check("空地址报错但不抛", r[0] is False and "地址" in r[1], str(r))

    ch_id = notify.save_channel({"kind": "feishu", "name": "自测群", "config": {"webhook": "https://x"}, "enabled": False})
    check("渠道落库", notify.get_channel(ch_id)["config"]["webhook"] == "https://x")
    check("停用的渠道不发送", all(c["id"] != ch_id for c in notify.enabled_channels()))
    notify.log_notify(notify.get_channel(ch_id), "t", "b", False, "HTTP 404")
    check("推送流水留痕", any(l["status"] == "failed" for l in notify.list_logs(5)))
    notify.delete_channel(ch_id)
    check("渠道可删除", notify.get_channel(ch_id) is None)

    # ---------------- 6. 调度器 tick ----------------
    section("6. 调度器 tick")
    # 关键：把 BrowserWorker 换成假的。真 worker 一 submit 就会起线程去开 Chrome，
    # 自测不应该碰浏览器，也不该污染 data/browser 这个持久化 profile。
    from app.collectors import worker as worker_mod

    class FakeWorker:
        busy_flag = False
        submitted: list = []

        @classmethod
        def instance(cls):
            return cls()

        def busy(self):
            return FakeWorker.busy_flag

        def submit(self, task_type, platform, payload, track_id=None):
            FakeWorker.submitted.append((task_type, platform, payload))
            FakeWorker.busy_flag = True   # 模拟「跑起来了」，验证 tick 不会重复投递
            return store.create_task(task_type, platform, payload, track_id)

    worker_mod.BrowserWorker.instance = classmethod(lambda cls: FakeWorker.instance())

    check("未启动时 status 正常", scheduler.status()["running"] is False)
    result = scheduler.MonitorScheduler.instance().tick()
    check("tick 不抛异常", result["error"] is None, str(result.get("error")))
    check("tick 返回统计字段", {"finished", "submitted", "skipped"} <= set(result))
    check("先投出去一个", result["submitted"] >= 1, str(result))
    check("worker 忙时不再重复投递",
          scheduler.MonitorScheduler.instance().tick()["submitted"] == 0,
          f"first={result}")

    FakeWorker.busy_flag = False

    # 造一个「到点且额度充足」的任务，验证 tick 会把它投出去
    soon = monitor.create_task({
        "platform": "boss", "keyword": "自测关键词", "city": "重庆",
        "quota_tier": "aggressive", "interval_minutes": 30, "scan_limit": 3,
    })
    conn = connect()
    conn.execute("UPDATE monitor_task SET next_run_at = ? WHERE id = ?",
                 ((datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%d %H:%M:%S"), soon))
    conn.commit()
    conn.close()

    before_submit = len(FakeWorker.submitted)
    result = scheduler.MonitorScheduler.instance().tick()
    check("到点任务被投递", len(FakeWorker.submitted) > before_submit, str(result))
    check("投递参数带关键词/城市/条数",
          FakeWorker.submitted and FakeWorker.submitted[-1][2].get("keyword") == "自测关键词",
          str(FakeWorker.submitted[-1:] or ""))
    task = monitor.get_task(soon)
    check("投递后记录 scan_task_id", bool(task["last_task_id"]))
    check("投递后 next_run 前移", task["next_run_at"] > datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    # 收尾：把那个假采集任务标成失败，跑一次 tick 验证熔断链路
    FakeWorker.busy_flag = False
    if task["last_task_id"]:
        store.update_task(task["last_task_id"], status="failed", message="需要验证（自测模拟风控）")
    result = scheduler.MonitorScheduler.instance().tick()
    check("失败被收尾", result["finished"] >= 1, str(result))
    check("风控失败触发熔断",
          monitor.get_task(soon)["circuit_open_at"] is not None,
          str(monitor.get_task(soon)["fail_count"]))
    check("风控失败触发全局冷却", monitor.global_cooldown_until() is not None)
    monitor.clear_global_cooldown()

    # ---------------- 7. 接口 ----------------
    section("7. HTTP 接口")
    r = client.get("/api/monitor/overview")
    data = r.get_json()
    check("overview 200", r.status_code == 200 and data["code"] == 0, str(data)[:120])
    check("overview 带调度状态", "scheduler" in data["data"])
    check("overview 带三档定义", set(data["data"]["tiers"]) == set(monitor.QUOTA_TIERS))

    meta = client.get("/api/monitor/meta").get_json()["data"]
    check("meta 给全平台", set(meta["platforms"]) >= {"boss", "zhaopin", "job51", "liepin"})
    check("meta 给全渠道类型", set(meta["kinds"]) == set(notify.KINDS))

    created = client.post("/api/monitor/tasks", json={
        "platform": "boss", "keyword": "接口自测", "city": "重庆",
        "quota_tier": "standard", "notify_min_grade": "A",
    }).get_json()
    check("建任务成功", created["code"] == 0, str(created)[:160])
    new_id = created["data"]["id"]

    bad = client.post("/api/monitor/tasks", json={"platform": "boss", "keyword": "", "city": "重庆"}).get_json()
    check("空关键词被拒", bad["code"] != 0)
    bad = client.post("/api/monitor/tasks", json={"platform": "nowhere", "keyword": "x", "city": "重庆"}).get_json()
    check("未知平台被拒", bad["code"] != 0)
    bad = client.post("/api/monitor/tasks", json={
        "platform": "boss", "keyword": "x", "city": "重庆", "quota_tier": "turbo"}).get_json()
    check("未知档位被拒", bad["code"] != 0)

    updated = client.put(f"/api/monitor/tasks/{new_id}", json={"notify_min_grade": "S"}).get_json()
    check("改评级门槛", updated["data"]["task"]["notify_min_grade"] == "S")

    toggled = client.post(f"/api/monitor/tasks/{new_id}/toggle").get_json()
    check("暂停任务", toggled["data"]["task"]["enabled"] == 0, str(toggled)[:120])
    resumed = client.post(f"/api/monitor/tasks/{new_id}/toggle").get_json()
    check("再启任务", resumed["data"]["task"]["enabled"] == 1)

    check("runs 接口可用", client.get("/api/monitor/runs?limit=5").get_json()["code"] == 0)
    check("logs 接口可用", client.get("/api/monitor/logs").get_json()["code"] == 0)
    check("channels 接口可用", client.get("/api/monitor/channels").get_json()["code"] == 0)
    check("清冷却接口可用", client.post("/api/monitor/cooldown/clear").get_json()["code"] == 0)

    ch = client.post("/api/monitor/channels", json={
        "kind": "bark", "name": "手机", "config": {"url": "https://api.day.app/selftest"}, "enabled": True,
    }).get_json()
    check("建渠道成功", ch["code"] == 0, str(ch)[:120])
    cid = ch["data"]["channel"]["id"]
    check("渠道列表含新建", any(c["id"] == cid for c in
                            client.get("/api/monitor/channels").get_json()["data"]["items"]))
    check("删渠道成功", client.delete(f"/api/monitor/channels/{cid}").get_json()["code"] == 0)

    check("删任务成功", client.delete(f"/api/monitor/tasks/{new_id}").get_json()["code"] == 0)
    check("删不存在的任务报错", client.delete(f"/api/monitor/tasks/{new_id}").get_json()["code"] != 0)

    # 熔断状态下的 run-now 必须被挡住
    broken = monitor.create_task({"platform": "boss", "keyword": "熔断自测", "city": "重庆"})
    monitor.bump_failure(broken, "需要验证", risk=True)
    check("熔断任务不能手动跑",
          client.post(f"/api/monitor/tasks/{broken}/run").get_json()["code"] != 0)
    monitor.clear_global_cooldown()

    print(f"\n结果：{PASS} 通过，{FAIL} 失败")
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    try:
        code = main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(code)