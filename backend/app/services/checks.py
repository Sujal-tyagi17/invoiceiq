"""Common result type produced by every validation engine."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

PASS, WARN, FAIL = "pass", "warn", "fail"
INFO, REVIEW, REJECT = "info", "review", "reject"

CENT = Decimal("0.01")


def money(value: Decimal | None) -> Decimal | None:
    return None if value is None else Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(value: Decimal | None, currency: str | None = "INR") -> str:
    if value is None:
        return "—"
    q = money(value)
    sign = "-" if q < 0 else ""
    return f"{sign}{currency or ''} {abs(q):,.2f}".strip()


def jsonable(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(money(value))
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return value


@dataclass
class Check:
    key: str
    category: str
    status: str  # pass | warn | fail
    severity: str  # info | review | reject
    message: str
    details: dict = field(default_factory=dict)

    @property
    def blocks_approval(self) -> bool:
        return self.status != PASS and self.severity in (REVIEW, REJECT)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["details"] = jsonable(self.details)
        return d


def passed(key, category, message, **details) -> Check:
    return Check(key, category, PASS, INFO, message, details)


def warn(key, category, message, severity=INFO, **details) -> Check:
    return Check(key, category, WARN, severity, message, details)


def failed(key, category, message, severity=REVIEW, **details) -> Check:
    return Check(key, category, FAIL, severity, message, details)
