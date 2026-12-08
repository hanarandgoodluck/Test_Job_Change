"""BrowserWorker：唯一持有浏览器的线程。

规则：
  - 全进程只有一个实例、一个队列、一个浏览器上下文
  - Flask 请求线程只能 submit()，绝不能直接调 adapter
  - 任务状态写 task 表，前端轮询
"""

import difflib
import json
import queue
import random
import re
import threading
import time
import traceback

from .. import config
from ..engine import store
from ..engine.normalize import to_job_row
from .base import TrackQuery
from .browser import BrowserError, SessionHandle
from .registry import get_adapter


def _norm_name(text: str) -> str:
    return re.sub(r"[^\w\u4e00-\u9fff]", "", text or "").lower()


def company_name_matches(job_name: str, page_name: str) -> bool:
    """核对抓到的公司页是不是这家公司。

    坑：代招/匿名公司的岗位页侧栏没有自家链接，能找到的往往只是「相似公司」推荐，
    抓回来就是别人家的工商信息（实测「某大型汽车研发制造上市公司」会跳到盒马鲜生）。
    名字对不上就宁可当失败，也不能把别人的注册资本写成你的。
    """
    a, b = _norm_name(job_name), _norm_name(page_name)
    if not a or not b:
        return True  # 有一边名字没拿到就无从判断，别误杀
    if a in b or b in a:
        return True
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.5


