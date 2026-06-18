from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional


@dataclass(slots=True)
class RequestRecord:
    request_id: int
    target_type: str
    ok: bool
    status_code: Optional[int]
    latency_ms: float
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    ttft_ms: Optional[float] = None
    tps: Optional[float] = None
    tps_is_fallback: bool = False
    question: Optional[str] = None
    response_text: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)
