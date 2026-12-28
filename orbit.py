from math import cos, sin, radians

from PyQt5.QtCore import Qt, QEvent, QPoint, QPointF, QRectF, QVariantAnimation, QEasingCurve
from PyQt5.QtGui import QPainter, QColor, QPen, QPainterPath, QPainterPathStroker, QRegion
from PyQt5.QtWidgets import QPushButton

from dialogs import DialogOverlay
from keyboard import physical_letter
from i18n import QPushButton, tr


class RadialButton(QPushButton):
    def __init__(self, role, angle, parent):
        super().__init__(role, parent)
        inner_radius, outer_radius = 163, 263
        half_angle = 15.7
        inner = QRectF(-inner_radius, -inner_radius, 2*inner_radius, 2*inner_radius)
        outer = QRectF(-outer_radius, -outer_radius, 2*outer_radius, 2*outer_radius)
        sector = QPainterPath()
        sector.arcMoveTo(outer, -angle-half_angle)
        sector.arcTo(outer, -angle-half_angle, 2*half_angle)
        sector.arcTo(inner, -angle+half_angle, -2*half_angle)
        sector.closeSubpath()
        rounding = QPainterPathStroker()
        rounding.setWidth(12)
        rounding.setJoinStyle(Qt.RoundJoin)
        self.petal = sector.united(rounding.createStroke(sector))
        radius = (inner_radius + outer_radius) / 2
        bounds = self.petal.boundingRect().toAlignedRect().adjusted(-1,-1,1,1)
        self.offset = bounds.topLeft()
        self.setFixedSize(bounds.size())
        self.petal.translate(-bounds.x(), -bounds.y())
        self.label_center = QPointF(radius*cos(radians(angle)), radius*sin(radians(angle))) - QPointF(self.offset)
        # Keep antialiased edge pixels inside the integer widget mask.
        margin = QPainterPathStroker()
        margin.setWidth(3)
        mask = self.petal.united(margin.createStroke(self.petal))
        self.setMask(QRegion(mask.toFillPolygon().toPolygon()))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        dark = self.parent().parent().dark_mode
        fill = '#302b40' if dark else '#ffffff'
        ink = '#faf8ff' if dark else '#282439'
        if not self.isEnabled():
            ink = '#90899e'
        elif self.isChecked():
            fill, ink = '#6946bf', '#ffffff'
        painter.fillPath(self.petal, QColor(fill))
        outline = QColor(255,255,255,36) if dark else QColor(62,43,105,32)
        painter.setPen(QPen(outline, 1))
        painter.drawPath(self.petal)
        painter.setPen(QColor(ink))
        painter.drawText(QRectF(self.label_center.x()-70, self.label_center.y()-18, 140, 36),
                         Qt.AlignCenter, self.text())


