"""密封采购时钟。

开标时刻的判断需要可复现：测试里可以把时钟拨到开标前/后，验证未到开标时刻
取不到报价金额。默认使用系统当前时间。
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")


class ProcurementClock:
    def __init__(self) -> None:
        self._frozen: datetime | None = None

    def now(self) -> datetime:
        if self._frozen is not None:
            return self._frozen
        return datetime.now(TZ)

    def freeze(self, value: str | datetime) -> None:
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        if value.tzinfo is None:
            value = value.replace(tzinfo=TZ)
        self._frozen = value

    def reset(self) -> None:
        self._frozen = None

    def is_at_or_after(self, moment: str) -> bool:
        target = datetime.fromisoformat(moment)
        if target.tzinfo is None:
            target = target.replace(tzinfo=TZ)
        return self.now() >= target


clock = ProcurementClock()
