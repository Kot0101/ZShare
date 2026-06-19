from __future__ import annotations

import asyncio
import threading
from typing import Any

from PySide6.QtCore import QObject, Signal

from zshare.common.protocol import decode_message, encode_message


class NetworkClient(QObject):
    message = Signal(dict)
    status = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.thread: threading.Thread | None = None

    def connect_to(self, host: str, port: int, room: str, name: str) -> None:
        self.thread = threading.Thread(target=self._run, args=(host, port, room, name), daemon=True)
        self.thread.start()

    def _run(self, host: str, port: int, room: str, name: str) -> None:
        self.loop = asyncio.new_event_loop(); asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._main(host, port, room, name))

    async def _main(self, host: str, port: int, room: str, name: str) -> None:
        try:
            reader, self.writer = await asyncio.open_connection(host, port)
            await self._send({"type": "hello", "room": room, "name": name})
            self.status.emit("connected")
            while line := await reader.readline():
                self.message.emit(decode_message(line))
        except Exception as exc:
            self.status.emit(f"disconnected: {exc}")

    async def _send(self, msg: dict[str, Any]) -> None:
        if self.writer is None:
            return
        self.writer.write(encode_message(msg)); await self.writer.drain()

    def send(self, msg: dict[str, Any]) -> None:
        if self.loop and self.writer:
            asyncio.run_coroutine_threadsafe(self._send(msg), self.loop)
