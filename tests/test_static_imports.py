from pathlib import Path


def test_editor_imports_qtextedit_from_qtwidgets_not_qtgui():
    source = Path("zshare/client/editor.py").read_text()
    assert "from PySide6.QtGui import QColor, QTextCursor, QTextEdit" not in source
    assert "from PySide6.QtWidgets import QPlainTextEdit, QTextEdit" in source
