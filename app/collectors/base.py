"""采集层内部契约。

这里只放数据结构与协议，不放任何浏览器实现——
`browser.py` 才是唯一允许 import patchright 的地方。
"""

from dataclasses import dataclass, field
from typing import Callable, Protocol


# 进度回调：(百分比 0~100, 人类可读的一句话)
Progress = Callable[[int, str], None]


@dataclass
class TrackQuery:
    """一次搜索的输入。"""

    keyword: str
    city: str = "全国"
    city_code: str = "100010000"
    limit: int = 50


@dataclass
class RawJob:
    """平台原始岗位，字段尽量贴近页面，不做业务判断。"""

    platform: str
    platform_job_id: str
    title: str
    company: str = ""
    url: str = ""
    salary_text: str = ""
    city: str = ""
    district: str = ""
    exp_req: str = ""
    edu_req: str = ""
    tags: list[str] = field(default_factory=list)
    jd_text: str = ""
    publish_text: str = ""


class BaseAdapter(Protocol):
    """四个平台各实现一份。同步方法，只允许在 BrowserWorker 线程里调用。"""

    name: str
    display_name: str

    def ensure_login(self, handle, progress: Progress, timeout: int = 300) -> bool: ...

    def search(self, handle, query: TrackQuery, progress: Progress) -> list[RawJob]: ...