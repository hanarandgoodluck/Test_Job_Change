"""应用工厂。

职责边界（重要）：
  - 本模块及其下游 Blueprint 只做「收发请求 + 读写数据库 + 投递任务」
  - 禁止 import 任何浏览器 / 采集对象，采集统一走 collectors.worker 队列
"""

from flask import Flask, jsonify, send_from_directory
from werkzeug.exceptions import HTTPException

from . import config
from .db import migrate
from .db.conn import close_conn


def create_app() -> Flask:
    config.ensure_dirs()
    migrate.upgrade()

    app = Flask(__name__, static_folder=None)
    app.json.ensure_ascii = False
    app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024

    from .api import register_blueprints

    register_blueprints(app)
    _register_spa(app)
    _register_errors(app)

    app.teardown_appcontext(close_conn)

    # 启动断言：接口层不许碰浏览器
    _assert_no_browser_import()

    # 断言之后再起调度器：scheduler 会在 tick 里懒 import worker，
    # 顺序反了的话启动断言会被自己人绊倒
    _start_scheduler(app)

    return app


def _start_scheduler(app: Flask) -> None:
    if not config.ENABLE_SCHEDULER:
        app.logger.info("蹲岗调度器已按配置禁用")
        return
    try:
        from .engine import backup, scheduler

        scheduler.start()
        app.logger.info("蹲岗调度器已启动（每 30 秒检查一次）")

        # 启动时补一次备份：机器不是 24 小时开着，cron 会漏
        if backup.is_stale():
            backup.ensure_daily()
    except Exception as exc:  # noqa: BLE001
        # 调度器起不来不该拖垮整个工作台：手动采集照样能用
        app.logger.exception("蹲岗调度器启动失败：%s", exc)


def _register_spa(app: Flask) -> None:
    """前端构建产物托管 + history 路由回退。"""

    dist = config.FRONT_DIST

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def spa(path: str):
        if path.startswith("api/"):
            return jsonify({"code": 404, "message": "接口不存在", "data": None}), 404

        if path and (dist / path).is_file():
            return send_from_directory(dist, path)

        index = dist / "index.html"
        if index.is_file():
            return send_from_directory(dist, "index.html")

        return (
            "<!doctype html><meta charset='utf-8'>"
            "<div style='font-family:system-ui;padding:48px;line-height:1.8'>"
            "<h3>前端尚未构建</h3>"
            "<p>在 <code>front/</code> 目录执行：</p>"
            "<pre>npm install\nnpm run build</pre>"
            "<p>或者直接双击项目根目录的 <code>start.bat</code>，它会自动完成。</p>"
            "</div>",
            503,
            {"Content-Type": "text/html; charset=utf-8"},
        )


def _register_errors(app: Flask) -> None:
    @app.errorhandler(HTTPException)
    def on_http_error(exc: HTTPException):
        if str(getattr(exc, "name", "")).lower() == "not found":
            return jsonify({"code": 404, "message": "资源不存在", "data": None}), 404
        return jsonify({"code": exc.code or 1, "message": exc.description, "data": None}), exc.code

    @app.errorhandler(Exception)
    def on_error(exc: Exception):
        app.logger.exception("未捕获异常: %s", exc)
        return jsonify({"code": 500, "message": f"服务端异常：{exc}", "data": None}), 500


def _assert_no_browser_import() -> None:
    """守住架构约束：请求线程里不允许出现浏览器驱动。"""
    import sys

    forbidden = ("patchright", "playwright")
    loaded = [m for m in forbidden if m in sys.modules]
    if loaded:
        raise RuntimeError(
            f"接口层不应加载浏览器驱动：{loaded}。采集请通过 collectors.worker 队列投递。"
        )