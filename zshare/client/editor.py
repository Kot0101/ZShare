from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCursor, QKeySequence, QShortcut
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from zshare.client.syntax import PythonHighlighter
from zshare.common.text_ops import TextOp


class CodeEditor(QPlainTextEdit):
    local_edit = Signal(object)
    cursor_changed = Signal(int, int)
    save_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
        self.setStyleSheet(
            "QPlainTextEdit { font-family: Consolas, 'JetBrains Mono', monospace; font-size: 13px; }"
        )
        self.highlighter = PythonHighlighter(self.document())
        self._applying_remote = False
        self._remote_cursors: dict[str, tuple[str, int, tuple[int, int] | None]] = {}
        self.cursorPositionChanged.connect(self._emit_cursor)
        QShortcut(QKeySequence.Save, self, activated=self.save_requested.emit)

    def set_snapshot(self, text: str) -> None:
        self._applying_remote = True
        self.setPlainText(text)
        self._applying_remote = False

    def keyPressEvent(self, event) -> None:
        before = self.toPlainText()
        super().keyPressEvent(event)
        if self._applying_remote:
            return
        after = self.toPlainText()
        if before == after:
            return
        op = self._diff_to_op(before, after)
        if op:
            self.local_edit.emit(op)

    def _diff_to_op(self, before: str, after: str) -> TextOp | None:
        prefix = 0
        max_prefix = min(len(before), len(after))
        while prefix < max_prefix and before[prefix] == after[prefix]:
            prefix += 1

        suffix = 0
        while (
            suffix < len(before) - prefix
            and suffix < len(after) - prefix
            and before[len(before) - 1 - suffix] == after[len(after) - 1 - suffix]
        ):
            suffix += 1

        old_end = len(before) - suffix
        new_end = len(after) - suffix
        inserted = after[prefix:new_end]

        if prefix == old_end and inserted:
            return TextOp("insert", prefix, prefix, inserted)

        if prefix < old_end and not inserted:
            return TextOp("delete", prefix, old_end, "")

        return TextOp("replace", prefix, old_end, inserted)

    def apply_remote_op(self, op: TextOp) -> None:
        self._applying_remote = True
        cursor_pos = self.textCursor().position()
        text = self.toPlainText()

        if op.kind == "insert":
            text = text[:op.start] + op.text + text[op.start:]
            if op.start <= cursor_pos:
                cursor_pos += len(op.text)

        elif op.kind == "delete":
            text = text[:op.start] + text[op.end:]
            if op.start < cursor_pos:
                cursor_pos = max(op.start, cursor_pos - (op.end - op.start))

        else:
            text = text[:op.start] + op.text + text[op.end:]
            if op.start < cursor_pos:
                cursor_pos = op.start + len(op.text)

        self.setPlainText(text)
        c = self.textCursor()
        c.setPosition(min(cursor_pos, len(text)))
        self.setTextCursor(c)
        self._applying_remote = False

    def show_remote_cursor(
        self,
        client_id: str,
        name: str,
        cursor: int,
        selection: tuple[int, int] | list[int] | None,
    ) -> None:
        normalized_selection = tuple(selection) if selection else None
        self._remote_cursors[client_id] = (name, cursor, normalized_selection)
        self._render_remote_cursors()

    def _render_remote_cursors(self) -> None:
        selections = []
        text_length = len(self.toPlainText())
        palette = [
            QColor(80, 250, 123, 90),
            QColor(139, 233, 253, 90),
            QColor(255, 184, 108, 90),
        ]

        for index, (client_id, (name, cursor, selection)) in enumerate(
            sorted(self._remote_cursors.items())
        ):
            extra = QTextEdit.ExtraSelection()
            extra.cursor = QTextCursor(self.document())

            safe_cursor = max(0, min(cursor, text_length))
            extra.cursor.setPosition(safe_cursor)

            if selection:
                start = max(0, min(selection[0], text_length))
                end = max(0, min(selection[1], text_length))
                extra.cursor.setPosition(start)
                extra.cursor.setPosition(end, QTextCursor.KeepAnchor)

            extra.format.setBackground(palette[index % len(palette)])
            extra.format.setToolTip(name or client_id)
            selections.append(extra)

        self.setExtraSelections(selections)

    def _emit_cursor(self) -> None:
        c = self.textCursor()
        self.cursor_changed.emit(c.position(), c.anchor())