from family_store import MARKDOWN_FIELDS
from dialogs import EmbeddedDialog, choose_file, message, preview_photo, prompt
from geography import PlacePicker
from keyboard import PhysicalShortcuts, physical_letter
from pathlib import Path
import base64
import calendar
import re
from copy import deepcopy
from PyQt5.QtCore import Qt, QBuffer, QIODevice, QSize, QEvent, QPointF, QTimer
from PyQt5.QtGui import QPainter, QColor, QPainterPath, QPixmap, QIcon, QKeySequence, QIntValidator, QImageReader, QPen
from PyQt5.QtWidgets import (QListWidget, QListWidgetItem, QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QComboBox, QWidget, QScrollArea, QFrame,
    QTabBar, QTextEdit, QFileDialog, QProgressBar, QShortcut, QCheckBox, QAbstractItemView)
from i18n import QLabel, QPushButton, QCheckBox, QListWidget, QListWidgetItem, QComboBox, QTabBar, tr

MONTHS = 'Январь Февраль Март Апрель Май Июнь Июль Август Сентябрь Октябрь Ноябрь Декабрь'.split()
PREFIX = ['', 'ок. ', 'до ', 'после ']
DATE_MONTHS = 'января февраля марта апреля мая июня июля августа сентября октября ноября декабря'.split()


def display_date(value):
    def replace(match):
        day,month,year=match.groups()
        day=int(day) if day else None
        month=int(month)
        if not 1<=month<=12 or (day is not None and not 1<=day<=31):
            return match.group()
        return ' '.join(part for part in (str(day) if day else '',tr(DATE_MONTHS[month-1]),
                                          year if year!='—' else '') if part)

    return re.sub(r'(?<![\d.])(?:(\d{1,2})\.)?(\d{1,2})\.(\d{4}|—)(?![\d.])',replace,value)



def progress(d):
    weights = dict(name=15, surname=10, patronymic=5, maiden=5, photo=15,
                   born=15, place=10, residence=5, bio=10)
    return (sum(v for k,v in weights.items() if d.get(k))
            + 5*(d.get('sex',2)!=2) + 5*(d.get('status','Неизвестно')!='Неизвестно'))


FORM_LABEL_WIDTH = 150
FORM_COLUMN_GAP = 6


def add_map_action(field):
    icon=QPixmap(40,40)
    icon.fill(Qt.transparent)
    painter=QPainter(icon)
    painter.setRenderHint(QPainter.Antialiasing)
    pin=QPainterPath()
    pin.moveTo(20,38)
    pin.cubicTo(16,32,5,23,5,16)
    pin.cubicTo(5,-3,35,-3,35,16)
    pin.cubicTo(35,23,24,32,20,38)
    pin.addEllipse(14,10,12,12)
    painter.fillPath(pin,QColor('#9271ed'))
    painter.end()
    field.setToolTip(tr('Несколько мест можно разделить точкой с запятой'))
    action=field.addAction(QIcon(icon),QLineEdit.TrailingPosition)
    action.setText('Выбрать место на карте')
    action.setToolTip(tr(action.text()))

    def open_map():
        places=[place.strip() for place in field.text().split(';') if place.strip()]
        picker=PlacePicker(field.window(),places[-1] if places else '')
        append=QCheckBox('Добавить к списку')
        if places:
            append.setChecked(True)
            picker.footer.insertWidget(1,append)
        else:
            append.setParent(picker)
            append.hide()
        if picker.exec_():
            if append.isChecked():
                if picker.value not in places:
                    places.append(picker.value)
                    field.setText('; '.join(places))
            else:
                field.setText(picker.value)
        picker.deleteLater()
    action.triggered.connect(open_map)
    field.map_action=action


def form_row(layout,title,control):
    row=QWidget()
    line=QHBoxLayout(row)
    line.setContentsMargins(0,0,0,0)
    label=QLabel(title)
    line.setSpacing(FORM_COLUMN_GAP)
    label.setFixedWidth(FORM_LABEL_WIDTH)
    label.setStyleSheet("color:#626275;font-size:13px")
    label.setWordWrap(True)
    line.addWidget(label)
    if isinstance(control,QWidget):
        label.setBuddy(control)
        line.addWidget(control,1)
    else:
        line.addLayout(control,1)
    layout.addWidget(row)
    return row


def event_date_key(text):
    """Sort dated entries first, using the first date of an interval."""
    match=re.search(r'(?<![\d.])(?:(\d{1,2})\.)?(?:(\d{1,2})\.)?(\d{4})(?!\d)',text)
    if not match:
        return (1,0,0,0)
    day,month,year=match.groups()
    if month is None:
        month,day=day,None
    return (0,int(year),int(month or 0),int(day or 0))


class EventList(QListWidget):
    def __init__(self, on_reorder):
        super().__init__()
        self.setObjectName('eventList')
        self.setStyleSheet("""
            QListWidget#eventList {background:white;border:0;outline:0}
            QListWidget#eventList::item {border:0;padding:6px 10px;border-radius:4px}
            QListWidget#eventList::item:hover {background:#f7f6fa}
            QListWidget#eventList::item:selected {background:#f0edff;color:#44339c}
        """)
        self.on_reorder=on_reorder
        self.setDragDropMode(QAbstractItemView.InternalMove)

    def dropEvent(self,event):
        super().dropEvent(event)
        if event.isAccepted():
            self.on_reorder()


