from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Deque

from zshare.common.text_ops import TextOp, apply_op


@dataclass
class Document:
    path: str
    text: str
    version: int = 0
    history: Deque[tuple[int, TextOp]] = field(default_factory=lambda: deque(maxlen=1000))
    dirty: bool = False

    def commit(self, op: TextOp) -> int:
        self.text = apply_op(self.text, op)
        self.version += 1
        self.history.append((self.version, op))
        self.dirty = True
        return self.version

    def history_after(self, version: int) -> list[TextOp] | None:
        if version > self.version:
            return None
        if version == self.version:
            return []
        if not self.history or version < self.history[0][0] - 1:
            return None
        return [op for committed_version, op in self.history if committed_version > version]


@dataclass
class Client:
    client_id: str
    name: str
    room: str
    writer: object


@dataclass
class Room:
    name: str
    clients: dict[str, Client] = field(default_factory=dict)
    documents: dict[str, Document] = field(default_factory=dict)


def safe_project_path(root: Path, rel_path: str) -> Path:
    candidate = (root / rel_path).resolve()
    root_resolved = root.resolve()
    if root_resolved not in candidate.parents and candidate != root_resolved:
        raise ValueError("path escapes project root")
    return candidate
