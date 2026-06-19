from __future__ import annotations

import json
import uuid
from typing import Any

ENCODING = "utf-8"


def new_id() -> str:
    return uuid.uuid4().hex


def make_message(msg_type: str, **payload: Any) -> dict[str, Any]:
    payload.setdefault("msg_id", new_id())
    payload["type"] = msg_type
    return payload


def encode_message(message: dict[str, Any]) -> bytes:
    return (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode(ENCODING)


def decode_message(line: bytes) -> dict[str, Any]:
    data = json.loads(line.decode(ENCODING))
    if not isinstance(data, dict) or "type" not in data:
        raise ValueError("invalid protocol message")
    return data
