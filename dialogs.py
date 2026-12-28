"""Общие окна редактора Arbor."""
import base64
import re
from PyQt5 import sip

from PyQt5.QtCore import Qt, QSize, QEventLoop, QEvent
from PyQt5.QtGui import QPixmap, QPainter, QFont, QColor, QIcon, QPalette
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
    QTextEdit, QComboBox, QAbstractSpinBox, QFrame, QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QMenu, QWidget, QFileDialog, QShortcut, QWidgetAction,
)
from i18n import QLabel, QPushButton, QTableWidgetItem, QMenu, tr


def plain(text):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    return label


DARK_COLORS = {
    '#26253b':'#eeeaf8', '#302f3c':'#eeeaf8', '#39354e':'#f3edff',
    '#625f78':'#c3bad6', '#626275':'#bcb4ce', '#68687b':'#bcb4ce',
    '#57566a':'#ccc3df', '#747287':'#bcb4ce', '#513bc8':'#d7c8ff',
    '#503bc2':'#cfbdff', '#593bf1':'#cfbdff', '#624ad8':'#8872ee',
    '#513bb9':'#d7c8ff', '#40359d':'#d7c8ff', '#392887':'#d7c8ff',
    '#f5f5fa':'#302a40', '#f6f6fb':'#302a40', '#f7f6fc':'#302a40',
    '#f4f2ff':'#362e50', '#f0edff':'#362e50', '#efecff':'#362e50',
    '#edeafd':'#362e50', '#eeebff':'#362e50', '#f8f7ff':'#302a40',
    '#d6d6df':'#474056', '#e4e4ee':'#3e364e', '#e3e4ee':'#3e364e',
    '#e6e5ef':'#3e364e', '#e1e3ef':'#474056', '#e2e2ed':'#474056',
    '#ececf3':'#3e364e', '#e3e3ed':'#474056', '#f3f3f8':'#302a40',
    '#f1f0f6':'#302a40', '#e6e5ee':'#3e364e', '#f6f5ff':'#362e50',
    '#d6d5df':'#474056', '#ded9ff':'#493b65', '#e5e1fc':'#403553',
    '#e8e7ed':'#403850', '#ecebf2':'#3e364e', '#f7f7fa':'#302a40',
    '#636278':'#c3bad6', '#28263b':'#eeeaf8', '#44339c':'#d7c8ff',
    '#ede8ff':'#362e50', '#d6d4e4':'#575066', '#686b82':'#bcb4ce',
}


def input_style(dark, soft_border=False):
    border, hover, focus = (('#51495f','#746986','#a08ae9') if dark else
                            ('#d4d2de','#aba5bd','#7862d5'))
    if soft_border:
        border = 'rgba(125,115,148,65)' if dark else 'rgba(108,100,135,45)'

    return f"""
        QLineEdit, QTextEdit, QComboBox, QAbstractSpinBox {{
            border:1px solid {border}; border-radius:5px;
        }}
        QLineEdit:hover, QTextEdit:hover, QComboBox:hover, QAbstractSpinBox:hover {{
            border-color:{hover};
        }}
        QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QAbstractSpinBox:focus {{
            border-color:{focus};
        }}
        QAbstractSpinBox QLineEdit, QComboBox QLineEdit {{border:none}}
    """


