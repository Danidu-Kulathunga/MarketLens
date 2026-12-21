import uuid
from datetime import datetime, timezone
from typing import Any


def build_meta(**extra: Any) -> dict[str, Any]:
    """Standard MarketLens meta block attached to every response."""
    meta: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "v1",
        "requestId": f"req-{uuid.uuid4().hex[:12]}",
    }
    meta.update(extra)
    return meta


def success_response(data: Any, **meta_extra: Any) -> dict[str, Any]:
    """Wrap a payload in the canonical success envelope."""
    return {"status": "success", "data": data, "meta": build_meta(**meta_extra)}