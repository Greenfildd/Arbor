"""Layout-independent shortcuts for the Linux desktop application."""
from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtWidgets import QApplication, QWidget

# Qt's X11 and Wayland backends report XKB keycodes for physical keys.
_XKB_KEYS = {
    25:'w', 27:'r', 38:'a', 39:'s', 40:'d', 41:'f',
    43:'h', 44:'j', 45:'k', 46:'l', 52:'z', 57:'n',
}


def physical_letter(event):
    if QApplication.platformName() in ('xcb','wayland','wayland-egl','offscreen'):
        return _XKB_KEYS.get(event.nativeScanCode())
    return None


class PhysicalShortcuts(QObject):
    def __init__(self, owner, bindings):
        super().__init__(owner)
        self.bindings=bindings
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, target, event):
        if event.type() not in (QEvent.KeyPress,QEvent.ShortcutOverride):
            return False
        owner=self.parent()
        if (not owner.isVisible() or getattr(owner,'dialog_overlay',None) is not None
                or not isinstance(target,QWidget) or target.window() is not owner.window()
                or (target is not owner and not owner.isAncestorOf(target))):
            return False
        letter=physical_letter(event)
        action=self.bindings.get((int(event.modifiers()),letter))
        if action is None:
            return False
        event.accept()
        if event.type()==QEvent.KeyPress:
            action()
        return True
