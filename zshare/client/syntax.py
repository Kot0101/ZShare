from __future__ import annotations

import keyword
import re

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat


class PythonHighlighter(QSyntaxHighlighter):
    def __init__(self, document) -> None:
        super().__init__(document)
        self.rules: list[tuple[QRegularExpression, QTextCharFormat]] = []
        kw = QTextCharFormat(); kw.setForeground(QColor("#ff79c6")); kw.setFontWeight(QFont.Bold)
        for word in keyword.kwlist:
            self.rules.append((QRegularExpression(rf"\b{re.escape(word)}\b"), kw))
        string = QTextCharFormat(); string.setForeground(QColor("#f1fa8c"))
        self.rules.append((QRegularExpression(r"'[^'\\]*(\\.[^'\\]*)*'"), string))
        self.rules.append((QRegularExpression(r'"[^"\\]*(\\.[^"\\]*)*"'), string))
        comment = QTextCharFormat(); comment.setForeground(QColor("#6272a4")); comment.setFontItalic(True)
        self.rules.append((QRegularExpression(r"#[^\n]*"), comment))
        number = QTextCharFormat(); number.setForeground(QColor("#bd93f9"))
        self.rules.append((QRegularExpression(r"\b\d+(\.\d+)?\b"), number))

    def highlightBlock(self, text: str) -> None:
        for pattern, fmt in self.rules:
            it = pattern.globalMatch(text)
            while it.hasNext():
                match = it.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), fmt)