class BrowserWorker:
    _instance: "BrowserWorker | None" = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._queue: queue.Queue[int] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._handle: SessionHandle | None = None
        self._current_task: int | None = None

    @classmethod
    def instance(cls) -> "BrowserWorker":
        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
            return cls._instance

    # ---------------- 外部接口 ----------------

    def submit(self, task_type: str, platform: str, payload: dict, track_id: int | None = None) -> int:
        task_id = store.create_task(task_type, platform, payload, track_id)
        self._ensure_thread()
        self._queue.put(task_id)
        return task_id

    def busy(self) -> bool:
        return self._current_task is not None

    def shutdown(self) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None

    # ---------------- 线程主体 ----------------

    def _ensure_thread(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._loop, name="browser-worker", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while True:
            task_id = self._queue.get()
            self._current_task = task_id
            try:
                self._run(task_id)
            except Exception:  # noqa: BLE001
                traceback.print_exc()
            finally:
                self._current_task = None
                self._queue.task_done()

    def _run(self, task_id: int) -> None:
        task = store.get_task(task_id)
        if not task:
            return

        store.update_task(task_id, status="running", progress=1, message="准备中…")
        payload = json.loads(task.get("payload") or "{}")
        platform = task["platform"]

        try:
            adapter = get_adapter(platform)
            handle = self._ensure_handle()

            def progress(pct: int, msg: str) -> None:
                store.touch_task(task_id, max(0, min(99, int(pct))), msg)

            if task["type"] == "login":
                ok = adapter.ensure_login(handle, progress)
                store.update_task(
                    task_id,
                    status="success" if ok else "failed",
                    progress=100,
                    message="已登录" if ok else "登录未完成",
                )
                return

            if task["type"] == "scan":
                self._run_scan(task_id, adapter, handle, payload, progress)
                return

            if task["type"] == "detail":
                self._run_detail(task_id, adapter, handle, payload, progress)
                return

            if task["type"] == "company":
                self._run_company(task_id, adapter, handle, payload, progress)
                return

            store.update_task(task_id, status="failed", message=f"未知任务类型：{task['type']}")

        except BrowserError as exc:
            store.update_task(task_id, status="failed", progress=task.get("progress") or 0, message=str(exc), error=str(exc))
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            store.update_task(
                task_id,
                status="failed",
                message=f"采集失败：{exc}",
                error=traceback.format_exc(limit=4),
            )

    def _run_scan(self, task_id: int, adapter, handle, payload: dict, progress) -> None:
        city = payload.get("city") or "全国"
        city_code = payload.get("city_code") or _city_code(city, adapter)
        query = TrackQuery(
            keyword=payload.get("keyword", ""),
            city=city,
            city_code=city_code,
            limit=int(payload.get("limit", 50)),
        )

        raws = adapter.search(handle, query, progress)
        total = len(raws)
        if total == 0:
            store.update_task(task_id, status="success", progress=100, message="没有新岗位")
            return

        created = updated = 0
        for index, raw in enumerate(raws, start=1):
            result = store.upsert_job(to_job_row(raw, source_keyword=query.keyword))
            if result == "created":
                created += 1
            else:
                updated += 1
            if index % 5 == 0 or index == total:
                progress(95 + int(index / total * 4), f"入库 {index}/{total}")

        store.update_task(
            task_id,
            status="success",
            progress=100,
            message=f"完成：新增 {created} 条，更新 {updated} 条",
        )

        # 入库后立刻归组 + 打分（都是纯本地计算，几十毫秒级）
        self._post_process(task_id, created, updated)

    def _run_detail(self, task_id: int, adapter, handle, payload: dict, progress) -> None:
        """补全详情页：逐条打开、逐条入库、条间随机等待。

        风控策略：条间距 3~6 秒随机，单次条数由前端限制；
        一旦某条被判为验证/登录失效，立刻停手并把已抓到的部分写进去。
        """
        if not hasattr(adapter, "fetch_detail"):
            store.update_task(
                task_id,
                status="failed",
                message=f"{getattr(adapter, 'display_name', '该平台')} 暂不支持详情页采集",
            )
            return

        limit = max(1, int(payload.get("limit", 20)))
        rows = store.list_jobs_needing_detail(limit, platform=adapter.name)
        if not rows:
            store.update_task(task_id, status="success", progress=100, message="没有待补详情的岗位")
            return

        total = len(rows)
        done = skipped = 0
        started = time.time()
        # 各平台风控松紧差别很大：Boss/智联 3~6 秒够用，51job 连开 7 条就弹滑块，
        # 所以节奏由适配器自己声明，别在 worker 里写死
        wait_lo, wait_hi = getattr(adapter, "detail_wait", (3.0, 6.0))

        try:
            for index, row in enumerate(rows, start=1):
                progress(
                    4 + int((index - 1) / total * 88),
                    f"({index}/{total}) 打开：{(row['title'] or '')[:18]}",
                )
                try:
                    detail = adapter.fetch_detail(handle, row["url"])
                except BrowserError as exc:
                    text = str(exc)
                    if "验证" in text or "登录" in text or "风控" in text:
                        raise  # 风控/掉登录：整批停手，别硬顶
                    # 单条失败（岗位已下线、页面改版、这条没 JD）：记一笔继续下一条
                    store.mark_detail_failed(row["id"], text[:200])
                    skipped += 1
                    if index < total:
                        time.sleep(random.uniform(2.0, 4.0))
                    continue

                store.update_job_detail(row["id"], detail)
                done += 1
                progress(4 + int(index / total * 88), f"({index}/{total}) 已写入库（#{row['id']}）")

                if index < total:
                    wait = random.uniform(wait_lo, wait_hi)
                    progress(
                        4 + int(index / total * 88),
                        f"已补 {done}/{total}，等待 {wait:.0f} 秒再开下一条（避开风控）",
                    )
                    time.sleep(wait)
        except BrowserError as exc:
            self._recalc(task_id)
            store.update_task(
                task_id,
                status="failed",
                progress=4 + int(done / total * 88),
                message=f"已补 {done}/{total} 条后中断：{exc}",
                error=str(exc),
            )
            return

        result = self._recalc(task_id)
        elapsed = int(time.time() - started)
        progress(100, "完成")
        store.update_task(
            task_id,
            status="success",
            progress=100,
            message=(
                f"完成：补全 {done} 条详情"
                + (f"，{skipped} 条已下线或没 JD 跳过" if skipped else "")
                + f"（{elapsed} 秒）"
                + (f" · 覆盖率 {round(result['avg_evidence'] * 100)}%" if result else "")
            ),
        )

    def _run_company(self, task_id: int, adapter, handle, payload: dict, progress) -> None:
        """公司主页补全。

        公司 id 是加密串，推不出来，所以没有 company_url 时得先开一次岗位页拿链接。
        代价是每条公司最多两次页面加载，因此单次条数压得比详情页更紧。
        """
        if not hasattr(adapter, "fetch_company"):
            store.update_task(
                task_id,
                status="failed",
                message=f"{getattr(adapter, 'display_name', '该平台')} 暂不支持公司主页采集",
            )
            return

        limit = max(1, int(payload.get("limit", 10)))
        rows = store.list_companies_needing_enrich(limit)
        if not rows:
            store.update_task(task_id, status="success", progress=100, message="没有待补的公司")
            return

        total = len(rows)
        done = skipped = 0
        started = time.time()

        try:
            for index, row in enumerate(rows, start=1):
                name = (row["name"] or row["company_key"])[:16]
                progress(4 + int((index - 1) / total * 88), f"({index}/{total}) {name}：找公司主页")

                url = row.get("company_url") or ""
                if not url:
                    url = adapter.find_company_link(handle, row.get("sample_job_url") or "")
                if not url:
                    store.mark_company_failed(row["company_key"], "岗位页里没有公司主页链接（代招/匿名公司）")
                    skipped += 1
                    continue

                progress(4 + int((index - 1) / total * 88), f"({index}/{total}) {name}：读公司资料")
                try:
                    data = adapter.fetch_company(handle, url)
                except BrowserError as exc:
                    text = str(exc)
                    if "验证" in text or "登录" in text:
                        raise  # 风控/掉登录：整批停手，别硬顶
                    # 单家公司页改版或没权限，记一笔继续下一家
                    store.mark_company_failed(row["company_key"], text[:200])
                    skipped += 1
                    continue

                if not company_name_matches(row["name"] or row["company_key"], data.get("name") or ""):
                    store.clear_company_url(row["company_key"])
                    store.mark_company_failed(
                        row["company_key"],
                        f"公司页名对不上（抓到「{data.get('name')}」），大概率是代招页跳到了别家",
                    )
                    skipped += 1
                    continue

                store.upsert_company(row["company_key"], data)
                done += 1

                if index < total:
                    wait = random.uniform(3.0, 6.0)
                    progress(
                        4 + int(index / total * 88),
                        f"已补 {done}/{total} 家（跳过 {skipped}），等 {wait:.0f} 秒",
                    )
                    time.sleep(wait)
        except BrowserError as exc:
            self._recalc(task_id)
            store.update_task(
                task_id,
                status="failed",
                progress=4 + int(done / total * 88),
                message=f"已补 {done}/{total} 家后中断：{exc}",
                error=str(exc),
            )
            return

        result = self._recalc(task_id)
        elapsed = int(time.time() - started)
        progress(100, "完成")
        store.update_task(
            task_id,
            status="success",
            progress=100,
            message=(
                f"完成：补全 {done} 家公司（跳过 {skipped} 家无主页），{elapsed} 秒"
                + (f" · 覆盖率 {round(result['avg_evidence'] * 100)}%" if result else "")
            ),
        )

    def _recalc(self, task_id: int) -> dict | None:
        from ..engine import dedup, score

        try:
            store.touch_task(task_id, 97, "重算评分…")
            dedup.rebuild_groups()
            return score.recalc_all()
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return None

    def _post_process(self, task_id: int, created: int, updated: int) -> None:
        from ..engine import dedup, score

        try:
            store.touch_task(task_id, 99, "归组去重、重算评分…")
            group = dedup.rebuild_groups()
            result = score.recalc_all()
            store.update_task(
                task_id,
                progress=100,
                message=(
                    f"完成：新增 {created} 条，更新 {updated} 条 · "
                    f"归组 {group['groups']} 组 · 打分 {result['scored']} 条"
                ),
            )
        except Exception as exc:  # noqa: BLE001
            # 打分失败不该抹掉"采集成功"这个事实，单独提示
            store.update_task(
                task_id,
                progress=100,
                message=f"采集完成（新增 {created}，更新 {updated}），但自动打分失败：{exc}",
            )

    def _ensure_handle(self) -> SessionHandle:
        if self._handle is None:
            self._handle = SessionHandle(config.BROWSER_DIR)
        return self._handle


def _city_code(city: str, adapter=None) -> str:
    """按平台查自己的城市码表。

    四个平台的城市码互不通用（重庆 = Boss 101040100 / 智联 551 / 51job 060000 /
    猎聘 040），用 Boss 的码去开智联只会得到全国结果。
    """
    from .locators.boss import CITY_CODES as BOSS_CODES

    codes = getattr(getattr(adapter, "L", None), "CITY_CODES", None) or BOSS_CODES
    return codes.get(city) or codes.get("全国") or next(iter(codes.values()))