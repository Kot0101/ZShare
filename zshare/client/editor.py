from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCursor, QTextEdit, QKeySequence, QShortcut
from PySide6.QtWidgets import QPlainTextEdit

from zshare.client.syntax import PythonHighlighter
from zshare.common.text_ops import TextOp


class CodeEditor(QPlainTextEdit):
    local_edit = Signal(object)
    cursor_changed = Signal(int, int)

    def __init__(self) -> None:
        super().__init__()
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
        self.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'JetBrains Mono', monospace; font-size: 13px; }")
        self.highlighter = PythonHighlighter(self.document())
        self._applying_remote = False
        self.textCursor().positionChanged if False else None
        self.cursorPositionChanged.connect(self._emit_cursor)
        QShortcut(QKeySequence.Save, self, activated=lambda: None)

    def set_snapshot(self, text: str) -> None:
        self._applying_remote = True
        self.setPlainText(text)
        self._applying_remote = False

    def keyPressEvent(self, event) -> None:
        before = self.toPlainText()
        cursor = self.textCursor()
        start = cursor.selectionStart()
        end = cursor.selectionEnd()
        super().keyPressEvent(event)
        if self._applying_remote:
            return
        after = self.toPlainText()
        if before == after:
            return
        op = self._diff_to_op(before, after, start, end)
        if op:
            self.local_edit.emit(op)

    def _diff_to_op(self, before: str, after: str, sel_start: int, sel_end: int) -> TextOp | None:
        prefix = 0
        max_prefix = min(len(before), len(after))
        while prefix < max_prefix and before[prefix] == after[prefix]:
            prefix += 1
        suffix = 0
        while (suffix < len(before) - prefix and suffix < len(after) - prefix and
               before[len(before) - 1 - suffix] == after[len(after) - 1 - suffix]):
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
            if op.start <= cursor_pos: cursor_pos += len(op.text)
        elif op.kind == "delete":
            text = text[:op.start] + text[op.end:]
            if op.start < cursor_pos: cursor_pos = max(op.start, cursor_pos - (op.end - op.start))
        else:
            text = text[:op.start] + op.text + text[op.end:]
            if op.start < cursor_pos: cursor_pos = op.start + len(op.text)
        self.setPlainText(text)
        c = self.textCursor(); c.setPosition(min(cursor_pos, len(text))); self.setTextCursor(c)
        self._applying_remote = False

    def show_remote_cursor(self, client_id: str, name: str, cursor: int, selection: tuple[int, int] | list[int] | None) -> None:
        selections = []
        extra = QTextEdit.ExtraSelection()
        extra.cursor = QTextCursor(self.document())
        extra.cursor.setPosition(max(0, min(cursor, len(self.toPlainText()))))
        if selection:
            extra.cursor.setPosition(selection[0]); extra.cursor.setPosition(selection[1], QTextCursor.KeepAnchor)
        extra.format.setBackground(QColor(80, 250, 123, 90))
        extra.format.setToolTip(name)
        selections.append(extra)
        self.setExtraSelections(selections)

    def _emit_cursor(self) -> None:
        c = self.textCursor()
        self.cursor_changed.emit(c.position(), c.anchor())
