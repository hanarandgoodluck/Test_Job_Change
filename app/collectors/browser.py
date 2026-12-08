"""浏览器会话：全局唯一，懒启动，只跑在 BrowserWorker 线程里。

为什么懒启动：Flask 请求线程绝不能碰浏览器（app/__init__.py 有启动断言），
所以 patchright 的 import 也放在函数内部，模块级不引入。
"""

from pathlib import Path

from .. import config


class BrowserError(RuntimeError):
    """需要人处理的浏览器问题：未登录、触发验证、启动失败。"""


class BrowserSession:
    def __init__(self, profile_dir: Path):
        self.profile_dir = Path(profile_dir)
        self._pw = None
        self._ctx = None
        self._page = None

    # ---------- 生命周期 ----------

    def ensure_started(self):
        if self._ctx is not None:
            return self._ctx

        from patchright.sync_api import sync_playwright  # 延迟导入，见模块 docstring

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._pw = sync_playwright().start()
        try:
            self._ctx = self._pw.chromium.launch_persistent_context(
                user_data_dir=str(self.profile_dir),
                channel="chrome",          # 用本机真 Chrome，不用 Chromium
                headless=False,            # 无头会暴露 HeadlessChrome 标志
                no_viewport=True,
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--start-maximized",
                ],
            )
        except Exception as exc:  # noqa: BLE001
            self._safe_stop()
            raise BrowserError(
                f"无法启动 Chrome：{exc}。请确认本机已安装 Google Chrome。"
            ) from exc

        self._ctx.set_default_timeout(20000)
        self._page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        return self._ctx

    def close(self) -> None:
        try:
            if self._ctx is not None:
                self._ctx.close()
        except Exception:  # noqa: BLE001
            pass
        self._safe_stop()

    def _safe_stop(self) -> None:
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:  # noqa: BLE001
            pass
        self._ctx = None
        self._page = None
        self._pw = None

    # ---------- 页面 ----------

    @property
    def page(self):
        if self._ctx is None:
            self.ensure_started()
        if self._page is None or self._page.is_closed():
            self._page = self._ctx.new_page()
        return self._page

    def cookies(self, url: str) -> dict[str, str]:
        if self._ctx is None:
            self.ensure_started()
        return {c["name"]: c["value"] for c in self._ctx.cookies(url)}

    def snapshot(self, name: str) -> Path:
        """把当前页面 DOM 落到 data/logs，改版排查用。"""
        config.LOG_DIR.mkdir(parents=True, exist_ok=True)
        path = config.LOG_DIR / f"snapshot-{name}.html"
        try:
            path.write_text(self.page.content(), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
        return path


class SessionHandle:
    """交给适配器的一句柄：适配器调 .session 才真正拉起浏览器。

    这样干跑测试（不进浏览器）也能走完整条队列。
    """

    def __init__(self, profile_dir: Path):
        self._profile_dir = Path(profile_dir)
        self._session: BrowserSession | None = None

    @property
    def session(self) -> BrowserSession:
        if self._session is None:
            self._session = BrowserSession(self._profile_dir)
            self._session.ensure_started()
        return self._session

    @property
    def started(self) -> bool:
        return self._session is not None

    def close(self) -> None:
        if self._session is not None:
            self._session.close()
            self._session = None