def theme_styles(widget,dark):
    if not hasattr(widget,'light_palette'):
        widget.light_palette=widget.palette()
    palette=QPalette(widget.light_palette)
    if dark:
        colors={
            QPalette.Window:'#242031', QPalette.Base:'#211d2c',
            QPalette.AlternateBase:'#302a40', QPalette.Button:'#302a40',
            QPalette.WindowText:'#eeeaf8', QPalette.Text:'#eeeaf8',
            QPalette.ButtonText:'#eeeaf8', QPalette.Highlight:'#554275',
            QPalette.HighlightedText:'#fffaff', QPalette.ToolTipBase:'#342b47',
            QPalette.ToolTipText:'#f3edff', QPalette.Link:'#cfbdff',
            QPalette.Mid:'#474056', QPalette.Dark:'#181522',
            QPalette.Light:'#554b69', QPalette.PlaceholderText:'#bcb4ce',
        }
        for role,color in colors.items():
            palette.setColor(role,QColor(color))
        for role in (QPalette.WindowText,QPalette.Text,QPalette.ButtonText):
            palette.setColor(QPalette.Disabled,role,QColor('#9890a8'))
    widget.setPalette(palette)
    if isinstance(widget,QDialog):
        widget.setAttribute(Qt.WA_StyledBackground,dark)
    soft_border = bool(widget.property("softInputBorders"))
    fields = input_style(dark, soft_border)
    if widget.property("readingMode"):
        fields+="""
            QLineEdit[readingField="true"], QTextEdit[readingField="true"],
            QComboBox[readingField="true"] {background:transparent;border-color:transparent}
            QLineEdit[readingField="true"]:focus, QTextEdit[readingField="true"]:focus,
            QComboBox[readingField="true"]:focus {border-color:palette(mid)}
            QComboBox[readingField="true"]::down-arrow {image:none}
        """

    story_border = 'rgba(190,190,190,42)' if dark else 'rgba(90,90,90,38)'
    fields+=f"""
        QTextEdit#lifeStoryField {{border-color:{story_border}}}
        QTextEdit#lifeStoryField[readingField="true"] {{border-color:{story_border}}}
    """
    for child in [widget,*widget.findChildren(QWidget)]:
        source=getattr(child,'light_sheet',None)
        if source is None:
            source=child.light_sheet=child.styleSheet()
        if dark and child is not widget:
            child.setPalette(palette)
        elif not dark and child is not widget:
            child.setPalette(QPalette())
        is_field = isinstance(child,(QLineEdit,QTextEdit,QComboBox,QAbstractSpinBox))
        if not source and child is not widget and not dark and not is_field:
            child.setStyleSheet(source)
            continue
        if dark:
            style=re.sub(r'((?:background|background-color):\s*)(?:white|#fff(?:fff)?)(?=[;\s}])',
                         r'\1#242031',source)
            style=re.sub(r'#[0-9a-fA-F]{6}\b',lambda m:DARK_COLORS.get(m[0],m[0]),style)
            if style.strip() and '{' not in style:
                style='* {'+style+'}'
            style+='''
                    QWidget,QDialog {
                        background:#242031;color:#eeeaf8}
                    QLabel {color:#eeeaf8}
                    QLineEdit,QTextEdit,QPlainTextEdit,QSpinBox,QComboBox,QAbstractItemView {
                        background:#211d2c;color:#eeeaf8;selection-background-color:#554275;
                        selection-color:#fffaff}
                    QListWidget#eventList {background:#242031}
                    QListWidget#eventList::item:hover {background:#302a40}
                    QListWidget#eventList::item:selected {background:#403553;color:#fffaff}
                    QPushButton {background:#302a40;color:#eeeaf8}
                    QPushButton:hover {background:#423652;color:#fffaff}
                    QPushButton:disabled {background:#2b2638;color:#9890a8}
                    QPushButton#main,QPushButton#primary,QPushButton#newRelative {
                        background:#6048d8;color:white}
                    QPushButton#danger {background:#a93047;color:white}
                    QPushButton#portrait {background:#362e50;color:#cfbdff}
                    QPushButton#photoLink {background:#242031;color:#cfbdff}
                    QPushButton#biographyButton {background:rgba(133,155,178,26);color:#f5f8fc;border-color:rgba(133,155,178,72)}
                    QPushButton#biographyButton:hover {background:rgba(133,155,178,46);border-color:rgba(133,155,178,110)}
                    QPushButton#biographyButton:focus {border-color:#a08ae9}
                    QPushButton#sectionRow,QPushButton#sectionRow:checked,QPushButton#sectionRow:hover {
                        background:transparent;color:#eeeaf8;border:0}
                    QLabel#sectionTitle,QLabel#sectionHint {background:transparent}
                    QLabel#sectionTitle {font:bold 18px "DejaVu Serif";color:#eeeaf8}
                    QLabel#sectionHint {font-size:13px;color:#efbe91;background:#44342e;padding:5px 10px;border-radius:5px}
                    QProgressBar {background:#403850;color:#eeeaf8}
                    QTabWidget::pane {background:#242031;border:1px solid #474056}
                    QTabBar::tab {background:#302a40;color:#c3bad6;padding:8px 12px}
                    QTabBar::tab:selected {background:#403553;color:#fffaff}
                    QHeaderView::section {background:#302a40;color:#ccc3df;border:0;padding:9px 6px}
                    QToolTip {background:#342b47;color:#f3edff;border:1px solid #625477}
                    QComboBox QAbstractItemView {background:#211d2c;color:#eeeaf8;
                        selection-background-color:#554275;selection-color:#fffaff}
                    QScrollBar {background:#242031}
                    QScrollBar::handle {background:#575066;border-radius:4px;min-width:24px;min-height:24px}
                    QScrollBar::add-page,QScrollBar::sub-page {background:transparent}
                '''

        else:
            style=source
        if child is widget and dark and isinstance(widget,QDialog):
            style+='QDialog {background:#242031;color:#eeeaf8}'
        if is_field or (child is widget and soft_border):
            if style.strip() and "{" not in style:
                style="* {"+style+"}"
            style+=fields
        child.setStyleSheet(style)