class Orbit(DialogOverlay):
    roles = ('Отец', 'Мать', 'Партнёр', 'Партнёрша', 'Дочь', 'Сын', 'Сестра', 'Брат', 'Друг')

    def __init__(self, host, card, choices, *, parent_selected=None, title='Второй родитель', marks=None):
        super().__init__(host)
        self.card = card
        self.parent_selected = parent_selected
        self.marks = marks
        if parent_selected:
            self.roles = tuple(choices)
        self.radial = not parent_selected and host.relative_menu_style == "radial"
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(tr(title if parent_selected else 'Добавить родственника'))
        bg, ink, border = ('#302b40', '#faf8ff', '#58506a') if host.dark_mode else (
            '#ffffff', '#282439', '#d2cde1')
        self.setStyleSheet(f"""
            QPushButton {{background:{bg}; color:{ink}; border:1px solid {border};
                         border-radius:20px; padding:0; font: 14px 'DejaVu Sans'}}
            QPushButton:checked {{background:#6946bf; color:white; border-color:#ac93ff}}
            QPushButton:disabled {{background:{bg}; color:#90899e; border-color:{border}}}
        """)
        self.buttons = []
        self.available = []
        for index, role in enumerate(self.roles):
            if parent_selected:
                button = QPushButton(self)
                button.setFixedSize(196, 46)
                button.setToolTip(tr(role))
                button.setText(button.fontMetrics().elidedText(role, Qt.ElideRight, 172))
            elif self.radial:
                button = RadialButton(role, -110 + 40*index, self)
            else:
                button = QPushButton(role, self)
                button.setFixedSize(124, 42)
            button.setFocusPolicy(Qt.NoFocus)
            button.setCheckable(True)
            button.setEnabled(role in choices)
            if button.isEnabled():
                self.available.append(index)
                button.setCursor(Qt.PointingHandCursor)
                button.installEventFilter(self)
                button.clicked.connect(lambda checked, i=index: self.finish(i))
            else:
                button.setToolTip(tr('Родитель уже указан'))
            self.buttons.append(button)
        self.highlight(self.available[0])
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(170)
        self.animation.setStartValue(0.86)
        self.animation.setEndValue(1.0)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        self.animation.valueChanged.connect(self.place)
        self.place(0.86)
        self.show()
        self.raise_()
        self.setFocus()
        if not self.radial:
            self.animation.start()

    def place(self, scale):
        for i, button in enumerate(self.buttons):
            if self.radial:
                button.move(self.rect().center()+button.offset)
                continue
            if self.parent_selected:
                angle = radians(-90 + 360*i/len(self.buttons))
                offset = QPoint(round(295*cos(angle)), round(196*sin(angle)))
                button.move(self.rect().center()+offset-button.rect().center())
                continue
            angle = radians(-110 + 40*i)
            offset = QPoint(round(216*scale*cos(angle)), round(196*scale*sin(angle)))
            button.move(self.rect().center()+offset-button.rect().center())

    def resizeEvent(self, event):
        if hasattr(self, "animation"):
            self.place(self.animation.currentValue())

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.radial:
            p.fillRect(self.rect(), QColor(19,16,30,95 if self.parent().dark_mode else 35))
        p.translate(self.rect().center())
        p.setPen(QPen(QColor(192,174,239,155) if self.parent().dark_mode else QColor(75,53,128,100), 1))
        if self.parent_selected:
            p.drawEllipse(QPoint(0,0),295,196)
            p.setPen(QColor('#faf8ff' if self.parent().dark_mode else '#282439'))
            p.drawText(QRectF(-140,-158,280,32), Qt.AlignCenter, self.accessibleName())
        elif not self.radial:
            p.drawEllipse(QPoint(0,0),216,196)
        p.translate(0,-79)
        self.card.paint(p, None, self, preview=True)

    def highlight(self, index):
        self.index = index
        for i, button in enumerate(self.buttons):
            button.setChecked(i == index)
            if self.marks is not None and i in self.marks:
                prefix='✓  ' if self.marks[i] else ''
                button.setText(prefix+button.fontMetrics().elidedText(tr(self.roles[i]),Qt.ElideRight,148))

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Enter and watched in self.buttons:
            self.highlight(self.buttons.index(watched))
        return super().eventFilter(watched, event)

    def event(self, event):
        if event.type() == QEvent.ShortcutOverride:
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            self.finish()
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.finish(self.index)
        else:
            letter = physical_letter(event) or event.text().lower()
            if key in (Qt.Key_Left, Qt.Key_Up, Qt.Key_Backtab) or letter in {'a','h','w','k','ф','р','ц','л'}:
                step = -1
            elif key in (Qt.Key_Right, Qt.Key_Down, Qt.Key_Tab) or letter in {'d','l','s','j','в','д','ы','о'}:
                step = 1
            else:
                return
            self.highlight(self.available[(self.available.index(self.index)+step) % len(self.available)])

    def mousePressEvent(self, event):
        self.finish()

    def finish(self, index=None):
        if self.marks is not None and index in self.marks:
            self.marks[index]=not self.marks[index]
            self.highlight(index)
            return
        host = self.parent()
        self.hide()
        host.removeEventFilter(self)
        host.dialog_overlay = None
        host.view.setFocus()
        self.deleteLater()
        if index is not None and self.parent_selected:
            self.parent_selected(index)
        elif index is not None:
            host.add(self.card.key, self.roles[index])
