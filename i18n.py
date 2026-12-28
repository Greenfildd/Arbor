"""Presentation strings for Arbor. Stored values remain language independent."""
import re
from pathlib import Path
from PyQt5 import QtWidgets as QtW
from PyQt5.QtCore import Qt

_language = 'ru'
_catalog = dict(line.split('|', 1) for line in
                Path(__file__).with_name('en.txt').read_text(encoding='utf-8').splitlines()
                if '|' in line)


def set_language(language):
    global _language
    _language = language


def tr(text):
    if _language != 'en' or not isinstance(text, str):
        return text
    if text in _catalog:
        return _catalog[text]
    for russian, english in _patterns:
        match = russian.fullmatch(text)
        if match:
            return english.format(*match.groups())
    return text


_patterns = [
    (re.compile(re.escape(source).replace(r'\{\}', '(.+?)')), target)
    for source, target in _catalog.items() if '{}' in source
]


class DisplayText:
    def __init__(self, *args, **kwargs):
        if args and isinstance(args[0], str):
            args = (tr(args[0]), *args[1:])
        super().__init__(*args, **kwargs)

    def setText(self, text):
        super().setText(tr(text))


class QLabel(DisplayText, QtW.QLabel):
    pass


class QPushButton(DisplayText, QtW.QPushButton):
    pass


class QCheckBox(DisplayText, QtW.QCheckBox):
    pass


class QListWidgetItem(DisplayText, QtW.QListWidgetItem):
    pass


class QTableWidgetItem(DisplayText, QtW.QTableWidgetItem):
    pass


class QListWidget(QtW.QListWidget):
    def addItem(self, item):
        super().addItem(tr(item))


class QTabBar(QtW.QTabBar):
    def addTab(self, *args):
        return super().addTab(*args[:-1], tr(args[-1]))

    def setTabText(self, index, text):
        super().setTabText(index, tr(text))


class QMenu(QtW.QMenu):
    def addAction(self, *args):
        return super().addAction(*(tr(arg) for arg in args))


class QComboBox(QtW.QComboBox):
    """Expose the original item strings to existing business logic."""
    def addItem(self, text, *args):
        super().addItem(tr(text), *args)
        if isinstance(text, str):
            self.setItemData(self.count()-1, text, Qt.UserRole + 1)

    def addItems(self, texts):
        for text in texts:
            self.addItem(text)

    def itemText(self, index):
        original = self.itemData(index, Qt.UserRole + 1)
        return original if original is not None else super().itemText(index)

    def currentText(self):
        return self.itemText(self.currentIndex())

    def setCurrentText(self, text):
        index = next((i for i in range(self.count()) if self.itemText(i) == text), -1)
        if index >= 0:
            self.setCurrentIndex(index)
        else:
            super().setCurrentText(text)