def dark_enabled(widget):
    while widget is not None:
        if hasattr(widget,'dark_mode'):
            return widget.dark_mode
        widget=widget.parentWidget()
    return False


class DialogOverlay(QWidget):
    def __init__(self,host):
        super().__init__(host)
        self.setObjectName('dialogOverlay')
        # Capture once before disabling the main window, shared by nested dialogs.
        background=host.grab()
        self.backdrop=background.scaled(
            max(1,host.width()//6),max(1,host.height()//6),
            Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
        self.backdrop.setDevicePixelRatio(1)
        self.layout=QHBoxLayout(self)
        self.layout.setContentsMargins(16,16,16,16)
        host.installEventFilter(self)
        self.setGeometry(host.rect())

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(self.rect(),self.backdrop)
        painter.fillRect(self.rect(),QColor(18,15,32,78))

    def eventFilter(self,watched,event):
        if watched is self.parent() and event.type()==QEvent.Resize:
            self.setGeometry(watched.rect())
        return super().eventFilter(watched,event)

    def mousePressEvent(self,event):
        event.accept()

    def wheelEvent(self,event):
        event.accept()


class DialogResizeGrip(QWidget):
    def __init__(self,dialog,overlay,minimum):
        super().__init__(dialog)
        self.dialog=dialog
        self.overlay=overlay
        self.minimum=minimum
        self.setFixedSize(18,18)
        self.setCursor(Qt.SizeFDiagCursor)
        self.setToolTip(tr('Потяните, чтобы изменить размер окна'))
        dialog.installEventFilter(self)
        self.place()

    def place(self):
        self.move(self.dialog.width()-self.width(),self.dialog.height()-self.height())

    def eventFilter(self,watched,event):
        if watched is self.dialog and event.type()==QEvent.Resize:
            self.place()
        return super().eventFilter(watched,event)

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QColor('#c3bad6' if dark_enabled(self) else '#77728d'))
        for offset in (5,9,13):
            painter.drawLine(offset,14,14,offset)

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.start=event.globalPos()
            self.initial=self.dialog.size()
            event.accept()

    def mouseMoveEvent(self,event):
        if event.buttons() & Qt.LeftButton and hasattr(self,'start'):
            delta=event.globalPos()-self.start
            size=self.initial+QSize(delta.x()*2,delta.y()*2)
            limit=self.overlay.size()-QSize(32,32)
            self.dialog.setFixedSize(size.expandedTo(self.minimum).boundedTo(limit))
            event.accept()


class EmbeddedDialog:
    def exec_(self):
        parent=self.parentWidget()
        theme_styles(self,dark_enabled(parent))
        host=parent
        while host is not None and not hasattr(host,'inline_dialogs'):
            host=host.parentWidget()
        if host is None or not host.inline_dialogs:
            return super().exec_()

        overlay=getattr(host,'dialog_overlay',None)
        first=overlay is None
        if first:
            overlay=DialogOverlay(host)
            host.dialog_overlay=overlay
            previous_enabled=[(widget,widget.isEnabled()) for widget in
                              host.findChildren(QWidget,options=Qt.FindDirectChildrenOnly)
                              if widget is not overlay and widget is not self]
            shortcuts=[(shortcut,shortcut.isEnabled()) for shortcut in host.findChildren(QShortcut)
                       if shortcut.parent() is not self and not self.isAncestorOf(shortcut.parent())]
            for widget,_ in previous_enabled+shortcuts:
                widget.setEnabled(False)
            previous=None
        else:
            previous=overlay.layout.itemAt(0).widget()
            overlay.layout.removeWidget(previous)
            previous.hide()

        self.dialog_parent=parent
        flags=self.windowFlags()
        size=self.size()
        minimum,maximum=self.minimumSize(),self.maximumSize()
        focus=self.focusWidget()
        self.setParent(overlay,Qt.Widget)
        self.setResult(QDialog.Rejected)
        overlay.layout.addWidget(self,0,Qt.AlignCenter)
        self.setFixedSize(size.boundedTo(overlay.size()-QSize(32,32))
                          .expandedTo(self.minimumSizeHint()))
        grip=None
        if host.inline_resize:
            grip=DialogResizeGrip(self,overlay,self.minimumSizeHint().expandedTo(minimum))
            grip.show()
            grip.raise_()
        loop=QEventLoop()
        self.finished.connect(loop.quit)
        escape=QShortcut(Qt.Key_Escape,self,activated=self.reject)
        escape.setContext(Qt.WidgetWithChildrenShortcut)
        overlay.show()
        overlay.raise_()
        self.show()
        (focus or self).setFocus()
        if self.isVisible():
            loop.exec_()
        result=self.result()
        self.finished.disconnect(loop.quit)
        escape.setEnabled(False)
        escape.deleteLater()
        if grip is not None:
            self.removeEventFilter(grip)
            grip.hide()
            grip.deleteLater()
        overlay.layout.removeWidget(self)
        self.hide()
        self.setParent(parent,flags)
        self.setMinimumSize(minimum)
        self.setMaximumSize(maximum)
        if previous is not None:
            overlay.layout.addWidget(previous,0,Qt.AlignCenter)
            previous.show()
            (previous.focusWidget() or previous).setFocus()
        else:
            overlay.hide()
            host.dialog_overlay=None
            for widget,enabled in previous_enabled+shortcuts:
                if not sip.isdeleted(widget):
                    widget.setEnabled(enabled)
            overlay.deleteLater()
        return result


class EmbeddedFileDialog(EmbeddedDialog,QFileDialog):
    pass


def choose_file(parent,title,directory,filters,save=False):
    host=parent.window()
    while host is not None and not hasattr(host,'inline_dialogs'):
        host=host.parentWidget()
    if host is None or not (host.inline_dialogs or dark_enabled(host)):
        method=QFileDialog.getSaveFileName if save else QFileDialog.getOpenFileName
        return method(parent,tr(title),directory,tr(filters))
    dialog=EmbeddedFileDialog(parent)
    dialog.setOption(QFileDialog.DontUseNativeDialog)
    dialog.setWindowTitle(tr(title))
    dialog.setNameFilters([tr(entry) for entry in filters.split(';;')])
    if save:
        dialog.selectFile(directory)
    elif directory:
        dialog.setDirectory(directory)
    dialog.setAcceptMode(QFileDialog.AcceptSave if save else QFileDialog.AcceptOpen)
    dialog.setFileMode(QFileDialog.AnyFile if save else QFileDialog.ExistingFile)
    dialog.resize(780,480)
    result=(dialog.selectedFiles()[0],dialog.selectedNameFilter()) if dialog.exec_() else ('','')
    dialog.deleteLater()
    return result


class RowsDialog(EmbeddedDialog,QDialog):
    def __init__(self, parent, title, width=540):
        super().__init__(parent)
        self.setWindowTitle(tr(title))
        self.setMinimumWidth(min(width, 420))
        self.setStyleSheet("""
            QDialog, QWidget {background:white;color:#302f3c;font:14px 'DejaVu Sans'}
            QFrame#head {border-bottom:1px solid #e4e4ee}
            QFrame#foot {border-top:1px solid #e4e4ee}
            QLabel#heading {font:bold 17px 'DejaVu Sans'}
            QLabel#count {background:#f5f5fa;color:#57566a;padding:6px 11px;border-radius:7px;font-size:13px}
            QLineEdit,QTextEdit,QPushButton {border:1px solid #d6d6df;border-radius:8px;
                padding:8px 12px;min-height:20px}
            QLineEdit:focus,QTextEdit:focus,QPushButton:hover {border-color:#6b58d8}
            QPushButton#main {background:#6048e8;color:white;border-color:#6048e8;padding:8px 19px}
            QPushButton#main:hover {background:#513bcb}
            QPushButton#danger {background:#bf3848;color:white;border-color:#bf3848}
            QPushButton:disabled,QPushButton#main:disabled {background:#f3f3f8;color:#898899;border-color:#e4e4ee}
            QTableWidget {border:0;outline:0;selection-background-color:#efecff;selection-color:#40359d}
            QTableWidget::item {border:0;border-bottom:1px solid #ececf3;padding:6px}
            QTableWidget::item:hover:!selected {background:#f7f6fc}
            QHeaderView::section {background:#f6f6fb;border:0;color:#626275;
                padding:9px 6px;font-size:13px}
            QScrollBar:vertical {width:8px;background:white}
            QScrollBar::handle:vertical {background:#d6d4e4;border-radius:4px;min-height:28px}
        """)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        def strip(name):
            frame = QFrame()
            frame.setObjectName(name)
            row = QHBoxLayout(frame)
            row.setContentsMargins(22,14,22,14)
            row.setSpacing(10)
            outer.addWidget(frame)
            return row
        head = strip('head')
        heading = plain(title)
        heading.setWordWrap(True)
        heading.setObjectName('heading')
        head.addWidget(heading,1)
        self.badge = plain('')
        self.badge.setObjectName('count')
        self.badge.hide()
        head.addWidget(self.badge)
        body_surface=QWidget()
        body_surface.setObjectName('rowsBody')
        body_surface.setAttribute(Qt.WA_StyledBackground)
        self.body = QVBoxLayout(body_surface)
        self.body.setContentsMargins(22,18,22,18)
        self.body.setSpacing(14)
        outer.addWidget(body_surface,1)
        self.footer = strip('foot')
        self.footer.addStretch()
        self.resize(width,200)

    def action(self, title, callback, kind=''):
        button = QPushButton(title)
        button.setObjectName(kind)
        button.setAutoDefault(False)
        button.clicked.connect(callback)
        self.footer.addWidget(button)
        return button


def prompt(parent,title,label,text='',multiline=False,*,confirm_changes=False):
    class PromptDialog(RowsDialog):
        def reject(self):
            if confirm_changes and read()!=text:
                choice=RowsDialog(self,'Сохранить изменения?',540)
                hint=plain('В заметке есть несохранённые изменения.')
                hint.setWordWrap(True)
                choice.body.addWidget(hint)
                choice.action('Продолжить редактирование',choice.reject)
                discard=2
                choice.action('Не сохранять',lambda:choice.done(discard),'danger')
                choice.action('Сохранить',choice.accept,'main').setEnabled(bool(read().strip()))
                result=choice.exec_()
                choice.deleteLater()
                if result==QDialog.Accepted:
                    self.accept()
                elif result==discard:
                    super().reject()
            else:
                super().reject()

    dialog = PromptDialog(parent,title,610 if multiline else 540)
    row = QHBoxLayout()
    caption = plain(label)
    caption.setStyleSheet('color:#626275;font-size:13px')
    caption.setMinimumWidth(142)
    row.addWidget(caption,0,Qt.AlignTop if multiline else Qt.AlignVCenter)
    field = QTextEdit() if multiline else QLineEdit()
    caption.setBuddy(field)
    if multiline:
        field.setAcceptRichText(False)
        field.setPlainText(text)
        field.setMinimumHeight(190)
    else:
        field.setText(text)
        field.selectAll()
    read = field.toPlainText if multiline else field.text
    row.addWidget(field,1)
    dialog.body.addLayout(row)
    dialog.action('Отмена',dialog.reject)
    save = dialog.action('Сохранить',dialog.accept,'main')
    save.setDefault(True)
    def validate():
        save.setEnabled(bool(read().strip()))
    field.textChanged.connect(validate)
    validate()
    field.setFocus()
    accepted = dialog.exec_()
    result = read(), bool(accepted)
    dialog.deleteLater()
    return result


def message(parent,title,text,confirm=None,*,confirm_style='danger'):
    dialog = RowsDialog(parent,title)
    body = plain(text)
    body.setWordWrap(True)
    body.setTextInteractionFlags(Qt.TextSelectableByMouse)
    dialog.body.addWidget(body)
    if confirm:
        dialog.action('Отмена',dialog.reject).setDefault(True)
    dialog.action(confirm or 'Понятно',dialog.accept,confirm_style if confirm else 'main')
    result = dialog.exec_()
    dialog.deleteLater()
    return bool(result)


def preview_photo(parent,encoded):
    dialog = RowsDialog(parent,'Фотография',670)
    pix = QPixmap()
    pix.loadFromData(base64.b64decode(encoded))
    label = QLabel()
    label.setAlignment(Qt.AlignCenter)
    height = min(520,dialog.screen().availableGeometry().height()-230)
    label.setPixmap(pix.scaled(620,height,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    dialog.body.addWidget(label)
    dialog.action('Закрыть',dialog.accept,'main')
    dialog.exec_()
    dialog.deleteLater()


def popup(parent, menu_type=QMenu):
    menu = menu_type(parent)
    menu.aboutToHide.connect(menu.deleteLater)
    menu.setStyleSheet("""
        QMenu {background:white;border:1px solid #e3e3ed;padding:5px;color:#302f3c}
        QMenu::item {padding:10px 20px;border-radius:6px}
        QMenu::item:selected {background:#efecff;color:#513bc8}
        QMenu::item:disabled {color:#9998aa}
        QMenu::separator {height:1px;background:#e4e4ee;margin:5px 10px}
    """)
    theme_styles(menu,dark_enabled(parent))
    return menu


def add_delete_action(menu,callback,enabled):
    action=QWidgetAction(menu)
    button=QPushButton('Удалить персону')
    hover='#48242e' if dark_enabled(menu) else '#fff0f2'
    red='#ff8294' if dark_enabled(menu) else '#c32640'
    button.setStyleSheet(f"""
        QPushButton {{text-align:left;border:0;border-radius:6px;padding:10px 20px}}
        QPushButton:hover,QPushButton:focus {{background:{hover};color:{red}}}
        QPushButton:disabled {{color:#9998aa}}
    """)
    action.setText(button.text())
    action.setDefaultWidget(button)
    action.setEnabled(enabled)
    button.setEnabled(enabled)
    button.clicked.connect(action.trigger)
    action.triggered.connect(menu.close)
    action.triggered.connect(callback)
    menu.addAction(action)
    return action


def portrait(person,size,dark=False):
    source = QPixmap()
    if person.get('photo'):
        source.loadFromData(base64.b64decode(person['photo']))
    if not source.isNull():
        source = source.scaled(size,size,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation)
        return QIcon(source.copy((source.width()-size)//2,(source.height()-size)//2,size,size))
    pix = QPixmap(size,size)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor('#362e50' if dark else '#edeafd'))
    painter.drawRoundedRect(pix.rect(),9,9)
    painter.setFont(QFont('DejaVu Sans',10,QFont.Bold))
    painter.setPen(QColor('#cfbdff' if dark else '#624ad8'))
    painter.drawText(pix.rect(),Qt.AlignCenter,''.join(w[0] for w in person['name'].split()[:2]).upper())
    painter.end()
    return QIcon(pix)


class Directory(RowsDialog):
    def __init__(self,parent,photos=False):
        super().__init__(parent,'Фотографии' if photos else 'Список персон',760)
        self.resize(760,min(630,self.screen().availableGeometry().height()-70))
        self.query = QLineEdit()
        self.query.setClearButtonEnabled(True)
        self.query.setPlaceholderText(tr('Поиск по имени, месту или дате'))
        self.body.addWidget(self.query)
        table = self.table = QTableWidget(0,3)
        table.setHorizontalHeaderLabels([tr(label) for label in ('Персона','Дата рождения','Место рождения')])
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.SingleSelection)
        table.setMinimumWidth(495)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setShowGrid(False)
        table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(86 if photos else 58)
        table.setIconSize(QSize(68,68) if photos else QSize(38,38))
        table.setTextElideMode(Qt.ElideRight)
        header = table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft|Qt.AlignVCenter)
        header.setSectionResizeMode(QHeaderView.Stretch)
        header.setSectionResizeMode(1,QHeaderView.Fixed)
        table.setColumnWidth(1,151)
        table.setWordWrap(False)
        self.body.addWidget(table,1)
        self.empty = plain('')
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setWordWrap(True)
        self.empty.setStyleSheet('color:#68687b')
        self.body.addWidget(self.empty,1)
        for key,d in parent.people.items():
            if photos and not d.get('photo'):
                continue
            row = table.rowCount()
            table.insertRow(row)
            name = ' '.join(filter(None,[d['name'],d.get('patronymic')]))
            for col,value in enumerate([name,d.get('born') or '—',d.get('place') or '—']):
                cell = QTableWidgetItem(value)
                cell.setToolTip(tr(value))
                table.setItem(row,col,cell)
            item = table.item(row,0)
            item.setIcon(portrait(d,table.iconSize().width(),dark_enabled(parent)))
            item.setData(Qt.UserRole,key)
            item.setData(Qt.UserRole+1,' '.join(filter(None,[name,d.get('maiden'),d.get('born'),
                d.get('place'),d.get('residence')])).casefold())
        self.action('Закрыть',self.reject)
        self.show_tree = self.action('Показать на древе',self.accept)
        self.open_card = self.action('Открыть карточку',lambda:self.done(2),'main')
        table.itemActivated.connect(lambda _:self.accept())
        self.query.returnPressed.connect(lambda:self.show_tree.click())
        self.query.textChanged.connect(self.filter)
        self.badge.show()
        self.filter('')
        self.query.setFocus()

    def filter(self,text):
        words = text.casefold().split()
        visible = []
        for row in range(self.table.rowCount()):
            data = self.table.item(row,0).data(Qt.UserRole+1)
            match = all(word in data for word in words)
            self.table.setRowHidden(row,not match)
            if match:
                visible.append(row)
        self.badge.setText(f'{len(visible)} из {self.table.rowCount()}')
        self.empty.setText('Ничего не найдено. Измените запрос.' if self.table.rowCount()
                           else 'Добавьте фотографию в карточке персоны.')
        self.empty.setVisible(not visible)
        self.table.setVisible(bool(visible))
        self.open_card.setEnabled(bool(visible))
        self.show_tree.setEnabled(bool(visible))
        if visible and self.table.currentRow() not in visible:
            self.table.selectRow(visible[0])

    def selected_key(self):
        row = self.table.currentRow()
        if row>=0 and not self.table.isRowHidden(row):
            return self.table.item(row,0).data(Qt.UserRole)
