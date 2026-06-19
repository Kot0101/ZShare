from __future__ import annotations

from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QMainWindow, QPushButton, QSplitter, QTextEdit, QToolBar,
                               QTreeWidget, QTreeWidgetItem, QWidget)

from zshare.client.editor import CodeEditor
from zshare.client.network import NetworkClient
from zshare.client.theme import DARK_QSS
from zshare.common.protocol import new_id
from zshare.common.text_ops import TextOp


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("ZShare IDE")
        self.resize(1200, 760)
        self.net = NetworkClient(); self.net.message.connect(self.on_message); self.net.status.connect(self.set_status)
        self.client_id = ""; self.current_path = ""; self.version = 0; self.suppress = False
        self._build_ui()

    def _build_ui(self) -> None:
        bar = QToolBar(); self.addToolBar(bar)
        self.host = QLineEdit("127.0.0.1"); self.port = QLineEdit("8765"); self.room = QLineEdit("main"); self.name = QLineEdit("Alice")
        btn = QPushButton("Connect"); btn.clicked.connect(self.connect_now)
        for label, widget in [("Host", self.host), ("Port", self.port), ("Room", self.room), ("Name", self.name)]:
            bar.addWidget(QLabel(label)); bar.addWidget(widget)
        bar.addWidget(btn)
        self.status = QLabel("offline"); bar.addWidget(self.status)
        splitter = QSplitter()
        self.files = QTreeWidget(); self.files.setHeaderLabel("Project files"); self.files.itemDoubleClicked.connect(self.open_file)
        self.editor = CodeEditor(); self.editor.local_edit.connect(self.send_edit); self.editor.cursor_changed.connect(self.send_cursor)
        right = QWidget(); rlayout = QHBoxLayout(right)
        self.log = QListWidget(); self.participants = QTextEdit(); self.participants.setReadOnly(True); self.participants.setMaximumWidth(180)
        rlayout.addWidget(self.participants); rlayout.addWidget(self.log)
        splitter.addWidget(self.files); splitter.addWidget(self.editor); splitter.addWidget(right)
        splitter.setSizes([230, 730, 240])
        self.setCentralWidget(splitter)

    def connect_now(self) -> None:
        self.net.connect_to(self.host.text(), int(self.port.text()), self.room.text(), self.name.text())

    def set_status(self, text: str) -> None:
        self.status.setText(text); self.log.addItem(text)

    def on_message(self, msg: dict) -> None:
        t = msg["type"]
        if t == "welcome":
            self.client_id = msg["client_id"]; self.populate_files(msg.get("files", [])); self.update_participants(msg.get("participants", {}))
        elif t == "file_snapshot":
            self.current_path = msg["path"]; self.version = msg["version"]; self.editor.set_snapshot(msg["text"]); self.log.addItem(f"opened {self.current_path} v{self.version}")
        elif t == "op_ack":
            self.version = msg["version"]; self.log.addItem(f"ack v{self.version}")
        elif t == "remote_op":
            if msg["path"] == self.current_path:
                self.editor.apply_remote_op(TextOp.from_dict(msg["op"])); self.version = msg["version"]; self.log.addItem(f"remote op v{self.version}")
        elif t == "cursor" and msg.get("path") == self.current_path:
            self.editor.show_remote_cursor(msg["client_id"], msg.get("name", "peer"), int(msg.get("cursor") or 0), msg.get("selection"))
        elif t == "op_reject":
            self.current_path = msg["path"]; self.version = msg["version"]; self.editor.set_snapshot(msg["text"]); self.log.addItem(f"resynced: {msg.get('reason')}")
        elif t in {"participant_joined", "participant_left"}:
            self.log.addItem(str(msg))

    def populate_files(self, files: list[str]) -> None:
        self.files.clear()
        for path in files or ["main.py"]:
            QTreeWidgetItem(self.files, [path])

    def update_participants(self, participants: dict[str, str]) -> None:
        self.participants.setPlainText("\n".join(participants.values()))

    def open_file(self, item, _column) -> None:
        self.net.send({"type": "open_file", "path": item.text(0)})

    def send_edit(self, op: TextOp) -> None:
        if not self.current_path: return
        op_id = new_id(); op = TextOp(op.kind, op.start, op.end, op.text, self.client_id, op_id, self.version)
        self.net.send({"type": "edit", "path": self.current_path, "base_version": self.version, "op": op.to_dict(), "msg_id": op_id})

    def send_cursor(self, cursor: int, anchor: int) -> None:
        if self.current_path:
            self.net.send({"type": "cursor", "path": self.current_path, "cursor": cursor, "selection": [anchor, cursor]})


def main() -> None:
    app = QApplication([]); app.setStyleSheet(DARK_QSS)
    window = MainWindow(); window.show(); app.exec()
