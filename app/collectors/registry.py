"""平台适配器注册表。

适配器按需 import，新增平台只需在这里挂一行。
"""

from .base import BaseAdapter

_FACTORIES: dict[str, type] = {}


def register(name: str, factory: type) -> None:
    _FACTORIES[name] = factory


def _bootstrap() -> None:
    if _FACTORIES:
        return
    from .boss import BossAdapter
    from .job51 import Job51Adapter
    from .liepin import LiepinAdapter
    from .zhaopin import ZhaopinAdapter

    register("boss", BossAdapter)
    register("zhaopin", ZhaopinAdapter)
    register("job51", Job51Adapter)
    register("liepin", LiepinAdapter)


def get_adapter(name: str) -> BaseAdapter:
    _bootstrap()
    factory = _FACTORIES.get(name)
    if factory is None:
        raise ValueError(f"未知平台：{name}")
    return factory()  # type: ignore[return-value]


def platforms() -> list[str]:
    _bootstrap()
    return list(_FACTORIES)