class SectionChevron(QWidget):
    def __init__(self,section):
        super().__init__(section)
        self.section=section
        self.setFixedSize(24,18)
        section.toggled.connect(self.update)

    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(self.width()/2,self.height()/2)
        if self.section.isChecked():
            painter.rotate(90)
        pen=QPen(self.palette().windowText().color(),1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setOpacity(0.7)
        path=QPainterPath(QPointF(-2,-4))
        path.lineTo(2,0)
        path.lineTo(-2,4)
        painter.drawPath(path)


class SectionButton(QPushButton):
    def __init__(self,title,hint):
        super().__init__()
        self.setObjectName('sectionRow')
        self.setAccessibleName(tr(title))
        layout=QHBoxLayout(self)
        layout.setContentsMargins(0,0,10,0)
        layout.setSpacing(FORM_COLUMN_GAP)

        self.title_label=QLabel(title)
        self.title_label.setObjectName('sectionTitle')
        self.setCursor(Qt.PointingHandCursor)
        self.hint=QLabel(hint)
        self.hint.setObjectName('sectionHint')
        self.mark=SectionChevron(self)
        for label in (self.title_label,self.hint,self.mark):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout.addWidget(self.mark,0,Qt.AlignVCenter)
        layout.addWidget(self.title_label,1)
        layout.addWidget(self.hint,0,Qt.AlignVCenter)
        self.setFixedHeight(46)


class Event(QFrame):
    def __init__(self, death, d, reading_mode=False):
        super().__init__()
        self.setObjectName('event')
        self.key = 'died' if death else 'born'
        self.location = 'death_place' if death else 'place'
        noun = 'смерти' if death else 'рождения'
        box=QVBoxLayout(self)
        box.setContentsMargins(0,0,0,0)
        title='Смерть' if death else 'Рождение'
        self.toggle=SectionButton(title,'—')
        self.toggle.setCheckable(True)
        self.toggle.setAccessibleName(tr(title+' • Дата и место'))
        box.addWidget(self.toggle)
        self.body=QWidget()
        box.addWidget(self.body)
        box=QVBoxLayout(self.body)
        box.setContentsMargins(0,4,0,6)
        self.toggle.toggled.connect(self.expand)
        self.expand(False)
        dates=QHBoxLayout()
        self.kind = QComboBox()
        self.kind.addItems(['Дата','Около','До','После','Текст'])
        if not death:
            self.kind.addItem('Между')
        self.kind.setAccessibleName(tr('Тип даты'))
        self.kind.setMinimumContentsLength(4)
        self.kind.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        dates.addWidget(self.kind,3)
        self.day, self.month = QComboBox(), QComboBox()
        self.day.addItems(['День']+[str(n) for n in range(1,32)])
        self.month.addItems(['Месяц']+MONTHS)
        self.year = QLineEdit()
        self.year.setValidator(QIntValidator(1,9999,self))
        self.year.setPlaceholderText(tr('Год'))
        self.free = QLineEdit()
        self.free.setPlaceholderText(tr('Например, весной 1905 года'))
        self.range_fields=[]
        if not death:
            for label in ('Первая дата','Вторая дата'):
                field=QLineEdit()
                field.setPlaceholderText(tr(label))
                field.setAccessibleName(tr(label))
                field.setMinimumWidth(85)
                field.textChanged.connect(self.update_hint)
                dates.addWidget(field,4)
                self.range_fields.append(field)
        self.parts=(self.day,self.month,self.year)
        dates.addWidget(self.free,7)
        for field,width in zip(self.parts,[2,3,2]):
            field.setMinimumWidth(60)
            dates.addWidget(field,width)
        self.date_summary=None
        if reading_mode:
            self.date_summary=QPushButton()
            self.date_summary.setAutoDefault(False)
            self.date_summary.setObjectName('dateSummary')
            self.date_summary.setAccessibleName(tr('Изменить дату '+noun))
            self.date_summary.setProperty('dateSummary',True)
            form_row(box,'Дата '+noun,self.date_summary)
        date_row=form_row(box,'Дата '+noun,dates)
        if self.date_summary is not None:
            done=QPushButton('Готово')
            done.setAutoDefault(False)
            date_row.layout().addWidget(done)
            date_row.hide()

            def edit_date():
                self.date_summary.parentWidget().hide()
                date_row.show()
                self.kind.setFocus()

            def finish_date():
                self.update_hint()
                date_row.hide()
                self.date_summary.parentWidget().show()
                self.date_summary.setFocus()

            self.date_summary.clicked.connect(edit_date)
            done.clicked.connect(finish_date)
        self.place=QLineEdit(d.get(self.location,''))
        add_map_action(self.place)
        form_row(box,'Место '+noun,self.place)
        if not death:
            self.home=QLineEdit(d.get('residence',''))
            add_map_action(self.home)
            form_row(box,'Место проживания',self.home)

        def format_changed(index):
            self.free.setVisible(index==4)
            for w in self.parts:
                w.setVisible(index<4)
            for field in self.range_fields:
                field.setVisible(index==5)

        self.kind.currentIndexChanged.connect(format_changed)
        format_changed(0)
        self.day.currentIndexChanged.connect(self.update_hint)
        self.month.currentIndexChanged.connect(self.update_hint)
        self.year.textChanged.connect(self.update_hint)
        self.free.textChanged.connect(self.update_hint)
        self.kind.currentIndexChanged.connect(self.update_hint)
        raw = d.get(self.key,'')
        if raw:
            self.restore(raw)
        self.update_hint()
        self.open_if_filled()

    def open_if_filled(self):
        if any(self.values().values()):
            self.toggle.setChecked(True)

    def update_hint(self):
        kind=self.kind.currentIndex()
        if kind==5:
            hint=' – '.join(field.text().strip() for field in self.range_fields if field.text().strip())
        elif kind==4:
            years=re.findall(r'(?<!\d)\d{4}(?!\d)',self.free.text())
            hint='–'.join(years[:2])
        else:
            hint=PREFIX[kind]+self.year.text() if self.year.text() else ''
        if self.date_summary is not None:
            hint=display_date(self.date())
            self.date_summary.setText(hint or '—')
        self.toggle.hint.setText(hint or '—')

    def expand(self,opened):
        self.body.setVisible(opened)

    def restore(self, raw):
        interval=re.fullmatch(r'между (.+?) и (.+)',raw,re.IGNORECASE)
        if self.range_fields and interval:
            self.kind.setCurrentIndex(5)
            for field,value in zip(self.range_fields,interval.groups()):
                field.setText(value)
            return
        value = raw
        for n,prefix in enumerate(PREFIX[1:],1):
            if raw.startswith(prefix):
                self.kind.setCurrentIndex(n)
                value = raw[len(prefix):]
                break
        match = re.fullmatch(r'(?:(?:(\d{1,2})\.)?(\d{1,2})\.)?(\d{1,4}|—)',value)
        if match:
            day,month,year = match.groups()
            if (not day or 1<=int(day)<=31) and (not month or 1<=int(month)<=12):
                self.day.setCurrentIndex(int(day or 0))
                self.month.setCurrentIndex(int(month or 0))
                self.year.setText('' if year=='—' else year)
                if self.date()==raw:
                    return
        self.kind.setCurrentIndex(4)
        self.free.setText(raw)

    def date(self,validate=False):
        if self.kind.currentIndex()==5:
            first,second=(field.text().strip() for field in self.range_fields)
            if validate and bool(first)!=bool(second):
                raise ValueError('Укажите обе даты рождения для диапазона.')
            return f'между {first} и {second}' if first and second else ''
        if self.kind.currentIndex()==4:
            return self.free.text().strip()
        day,month,year = self.day.currentIndex(),self.month.currentIndex(),self.year.text()
        if validate:
            if year and not self.year.hasAcceptableInput():
                raise ValueError('Укажите год от 1 до 9999.')
            if day and not month:
                raise ValueError('Для выбранного дня укажите месяц.')
            if month and day>calendar.monthrange(int(year or 2000),month)[1]:
                raise ValueError('Такого дня в выбранном месяце нет.')
        if not month and not year:
            return ''
        return (PREFIX[self.kind.currentIndex()] + (f'{day:02}.' if day else '') +
                (f'{month:02}.' if month else '') + (year or '—'))

    def values(self,validate=False):
        result = {self.key:self.date(validate),self.location:self.place.text().strip()}
        if self.key=='born':
            result['residence']=self.home.text().strip()
        return result


class PersonDialog(EmbeddedDialog,QDialog):
    def __init__(self,parent,data,relation=None):
        super().__init__(parent)
        self.setProperty("softInputBorders", True)
        self.data = deepcopy(data)
        host=parent
        while host is not None and not hasattr(host,'hide_male_maiden'):
            host=host.parentWidget()
        self.hide_male_maiden=bool(host and host.hide_male_maiden)
        self.questionnaire=bool(getattr(host,'questionnaire_mode',False)) and not isinstance(self,Profile)
        self.reading_mode=self.questionnaire or bool(getattr(host,'person_reading_mode',False))
        self.setProperty("readingMode",self.reading_mode)
        self.setWindowTitle(tr('Добавить родственника' if relation else 'Карточка персоны'))
        self.resize(660,min(740 if relation else 650,self.screen().availableGeometry().height()-70))
        self.setMinimumSize(590,360)
        self.setStyleSheet("""
        QDialog, QWidget#sheet, QScrollArea {background:white}
        QWidget {font:14px 'DejaVu Sans';color:#302f3c}
        QPushButton#sectionRow QLabel {background:transparent}
        QLabel#sectionTitle {font:bold 18px "DejaVu Serif"}
        QPushButton#sectionRow QLabel#sectionHint {font-size:13px;color:#905029;background:#f9efe4;padding:5px 10px;border-radius:5px}
        QLineEdit,QComboBox,QTextEdit,QPushButton,QListWidget {
            background:white;border:1px solid #d6d6df;border-radius:8px;padding:7px 11px;min-height:20px}
        QLineEdit:focus,QComboBox:focus,QTextEdit:focus,QPushButton:hover {border-color:#6b58d8}
        QPushButton:checked {color:#513bb9;background:#f0edff;border-color:#8673e9}
        QPushButton#relativeRow {text-align:left;background:transparent;border:0}
        QPushButton#relativeRow:hover {text-decoration:underline}
        QPushButton#relativeRow:focus {border:1px solid palette(mid)}
        QPushButton#biographyButton {text-align:left}
        QPushButton#dateSummary {background:transparent;border-color:transparent;text-align:left}
        QPushButton#dateSummary:focus {border-color:palette(mid)}
        QPushButton#biographyButton {
            background:rgba(72,85,99,26);color:#354350;border:1px solid rgba(88,102,117,72);border-radius:5px;font-weight:normal}
        QPushButton#biographyButton:hover {background:rgba(82,97,113,46);border-color:rgba(103,119,137,110)}
        QPushButton#biographyButton:focus {border-color:#6b58d8}
        QPushButton#primary {background:#6048e8;color:white;border-color:#6048e8}
        QPushButton#sectionRow,QPushButton#sectionRow:checked,QPushButton#sectionRow:hover {
            background:transparent;border:0;padding:0;min-height:45px}
        QPushButton#portrait {min-height:80px;max-height:80px;min-width:80px;max-width:80px;
            font:bold 24px 'DejaVu Sans';background:#edeafd;color:#624ad8;border:0;border-radius:12px;padding:0}
        QPushButton#photoLink {background:white;color:#624ad8;border:0;padding:0;text-align:left;font-size:13px}
        QPushButton#photoLink:hover {text-decoration:underline}
        QComboBox::drop-down {width:26px;border:0}
        QComboBox::down-arrow {image:url('ARROW');width:12px;height:8px}
        QComboBox QAbstractItemView {background:white;selection-background-color:#edeafd;selection-color:#392887}
        QScrollBar:vertical {width:7px;background:white}
        QScrollBar::handle:vertical {background:#d6d4e4;border-radius:3px;min-height:28px}
        QTabBar::tab {background:#f1f0f6;padding:10px 9px;margin-right:2px;border-radius:5px;font-size:13px}
        QTabBar::tab:selected {background:#6048e8;color:white}
        QTabBar::tab:!selected:hover {background:#e5e1fc}
        QPushButton#biography {color:#503bc2}
        QProgressBar {background:#e8e7ed;border:0;border-radius:3px}
        QProgressBar::chunk {background:#6854db;border-radius:3px}
        """.replace("ARROW",Path(__file__).with_name("chevron.svg").as_posix()))
        outer=QVBoxLayout(self)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        self.header=QFrame()
        self.header.setStyleSheet('QFrame {background:white;border:0}')
        head=QHBoxLayout(self.header)
        head.setContentsMargins(22,14,22,14)
        title=QLabel('Карточка персоны')
        title.setStyleSheet('font:bold 17px "DejaVu Sans";border:0')
        self.title_label=title
        head.addWidget(title)
        head.addStretch()
        mode=QLabel('Редактирование' if data.get('name') else 'Создание')
        mode.setStyleSheet('color:#57566a;background:#f5f5fa;border:0;border-radius:7px;padding:6px 11px;font-size:13px')
        self.mode_label=mode
        head.addWidget(mode)
        outer.addWidget(self.header)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        outer.addWidget(self.scroll)
        sheet = QWidget()
        sheet.setObjectName('sheet')
        self.scroll.setWidget(sheet)
        box = QVBoxLayout(sheet)
        box.setSpacing(10)
        box.setContentsMargins(22,16,22,4)
        self.photo=QPushButton()
        self.photo.setObjectName('portrait')
        self.photo.setFixedSize(80,80)
        self.photo.setIconSize(QSize(80,80))
        self.photo.clicked.connect(self.choose)
        self.choose_photo=QPushButton()
        self.choose_photo.clicked.connect(self.choose)
        self.choose_photo.setObjectName('photoLink')
        self.photo_row=QFrame()
        self.photo_row.setStyleSheet('QFrame {border:0} QLabel {border:0}')
        photo_line=QHBoxLayout(self.photo_row)
        photo_line.setContentsMargins(0,0,0,15)
        photo_line.setSpacing(16)
        photo_line.addWidget(self.photo,0,Qt.AlignLeft)
        info=QVBoxLayout()
        info.setSpacing(3)
        self.full_name=QLabel()
        self.full_name.setTextFormat(Qt.PlainText)
        self.full_name.setStyleSheet('font:bold 18px "DejaVu Sans"')
        self.full_name.setWordWrap(True)
        self.full_name.setMaximumWidth(420)
        info.addWidget(self.full_name)
        info.addWidget(self.choose_photo,0,Qt.AlignLeft)
        self.bar=QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedSize(168,5)
        info.addWidget(self.bar)
        self.percent=QLabel()
        self.percent.setStyleSheet('color:#68687b;font-size:12px')
        info.addWidget(self.percent)
        photo_line.addLayout(info)
        photo_line.addStretch(1)

        box.addWidget(self.photo_row)
        self.preview()
        self.role = None
        if relation:
            name,choices = relation
            self.relation_name=name
            self.role = QComboBox()
            self.role.addItems(choices)
            self.setWindowTitle(tr('Добавить родственника • '+name))
            self.choice_row(box,'Кем приходится',self.role)
        self.basic=QWidget()
        grid=QVBoxLayout(self.basic)
        grid.setSpacing(10)
        grid.setContentsMargins(0,0,0,0)
        box.addWidget(self.basic)
        self.fields = {}
        old = data.get('name','').split(maxsplit=1)
        for n,(key,label) in enumerate([('first','Имя'),('surname','Фамилия'),('patronymic','Отчество'),('maiden','Фамилия при рождении')]):
            default = ''
            if 'first' not in data and old:
                if key=='first': default=old[0]
                if key=='surname' and len(old)>1: default=old[1]
            field = QLineEdit(data.get(key,default))
            field.setAccessibleName(tr(label))
            self.fields[key]=field
            row=form_row(grid,label,field)
            if key=='maiden':
                self.maiden_row=row
        self.sex=QComboBox()
        self.sex.addItems(['Мужской','Женский','Неизвестно'])
        self.sex.setCurrentIndex(data.get('sex',2))
        self.choice_row(grid,'Пол',self.sex)
        self.status = QComboBox()
        self.status.addItems(['Неизвестно','Жив','Умер'])
        self.status.setCurrentText(data.get('status','Умер' if data.get('died') else 'Неизвестно'))
        self.choice_row(grid,'Статус',self.status)
        self.birth = Event(False,data,self.reading_mode)
        self.death = Event(True,data,self.reading_mode)
        box.addWidget(self.birth)
        box.addWidget(self.death)
        self.bio = data.get('bio','')
        self.life_story=None
        if not isinstance(self, Profile):
            self.life_story=QTextEdit()
            self.life_story.setObjectName('lifeStoryField')
            self.life_story.setAcceptRichText(False)
            self.life_story.setAccessibleName(tr('История из жизни'))
            self.life_story.setFixedHeight(104)
            self.life_story.setPlainText('\n\n'.join(data.get('stories',[])))
            self.bio_preview=QVBoxLayout()
            self.bio_preview.setSpacing(6)
            box.addLayout(self.bio_preview)
            story_row=form_row(box,'История из жизни',self.life_story)
            story_label=story_row.layout().itemAt(0).widget()
            story_row.layout().setAlignment(story_label,Qt.AlignTop)
        if self.questionnaire:
            self.bar.hide()
            self.percent.hide()
            for event in (self.birth,self.death):
                event.toggle.hide()
                event.toggle.setChecked(True)
                event.body.layout().setContentsMargins(0,0,0,0)
        self.bio_button=QPushButton('Дополнить')
        self.bio_button.setObjectName('biographyButton')
        self.bio_button.setCursor(Qt.PointingHandCursor)
        self.bio_button.clicked.connect(self.edit_biography)
        self.bio_row=self.bio_button
        box.addWidget(self.bio_button)
        box.addStretch()
        bottom=QFrame()
        bottom.setStyleSheet('QFrame {background:white;border:0}')
        footer=QHBoxLayout(bottom)
        footer.setContentsMargins(22,14,22,14)
        footer.setSpacing(12)
        outer.addWidget(bottom)
        footer.addStretch()
        cancel=QPushButton('Отмена')
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        self.save_button=QPushButton('Сохранить')
        self.save_button.setObjectName('primary')
        self.save_button.setMinimumWidth(128)
        self.save_button.clicked.connect(self.accept)
        footer.addWidget(self.save_button)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)
        for field in self.findChildren(QLineEdit):
            field.textChanged.connect(self.refresh)
        for combo in self.findChildren(QComboBox):
            combo.currentIndexChanged.connect(self.refresh)
        if self.role:
            self.role.currentIndexChanged.connect(lambda: self.change_role(self.role.currentText()))
            self.change_role(self.role.currentText())
        self.editing_input=None
        self.save_requested=False
        physical_bindings={(int(Qt.ControlModifier),'r'):self.edit_focused_input,
                           (int(Qt.ControlModifier),'s'):self.save_from_keyboard}
        for keys,step in [('WAHKЦФРЛ',-1),('SDJLЫВОД',1)]:
            for key in keys[:4]:
                physical_bindings[int(Qt.AltModifier),key.lower()]=lambda step=step:self.step_input(step)
            for key in keys:
                QShortcut(QKeySequence('Alt+'+key),self,
                          activated=lambda step=step:self.step_input(step),
                          context=Qt.WidgetWithChildrenShortcut)
        for key in ('Ctrl+R','Ctrl+К'):
            QShortcut(QKeySequence(key),self,activated=self.edit_focused_input,
                      context=Qt.WidgetWithChildrenShortcut)
        for key in ('Ctrl+S','Ctrl+Ы'):
            QShortcut(QKeySequence(key),self,activated=self.save_from_keyboard,
                      context=Qt.WidgetWithChildrenShortcut)
        self.physical_shortcuts=PhysicalShortcuts(self,physical_bindings)
        self.refresh()
        self.fields['first'].setFocus()

    @staticmethod
    def family_details(tree,key_id,data):
        if key_id is None:
            return ['Новая персона'],'Новая персона'
        people=tree.people
        root=tree.data['root']
        lines=[]
        role='Главная персона' if key_id==root else 'Родственник'
        for key,d in people.items():
            if key in data['parents']:
                lines.append('Родитель • '+d['name'])
            if key_id in d['parents']:
                lines.append('Ребёнок • '+d['name'])
                if key==root: role=['Папа','Мама','Родитель'][data['sex']]
        for pair in tree.data['pairs']:
            if key_id in pair:
                lines.append('Партнёр • '+people[next(k for k in pair if k!=key_id)]['name'])
        for field,labels in [('siblings',('Брат','Сестра','Брат/сестра')),
                             ('friends',('Друг','Подруга','Друг'))]:
            for left,right in tree.data.get(field,[]):
                if key_id in (left,right):
                    relative=people[right if left==key_id else left]
                    lines.append(labels[relative.get('sex',2)]+' • '+relative['name'])
        return lines or ['Нет указанных связей'],role

    def update_bio_preview(self):
        if not hasattr(self,'bio_preview'):
            return
        layout=self.bio_preview
        while layout.count():
            widget=layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()

        self.bio_fields={}
        self.event_fields=[]

        def field_row(title,value,multiline=False):
            if multiline:
                field=QTextEdit()
                field.setAcceptRichText(False)
                field.setPlainText(value)
                field.setFixedHeight(90)
                field.viewport().installEventFilter(self)
            else:
                field=QLineEdit(value)
            field.setAccessibleName(tr(title))
            field.setReadOnly(True)
            field.installEventFilter(self)
            field.textChanged.connect(self.refresh)
            form_row(layout,title,field)
            self.set_field_reading(field,True)
            return field

        if self.bio.strip():
            self.bio_fields['bio']=field_row('Текст биографии',self.bio,True)
        basic={'status','born','died','place','residence','death_place','maiden'}
        for key,title in MARKDOWN_FIELDS.items():
            value=self.data.get(key,'')
            if key not in basic and value.strip():
                self.bio_fields[key]=field_row(title,value,key=='contact_notes')

        def manage(title,caption,page):
            button=QPushButton(caption)
            if page==4:
                button.setObjectName('relativeRow')
                button.setCursor(Qt.PointingHandCursor)
            button.setAutoDefault(False)
            button.clicked.connect(lambda: self.edit_biography(page=page))
            form_row(layout,title,button)

        tree=getattr(self,'dialog_parent',self.parent())
        person_key=getattr(self,'person_key',None)
        if person_key in getattr(tree,'people',{}):
            lines,_=self.family_details(tree,person_key,self.data)
            if lines!=['Нет указанных связей']:
                for index,line in enumerate(lines):
                    manage('Родственники' if index==0 else '',line,4)
        events=self.data.get('events',[])
        if not self.data.get('events_manual_order'):
            events=sorted(events,key=event_date_key)
        self.displayed_bio_events=list(events)
        for index,event in enumerate(events,1):
            self.event_fields.append(field_row(f'Событие {index}',event,True))
        gallery_title='Галерея'
        for index,encoded in enumerate(self.data.get('gallery',[]),1):
            photo=QPixmap()
            if photo.loadFromData(base64.b64decode(encoded)):
                button=QPushButton(f'Фотография {index}')
                button.setAutoDefault(False)
                button.setIcon(QIcon(photo))
                button.setIconSize(QSize(96,72))
                button.clicked.connect(lambda checked=False,value=encoded:preview_photo(self,value))
                form_row(layout,gallery_title,button)
                gallery_title=''
        if self.data.get('gallery'):
            manage(gallery_title,'Изменить фотографии',6)

    def showEvent(self,event):
        super().showEvent(event)
        if not hasattr(self,'bio_fields'):
            self.update_bio_preview()
        for field in self.findChildren(QWidget):
            if isinstance(field,(QLineEdit,QTextEdit,QComboBox,SectionButton)) or field.property("dateSummary"):
                field.installEventFilter(self)
                self.set_field_reading(field,field is not self.editing_input)
                if self.reading_mode and isinstance(field,QComboBox):
                    field.view().installEventFilter(self)
                if isinstance(field,(QLineEdit,QTextEdit)):
                    field.setReadOnly(field is not self.editing_input)
                    field.setFocusPolicy(Qt.StrongFocus)
                if isinstance(field,QTextEdit):
                    field.viewport().installEventFilter(self)

    def eventFilter(self,widget,event):
        if self.reading_mode and event.type()==QEvent.Hide:
            field=self.editing_input
            if isinstance(field,QComboBox) and widget is field.view():
                self.finish_input_edit()

        if event.type()==QEvent.MouseButtonPress:
            field=widget.parentWidget() if isinstance(widget.parentWidget(),QTextEdit) else widget
            if isinstance(field,(QLineEdit,QTextEdit,QComboBox)):
                self.start_input_edit(field)
        if isinstance(widget,(QLineEdit,QTextEdit,QComboBox,SectionButton)) or widget.property("dateSummary"):
            if event.type()==QEvent.FocusOut and self.editing_input is widget:
                if self.reading_mode and isinstance(widget,QComboBox):
                    QTimer.singleShot(0,self.finish_combo_if_closed)
                else:
                    self.finish_input_edit()
            elif event.type() in (QEvent.KeyPress,QEvent.ShortcutOverride):
                key=event.key()
                editing=self.editing_input is widget
                letter=physical_letter(event) or event.text().lower()
                plain=not (event.modifiers() & (Qt.ControlModifier|Qt.AltModifier|Qt.MetaModifier))
                movement=plain and not editing and letter and letter in 'hjklролд'
                enter=not (event.modifiers() & ~Qt.KeypadModifier) and key in (Qt.Key_Return,Qt.Key_Enter)
                if editing and isinstance(widget,QTextEdit) and enter:
                    if event.type()==QEvent.ShortcutOverride:
                        event.accept()
                        return True
                    return False
                escape=editing and key==Qt.Key_Escape
                tab=plain and editing and key in (Qt.Key_Tab,Qt.Key_Backtab)
                if movement or enter or escape or tab:
                    event.accept()
                    if event.type()==QEvent.KeyPress:
                        if tab:
                            backward=key==Qt.Key_Backtab or bool(event.modifiers() & Qt.ShiftModifier)
                            self.step_input(-1 if backward else 1,keep_editing=True)
                        elif movement:
                            self.step_input(-1 if letter in 'hkрл' else 1)
                        elif enter and not editing:
                            self.edit_focused_input()
                        else:
                            self.finish_input_edit()
                            if isinstance(widget,(QLineEdit,QTextEdit)):
                                cursor=widget.textCursor() if isinstance(widget,QTextEdit) else None
                                if cursor is not None:
                                    cursor.clearSelection()
                                    widget.setTextCursor(cursor)
                                else:
                                    widget.deselect()
                    return True
        return super().eventFilter(widget,event)

    def step_input(self,step,keep_editing=False):
        start=self.focusWidget() or self
        field=start
        advance=QWidget.nextInFocusChain if step>0 else QWidget.previousInFocusChain
        while True:
            field=advance(field)
            if field is start:
                return
            if (self.isAncestorOf(field) and field.isVisible() and field.isEnabled()
                    and field.focusPolicy() & Qt.TabFocus
                    and (isinstance(field,(QLineEdit,QTextEdit,QComboBox,SectionButton)) or field.property("dateSummary"))
                    and not (keep_editing and isinstance(field,SectionButton))):
                self.finish_input_edit()
                field.setFocus()
                self.scroll.ensureWidgetVisible(field)
                if keep_editing:
                    self.start_input_edit(field)
                return

    def finish_combo_if_closed(self):
        field=self.editing_input
        if isinstance(field,QComboBox) and not field.hasFocus() and not field.view().isVisible():
            self.finish_input_edit()

    def set_field_reading(self,field,reading):
        if not self.reading_mode or not isinstance(field,(QLineEdit,QTextEdit,QComboBox)):
            return
        if hasattr(field,'map_action'):
            field.map_action.setVisible(not reading)
        if field.property("readingField")!=reading:
            field.setProperty("readingField",reading)
            field.style().unpolish(field)
            field.style().polish(field)
            field.update()

    def start_input_edit(self,field):
        if self.editing_input is not field:
            self.finish_input_edit()
            self.editing_input=field
        self.set_field_reading(field,False)
        if isinstance(field,(QLineEdit,QTextEdit)):
            field.setReadOnly(False)
            field.setFocusPolicy(Qt.StrongFocus)

    def finish_input_edit(self):
        field=self.editing_input
        self.editing_input=None
        self.set_field_reading(field,True)
        if isinstance(field,(QLineEdit,QTextEdit)):
            field.setReadOnly(True)
            field.setFocusPolicy(Qt.StrongFocus)

    def edit_focused_input(self):
        field=self.focusWidget()
        if field is None or not (isinstance(field,(QLineEdit,QTextEdit,QComboBox,SectionButton)) or field.property("dateSummary")):
            self.step_input(1)
            field=self.focusWidget()
        if isinstance(field,(QLineEdit,QTextEdit)):
            self.start_input_edit(field)
            field.selectAll()
        elif isinstance(field,QComboBox):
            self.start_input_edit(field)
            field.showPopup()
        elif isinstance(field,SectionButton) or (field is not None and field.property("dateSummary")):
            field.click()

    def change_role(self,role):
        self.sex.setCurrentIndex(int(role in ('Мать','Дочь','Сестра','Партнёрша')))

    def preview(self):
        pix=QPixmap()
        if self.data.get('photo'):
            pix.loadFromData(base64.b64decode(self.data['photo']))
        if pix.isNull():
            self.photo.setText('＋')
            self.photo.setIcon(QIcon())
            self.choose_photo.setText('Добавить фотографию')
        else:
            square=pix.scaled(80,80,Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation)
            self.photo.setIcon(QIcon(square.copy((square.width()-80)//2,(square.height()-80)//2,80,80)))
            self.photo.setText('')
            self.choose_photo.setText('Заменить фотографию')
        self.photo.setToolTip(tr(self.choose_photo.text()))
        self.photo.setAccessibleName(tr(self.choose_photo.text()))

    def choose(self):
        photo=read_photo(self)
        if not photo: return
        self.data['photo']=photo
        self.preview()
        self.refresh()

    def values(self):
        d = self.data.copy()
        d.update({k:w.text().strip() for k,w in self.fields.items()})
        d['name']=' '.join(filter(None,[d['first'],d['surname']])) or d['patronymic'] or d['maiden']
        d.update(sex=self.sex.currentIndex(),status=self.status.currentText(),bio=self.bio)
        for key,field in getattr(self,'bio_fields',{}).items():
            value=field.toPlainText() if isinstance(field,QTextEdit) else field.text()
            d[key]=value.strip()
        if getattr(self,'event_fields',[]):
            events=[field.toPlainText() for field in self.event_fields]
            if events!=self.displayed_bio_events:
                d['events']=[event.strip() for event in events if event.strip()]
        if self.life_story is not None:
            story=self.life_story.toPlainText().strip()
            saved='\n\n'.join(d.get('stories',[])).strip()
            if story!=saved:
                d['stories']=[story] if story else []
        d.update(self.birth.values())
        if d['status']=='Умер':
            d.update(self.death.values())
        else:
            d.update(died='',death_place='')
        return d

    def save_from_keyboard(self):
        self.save_requested=True
        self.save_button.click()
        if self.result()!=QDialog.Accepted:
            self.save_requested=False

    def edit_biography(self,*,page=0):
        dialog = Profile(self,self.values())
        if page:
            dialog.section.setCurrentIndex(page)
        if dialog.exec_():
            d=dialog.data
            self.data=d
            self.bio=d['bio']
            self.update_bio_preview()
            for key,field in self.fields.items():
                field.setText(d[key])
            self.sex.setCurrentIndex(d['sex'])
            self.status.setCurrentText(d['status'])
            for event in (self.birth,self.death):
                event.kind.setCurrentIndex(0)
                event.free.clear()
                for field in event.range_fields:
                    field.clear()
                event.day.setCurrentIndex(0)
                event.month.setCurrentIndex(0)
                event.year.clear()
                if d.get(event.key):
                    event.restore(d[event.key])
                event.place.setText(d[event.location])
            self.birth.home.setText(d['residence'])
            for event in (self.birth,self.death):
                event.open_if_filled()
            self.preview()
            self.refresh()
            if dialog.save_requested:
                self.save_button.click()
        dialog.deleteLater()

    def choice_row(self,layout,title,combo):
        if not self.questionnaire:
            return form_row(layout,title,combo)
        combo.setParent(self)
        combo.hide()
        choices=QHBoxLayout()
        value=QPushButton(combo.currentText())
        value.setObjectName('dateSummary')
        value.setProperty('dateSummary',True)
        choices.addWidget(value)
        buttons=[]
        def selecting(active):
            value.setVisible(not active)
            for button in buttons:
                button.setVisible(active)
            if active:
                buttons[combo.currentIndex()].setFocus()
            else:
                value.setFocus()
        def choose(index):
            combo.setCurrentIndex(index)
            selecting(False)
        for index in range(combo.count()):
            text=combo.itemText(index)
            button=QPushButton(text)
            button.clicked.connect(lambda checked=False,i=index:choose(i))
            choices.addWidget(button)
            buttons.append(button)
            button.hide()
        value.clicked.connect(lambda:selecting(True))
        combo.currentTextChanged.connect(value.setText)
        return form_row(layout,title,choices)

    def refresh(self):
        self.maiden_row.setVisible(not (self.hide_male_maiden and self.sex.currentIndex()==0))

        self.death.setVisible(self.status.currentText()=='Умер')
        score = progress(self.values())
        name=self.values()['name']
        self.full_name.setText(name or 'Новая персона')
        if self.photo.icon().isNull():
            self.photo.setText(''.join(part[0].upper() for part in name.split()[:2]) or '＋')
        self.percent.setText(f'Заполнено {score}%')
        self.bar.setValue(score)

    def accept(self):
        d = self.values()
        if not d['name'] and not isinstance(self,Profile):
            message(self,'Имя','Заполните хотя бы одно поле имени или фамилии.')
            self.fields['first'].setFocus()
            return
        for event in [self.birth]+([self.death] if d['status']=='Умер' else []):
            try:
                event.date(True)
            except ValueError as err:
                event.toggle.setChecked(True)
                self.scroll.widget().layout().activate()
                self.scroll.ensureWidgetVisible(event)
                message(self,'Дата',str(err))
                return
        if d['status']!='Умер' and (self.data.get('died') or self.data.get('death_place')):
            if not message(self,'Смена статуса','Очистить сохранённые сведения о смерти?','Очистить'):
                return
        d.setdefault('parents',[])
        if self.role:
            d['_role']=self.role.currentText()
        self.data=d
        super().accept()


class Profile(PersonDialog):
    def __init__(self,parent,data):
        super().__init__(parent,data)
        self.setWindowTitle(tr('Биография'))
        self.resize(min(900,self.screen().availableGeometry().width()-60),min(600,self.screen().availableGeometry().height()-70))
        self.tree=getattr(parent,'dialog_parent',parent.parent())
        self.key=getattr(parent,'person_key',None)
        box=self.scroll.widget().layout()
        self.bio_row.hide()
        self.title_label.setText('Биография персоны')
        self.setStyleSheet(self.styleSheet()+"""
        QTextEdit {padding:12px;selection-background-color:#ded9ff;selection-color:#28263b}
        QListWidget::item {border-bottom:1px solid #ecebf2;padding:10px}
        QListWidget::item:selected {background:#edeafd;color:#44339c}
        QPushButton:disabled {color:#9695a4;background:#f7f7fa}
        """)
        self.save_button.setText('Готово')
        family,role=self.relatives(parent)
        self.section=QTabBar()
        self.section.setStyleSheet("""
        QTabBar::tab {background:white;color:#636278;border:0;border-bottom:2px solid #e6e5ee;
            border-radius:0;margin:0;padding:11px 9px;font-size:13px}
        QTabBar::tab:selected {background:white;color:#624ad8;border-bottom:2px solid #624ad8}
        QTabBar::tab:!selected:hover {background:#f6f5ff;color:#503bc2}
        """)
        self.section.setUsesScrollButtons(True)
        self.section.setElideMode(Qt.ElideNone)
        for label in ['Биография','Основное','Личность','Контакты','Семья','События','Галерея']:
            self.section.addTab(label)
        self.mode_label.setText(role)
        self.photo_row.setStyleSheet('QFrame {background:white;border:0}')
        self.photo_row.layout().setContentsMargins(22,16,22,6)
        self.layout().insertWidget(1,self.photo_row)
        tab_line=QHBoxLayout()
        tab_line.setContentsMargins(22,0,22,0)
        tab_line.addWidget(self.section)
        self.layout().insertLayout(2,tab_line)
        self.section.setDrawBase(False)
        self.pages=[self.basic]
        self.extra={}
        for fields in [[('occupation','Род занятий'),('hobby','Хобби'),('character','Характер'),
                        ('appearance','Внешность')],
                       [('email','Электронная почта'),('address','Домашний адрес'),
                        ('phone','Номер телефона'),('social','Социальные сети'),('other','Иные контакты')],
                       [('family_notes','Семейные заметки')]]:
            page=self.panel(box)
            self.pages.append(page)
            if len(self.pages)==4:
                self.family_summary=QLabel()
                self.family_summary.setTextFormat(Qt.PlainText)
                self.family_summary.setWordWrap(True)
                self.family_summary.setText('\n'.join(family))
                page.layout().addWidget(self.family_summary)
                if self.key is not None and self.key in self.tree.people:
                    edit_links=QPushButton('Редактировать связи')
                    edit_links.clicked.connect(lambda: self.edit_family_links(parent))
                    page.layout().addWidget(edit_links)
            for key,label in fields:
                field=QLineEdit(data.get(key,''))
                field.setPlaceholderText(tr(label))
                if key=='address':
                    add_map_action(field)
                self.extra[key]=field
                form_row(page.layout(),label,field)
        extended_contacts=getattr(self.tree,'extended_contacts',False)
        self.section.setTabVisible(3,extended_contacts)
        self.contact_notes=QTextEdit()
        self.contact_notes.setAcceptRichText(False)
        self.contact_notes.setPlainText(data.get('contact_notes',''))
        self.contact_notes.setAccessibleName(tr('Контакты'))
        self.contact_notes.setFixedHeight(86)
        contact_page=self.pages[2] if extended_contacts else self.basic
        form_row(contact_page.layout(),'Заметки о контактах' if extended_contacts else 'Контакты',
                 self.contact_notes)
        self.story=self.panel(box)
        caption=QHBoxLayout()
        heading=QLabel('История жизни')
        heading.setStyleSheet('font-weight:bold')
        caption.addWidget(heading)
        caption.addStretch()
        self.length_label=QLabel()
        self.length_label.setStyleSheet('font-size:12px;color:#68687b')
        caption.addWidget(self.length_label)
        self.story.layout().addLayout(caption)
        self.text=QTextEdit()
        self.text.setAcceptRichText(False)
        self.text.setPlainText(self.bio)
        self.text.setPlaceholderText(tr('Детство, учёба, работа, важные встречи и воспоминания…'))
        self.text.setAccessibleName(tr('Биография'))
        self.text.setMinimumHeight(165)
        self.text.textChanged.connect(self.update_text)
        self.story.layout().addWidget(self.text,1)
        self.sections=[]
        self.lists={}
        for key,label in [('events','событие'),('gallery','фотографию')]:
            page=self.panel(box)
            self.sections.append(page)
            items=EventList(self.save_event_order) if key=='events' else QListWidget()
            items.setWordWrap(True)
            items.setMinimumHeight(190)
            items.setIconSize(QSize(110,110))
            self.lists[key]=items
            page.layout().addWidget(items)
            actions=QHBoxLayout()
            page.layout().addLayout(actions)
            self.button(actions,'＋ Добавить '+label,lambda _,k=key:self.append_item(k))
            if key=='events':
                self.button(actions,'По дате',self.sort_events)
            actions.addStretch()
            remove=self.button(actions,'Удалить выбранное',lambda _,k=key:self.remove_item(k))
            remove.setEnabled(False)
            items.currentItemChanged.connect(lambda current,previous,b=remove:
                b.setEnabled(current is not None and current.data(Qt.UserRole) is not None))
            empty_label=QLabel(items.viewport())
            empty_label.setObjectName('empty')
            empty_label.setStyleSheet('color:#747287;background:transparent')
            empty_label.setText({'events':'Пока нет событий','gallery':'Пока нет фотографий'}[key])
            empty_label.adjustSize()
            empty_label.move(10,10)
            items.itemDoubleClicked.connect(lambda item,k=key:self.open_item(k,item))
        self.section.currentChanged.connect(self.show_page)
        self.show_page(0)
        self.text.setFocus()

    def button(self,row,text,fn):
        b=QPushButton(text)
        b.setAutoDefault(False)
        b.clicked.connect(fn)
        row.addWidget(b)
        return b

    def panel(self,box):
        panel=QWidget()
        panel.setObjectName('panel')
        QVBoxLayout(panel).setContentsMargins(0,0,0,0)
        box.insertWidget(box.count()-1,panel)
        return panel

    def edit_family_links(self, parent):
        if self.tree.edit_links(self.key,parent=self):
            parents=self.tree.people[self.key]['parents']
            self.data['parents']=list(parents)
            parent.data['parents']=list(parents)
            lines,_=self.relatives(parent)
            self.family_summary.setText('\n'.join(lines))

    def relatives(self,parent):
        if parent.role:
            return [parent.role.currentText()+' • '+parent.relation_name],parent.role.currentText()
        return self.family_details(self.tree,self.key,self.data)

    def show_page(self,index):
        box=self.scroll.widget().layout()
        box.setStretch(box.count()-1,0 if index==0 or index>=5 else 1)
        for n,page in enumerate([self.story]+self.pages+self.sections):
            box.setStretch(box.indexOf(page),int(n==index and (n==0 or n>=5)))
            page.setVisible(n==index)
        if index>=5:
            key=list(self.lists)[index-5]
            self.populate(key)
        self.refresh()
        self.scroll.verticalScrollBar().setValue(0)

    def update_text(self):
        self.bio=self.text.toPlainText()
        self.refresh()

    def refresh(self):
        super().refresh()
        if not hasattr(self,'length_label'): return
        d=self.values()
        self.length_label.setText(f'Символов  {len(self.bio)}')
        basic=self.section.currentIndex()==1
        self.birth.setVisible(basic)
        self.death.setVisible(basic and d['status']=='Умер')
        count=len(self.facts())+len(self.data.get('events',[]))
        self.section.setTabText(5,f'События ({count})')

    def facts(self):
        d=self.values()
        return [' • '.join(filter(None,[label,d[date],d[place]]))
                for label,date,place in [('Рождение','born','place'),('Смерть','died','death_place')]
                if d[date] or d[place]]

    def sort_events(self):
        self.data.pop('events_manual_order',None)
        self.populate('events')

    def save_event_order(self):
        items=self.lists['events']
        events=[]
        for row in range(items.count()):
            item=items.item(row)
            if item.data(Qt.UserRole) is not None:
                item.setData(Qt.UserRole,len(events))
                events.append(item.text())
        self.data['events']=events
        self.data['events_manual_order']=True

    def populate(self,key):
        items=self.lists[key]
        items.clear()
        facts=self.facts() if key=='events' else []
        items.findChild(QLabel,"empty").setVisible(not self.data.get(key) and not facts)
        values=self.data.get(key,[])
        chronological=key=='events' and not self.data.get('events_manual_order')
        if chronological and values:
            values.sort(key=event_date_key)
        entries=[(None,fact) for fact in facts]+list(enumerate(values))
        if chronological:
            entries.sort(key=lambda entry:event_date_key(entry[1]))
        for n,value in entries:
            if n is None:
                item=QListWidgetItem(value)
                item.setToolTip(tr('Изменяется в разделе «Основное»'))
                item.setFlags(item.flags() & ~(Qt.ItemIsDragEnabled|Qt.ItemIsDropEnabled))
                items.addItem(item)
                continue
            item=QListWidgetItem()
            item.setData(Qt.UserRole,n)
            if key=='gallery':
                pix=QPixmap()
                pix.loadFromData(base64.b64decode(value))
                item.setIcon(QIcon(pix))
                item.setText('Фотография '+str(n+1))
            else:
                item.setText(value)
            if key=='events':
                item.setFlags(item.flags() & ~Qt.ItemIsDropEnabled)
            items.addItem(item)

    def append_item(self,key):
        if key=='gallery':
            value=read_photo(self)
            if not value: return
        else:
            value,ok=prompt(self,'Новое событие','Дата и событие',multiline=True)
            if not ok or not value.strip(): return
        self.data.setdefault(key,[]).append(value)
        self.populate(key)
        self.refresh()

    def remove_item(self,key):
        item=self.lists[key].currentItem()
        if not item: return
        n=item.data(Qt.UserRole)
        if n is None:
            self.section.setCurrentIndex(1)
            return
        self.data[key].pop(n)
        self.populate(key)
        self.refresh()

    def open_item(self,key,item):
        n=item.data(Qt.UserRole)
        if n is None:
            self.section.setCurrentIndex(1)
        elif key=='gallery':
            preview_photo(self,self.data[key][n])
        else:
            value,ok=prompt(self,'Редактирование','Дата и событие',item.text(),multiline=True)
            if ok and value.strip():
                self.data[key][n]=value
                self.populate(key)

    def accept(self):
        self.section.setCurrentIndex(1)
        self.data['contact_notes']=self.contact_notes.toPlainText().strip()
        for k,field in self.extra.items():
            self.data[k]=field.text().strip()
        super().accept()


def read_photo(self):
    path = choose_file(self,'Фотография','','Фото (*.jpg *.jpeg *.png *.webp)')[0]
    if not path: return
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    img = reader.read()
    if img.isNull():
        message(self,'Фото','Не удалось открыть изображение')
        return
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.scaled(700,700,Qt.KeepAspectRatio,Qt.SmoothTransformation).save(buf,'JPG',90)
    return bytes(buf.data().toBase64()).decode()
