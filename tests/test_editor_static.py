from pathlib import Path


EDITOR_SOURCE = Path("zshare/client/editor.py").read_text()


def test_editor_has_no_merge_conflict_markers():
    assert "<<<<<<<" not in EDITOR_SOURCE
    assert "=======" not in EDITOR_SOURCE
    assert ">>>>>>>" not in EDITOR_SOURCE


def test_editor_preserves_save_shortcut_and_multi_cursor_state():
    assert "save_requested = Signal()" in EDITOR_SOURCE
    assert "activated=self.save_requested.emit" in EDITOR_SOURCE
    assert "self._remote_cursors" in EDITOR_SOURCE
    assert "def _render_remote_cursors" in EDITOR_SOURCE


def test_editor_uses_qt_structured_change_events_not_keypress_full_diff():
    assert "contentsChange.connect" in EDITOR_SOURCE
    assert "def keyPressEvent" not in EDITOR_SOURCE
    assert "_diff_to_op" not in EDITOR_SOURCE
    assert "before = self.toPlainText()" not in EDITOR_SOURCE
