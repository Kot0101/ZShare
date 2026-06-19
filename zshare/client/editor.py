from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QTextCursor, QKeySequence, QShortcut
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from zshare.client.syntax import PythonHighlighter
from zshare.common.text_ops import TextOp, apply_op_to_position


class CodeEditor(QPlainTextEdit):
    local_edit = Signal(object)
    cursor_changed = Signal(int, int)
    save_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
        self.setStyleSheet("QPlainTextEdit { font-family: Consolas, 'JetBrains Mono', monospace; font-size: 13px; }")
        self.highlighter = PythonHighlighter(self.document())
        self._applying_remote = False
        self._loading_snapshot = False
        self._remote_cursors: dict[str, tuple[str, int, tuple[int, int] | None]] = {}
        self.document().contentsChange.connect(self._on_contents_change)
        self.cursorPositionChanged.connect(self._emit_cursor)
        QShortcut(QKeySequence.Save, self, activated=self.save_requested.emit)

    def set_snapshot(self, text: str) -> None:
        self._loading_snapshot = True
        self.setPlainText(text)
        self._loading_snapshot = False
        self._remote_cursors.clear()
        self._render_remote_cursors()

    def _on_contents_change(self, position: int, chars_removed: int, chars_added: int) -> None:
        """Create structured operations from Qt's atomic document changes.

        This avoids full-document diffing on every key press. Qt tells us the
        changed range; only the inserted slice is read from the document.
        """
        if self._applying_remote or self._loading_snapshot:
            return
        inserted = self.toPlainText()[position : position + chars_added] if chars_added else ""
        if chars_removed and chars_added:
            op = TextOp("replace", position, position + chars_removed, inserted)
        elif chars_removed:
            op = TextOp("delete", position, position + chars_removed, "")
        elif chars_added:
            op = TextOp("insert", position, position, inserted)
        else:
            return
        self.local_edit.emit(op)

    def apply_remote_op(self, op: TextOp) -> None:
        """Apply a remote operation without resetting the whole editor.

        A detached QTextCursor mutates the document, while the visible local
        caret is restored to a position shifted by the remote operation.
        """
        self._applying_remote = True
        local = self.textCursor()
        old_pos = local.position()
        old_anchor = local.anchor()
        edit = QTextCursor(self.document())
        edit.setPosition(max(0, min(op.start, self.document().characterCount() - 1)))
        if op.kind == "insert":
            edit.insertText(op.text)
        elif op.kind == "delete":
            edit.setPosition(max(0, min(op.end, self.document().characterCount() - 1)), QTextCursor.KeepAnchor)
            edit.removeSelectedText()
        else:
            edit.setPosition(max(0, min(op.end, self.document().characterCount() - 1)), QTextCursor.KeepAnchor)
            edit.insertText(op.text)
        new_text_length = len(self.toPlainText())
        local.setPosition(max(0, min(apply_op_to_position(old_anchor, op), new_text_length)))
        local.setPosition(max(0, min(apply_op_to_position(old_pos, op), new_text_length)), QTextCursor.KeepAnchor)
        self.setTextCursor(local)
        self._shift_remote_cursors(op)
        self._applying_remote = False

    def show_remote_cursor(self, client_id: str, name: str, cursor: int, selection: tuple[int, int] | list[int] | None) -> None:
        normalized_selection = tuple(selection) if selection else None
        self._remote_cursors[client_id] = (name, cursor, normalized_selection)
        self._render_remote_cursors()

    def remove_remote_cursor(self, client_id: str) -> None:
        self._remote_cursors.pop(client_id, None)
        self._render_remote_cursors()

    def _shift_remote_cursors(self, op: TextOp) -> None:
        shifted: dict[str, tuple[str, int, tuple[int, int] | None]] = {}
        for client_id, (name, cursor, selection) in self._remote_cursors.items():
            shifted_selection = None
            if selection:
                shifted_selection = (apply_op_to_position(selection[0], op), apply_op_to_position(selection[1], op))
            shifted[client_id] = (name, apply_op_to_position(cursor, op), shifted_selection)
        self._remote_cursors = shifted
        self._render_remote_cursors()

    def _render_remote_cursors(self) -> None:
        selections = []
        text_length = len(self.toPlainText())
        palette = [QColor(80, 250, 123, 90), QColor(139, 233, 253, 90), QColor(255, 184, 108, 90)]
        for index, (client_id, (name, cursor, selection)) in enumerate(sorted(self._remote_cursors.items())):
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
