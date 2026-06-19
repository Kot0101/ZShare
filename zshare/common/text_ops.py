from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class TextOp:
    kind: str
    start: int
    end: int
    text: str = ""
    client_id: str = ""
    op_id: str = ""
    base_version: int = 0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TextOp":
        return cls(
            kind=data["kind"],
            start=int(data["start"]),
            end=int(data.get("end", data["start"])),
            text=data.get("text", ""),
            client_id=data.get("client_id", ""),
            op_id=data.get("op_id", ""),
            base_version=int(data.get("base_version", 0)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "start": self.start,
            "end": self.end,
            "text": self.text,
            "client_id": self.client_id,
            "op_id": self.op_id,
            "base_version": self.base_version,
        }


def validate_op(op: TextOp, text_length: int) -> None:
    if op.kind not in {"insert", "delete", "replace"}:
        raise ValueError(f"unsupported op kind: {op.kind}")
    if op.start < 0 or op.end < op.start:
        raise ValueError("invalid operation range")
    if op.kind == "insert" and op.start > text_length:
        raise ValueError("insert outside document")
    if op.kind in {"delete", "replace"} and op.end > text_length:
        raise ValueError("range outside document")


def apply_op(text: str, op: TextOp) -> str:
    validate_op(op, len(text))
    if op.kind == "insert":
        return text[: op.start] + op.text + text[op.start :]
    if op.kind == "delete":
        return text[: op.start] + text[op.end :]
    return text[: op.start] + op.text + text[op.end :]


def apply_op_to_position(pos: int, op: TextOp) -> int:
    """Move a cursor/selection endpoint through an already-applied operation."""
    if op.kind == "insert":
        return pos + len(op.text) if op.start <= pos else pos
    inserted = len(op.text) if op.kind == "replace" else 0
    removed = op.end - op.start
    if pos <= op.start:
        return pos
    if pos >= op.end:
        return pos + inserted - removed
    return op.start + inserted


def _tie_break_before(op: TextOp, prior: TextOp) -> bool:
    return (op.client_id, op.op_id) < (prior.client_id, prior.op_id)


def transform_position(pos: int, prior: TextOp, current: TextOp, *, is_end: bool = False) -> int:
    """Transform one position through a prior committed/local operation.

    Same-offset concurrent inserts are ordered by (client_id, op_id). The same
    function is used on the server for authoritative rebase and on the client
    to project incoming remote operations over optimistic local operations.
    """
    if prior.kind == "insert":
        if prior.start < pos or (prior.start == pos and (is_end or not _tie_break_before(current, prior))):
            return pos + len(prior.text)
        return pos

    deleted = prior.end - prior.start
    inserted = len(prior.text) if prior.kind == "replace" else 0
    delta = inserted - deleted
    if pos <= prior.start:
        return pos
    if pos >= prior.end:
        return pos + delta
    return prior.start + inserted


def transform_op(op: TextOp, prior: TextOp) -> TextOp:
    start = transform_position(op.start, prior, op, is_end=False)
    end = transform_position(op.end, prior, op, is_end=True)
    if op.kind == "insert":
        end = start
    elif end < start:
        end = start
    return TextOp(op.kind, start, end, op.text, op.client_id, op.op_id, op.base_version)


def rebase_op(op: TextOp, committed_since_base: Iterable[TextOp]) -> TextOp:
    rebased = op
    for prior in committed_since_base:
        rebased = transform_op(rebased, prior)
    return rebased
