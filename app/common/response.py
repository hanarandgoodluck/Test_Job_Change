"""统一响应结构：{"code": 0, "message": "ok", "data": ...}

前端拦截器只看 code，非 0 一律走错误提示，避免每个页面各写一套判断。
"""

from typing import Any

from flask import jsonify


def ok(data: Any = None, message: str = "ok"):
    return jsonify({"code": 0, "message": message, "data": data})


def fail(message: str, code: int = 1, http_status: int = 400):
    return jsonify({"code": code, "message": message, "data": None}), http_status