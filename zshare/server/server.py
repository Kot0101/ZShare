from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path
from typing import Any

from zshare.common.protocol import decode_message, encode_message, make_message, new_id
from zshare.common.text_ops import TextOp, rebase_op, validate_op
from zshare.server.state import Client, Document, Room, safe_project_path

logger = logging.getLogger(__name__)


class ZShareServer:
    def __init__(self, root: Path, autosave_interval: float = 2.0) -> None:
        self.root = root
        self.rooms: dict[str, Room] = {}
        self.autosave_interval = autosave_interval
        self._lock = asyncio.Lock()

    async def start(self, host: str, port: int) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        server = await asyncio.start_server(self.handle_client, host, port)
        asyncio.create_task(self.autosave_loop())
        addrs = ", ".join(str(sock.getsockname()) for sock in server.sockets or [])
        print(f"ZShare server listening on {addrs}; root={self.root}")
        async with server:
            await server.serve_forever()

    def room(self, name: str) -> Room:
        return self.rooms.setdefault(name, Room(name))

    async def send(self, writer: asyncio.StreamWriter, message: dict[str, Any]) -> None:
        writer.write(encode_message(message))
        await writer.drain()

    async def broadcast(self, room: Room, message: dict[str, Any], *, exclude: str | None = None) -> None:
        for cid, client in list(room.clients.items()):
            if cid != exclude:
                await self.send(client.writer, message)

    async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        client: Client | None = None
        try:
            line = await reader.readline()
            hello = decode_message(line)
            if hello["type"] != "hello":
                raise ValueError("first message must be hello")
            client_id = new_id()
            room = self.room(hello.get("room", "main"))
            client = Client(client_id, hello.get("name") or f"User-{client_id[:4]}", room.name, writer)
            async with self._lock:
                room.clients[client_id] = client
            await self.send(writer, make_message("welcome", client_id=client_id, room=room.name, files=self.list_files(),
                                                room_state=self.room_state(room)))
            logger.info("room %s: %s joined", room.name, client.name)
            await self.broadcast_room_state(room, "user_joined", exclude=client_id, changed_client=client)
            while line := await reader.readline():
                await self.handle_message(client, decode_message(line))
        except Exception as exc:
            if client:
                print(f"client {client.client_id} disconnected: {exc}")
        finally:
            if client:
                room = self.room(client.room)
                async with self._lock:
                    room.clients.pop(client.client_id, None)
                logger.info("room %s: %s left", room.name, client.name)
                await self.broadcast_room_state(room, "user_left", changed_client=client)
            writer.close()
            await writer.wait_closed()

    def list_files(self) -> list[str]:
        return sorted(str(p.relative_to(self.root)).replace("\\", "/") for p in self.root.rglob("*") if p.is_file())

    def room_state(self, room: Room) -> dict[str, Any]:
        return {
            "clients": [{"client_id": c.client_id, "name": c.name} for c in room.clients.values()],
            "documents": {path: {"version": doc.version, "text": doc.text} for path, doc in room.documents.items()},
        }

    async def broadcast_room_state(self, room: Room, event_type: str, *, exclude: str | None = None, changed_client: Client | None = None) -> None:
        payload = {"room_state": self.room_state(room)}
        if changed_client:
            payload.update({"client_id": changed_client.client_id, "name": changed_client.name})
        await self.broadcast(room, make_message(event_type, **payload), exclude=exclude)

    def load_document(self, room: Room, path: str) -> Document:
        if path not in room.documents:
            disk_path = safe_project_path(self.root, path)
            text = disk_path.read_text("utf-8") if disk_path.exists() else ""
            room.documents[path] = Document(path, text)
        return room.documents[path]

    async def handle_message(self, client: Client, msg: dict[str, Any]) -> None:
        room = self.room(client.room)
        if msg["type"] == "open_file":
            doc = self.load_document(room, msg["path"])
            await self.send(client.writer, make_message("file_snapshot", path=doc.path, text=doc.text, version=doc.version))
        elif msg["type"] == "edit":
            await self.handle_edit(client, msg)
        elif msg["type"] == "cursor":
            logger.debug("cursor room=%s client=%s path=%s cursor=%s", room.name, client.client_id, msg.get("path"), msg.get("cursor"))
            await self.broadcast(room, make_message("cursor", client_id=client.client_id, name=client.name,
                                                   path=msg.get("path"), cursor=msg.get("cursor"), selection=msg.get("selection")),
                                 exclude=client.client_id)
        elif msg["type"] == "save_snapshot":
            await self.save_document(self.load_document(room, msg["path"]))
            await self.send(client.writer, make_message("saved", path=msg["path"]))

    async def handle_edit(self, client: Client, msg: dict[str, Any]) -> None:
        room = self.room(client.room)
        async with self._lock:
            doc = self.load_document(room, msg["path"])
            op = TextOp.from_dict(msg["op"])
            op = TextOp(op.kind, op.start, op.end, op.text, client.client_id, op.op_id or msg.get("msg_id", ""), int(msg["base_version"]))
            pending = doc.history_after(op.base_version)
            if pending is None:
                await self.send(client.writer, make_message("op_reject", path=doc.path, reason="history_compacted", text=doc.text, version=doc.version))
                return
            rebased = rebase_op(op, pending)
            logger.debug("edit room=%s path=%s base=%s server=%s op=%s rebased=%s", room.name, doc.path, op.base_version, doc.version, op, rebased)
            try:
                validate_op(rebased, len(doc.text))
            except ValueError as exc:
                await self.send(client.writer, make_message("op_reject", path=doc.path, reason=str(exc), text=doc.text, version=doc.version))
                return
            new_version = doc.commit(rebased)
        event = make_message("remote_op", path=doc.path, op=rebased.to_dict(), version=new_version, source_client_id=client.client_id)
        await self.send(client.writer, make_message("op_ack", path=doc.path, op_id=op.op_id, version=new_version, op=rebased.to_dict()))
        await self.broadcast(room, event, exclude=client.client_id)

    async def save_document(self, doc: Document) -> None:
        disk_path = safe_project_path(self.root, doc.path)
        disk_path.parent.mkdir(parents=True, exist_ok=True)
        disk_path.write_text(doc.text, "utf-8")
        doc.dirty = False

    async def autosave_loop(self) -> None:
        while True:
            await asyncio.sleep(self.autosave_interval)
            for room in self.rooms.values():
                for doc in room.documents.values():
                    if doc.dirty:
                        await self.save_document(doc)
                        print(f"autosaved {doc.path} v{doc.version}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--root", type=Path, default=Path("shared_project"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    asyncio.run(ZShareServer(args.root).start(args.host, args.port))


if __name__ == "__main__":
    main()
