#!/usr/bin/env python3
from orbit import Orbit
from family_txt import load_family_txt, write_family_txt
from keyboard import PhysicalShortcuts
from family_store import family_document, family_path, format_family_json, load_family, load_family_markdown, save_family, write_family_markdown
from dialogs import Directory, RowsDialog, add_delete_action, choose_file, message, popup, prompt, theme_styles
from person import PersonDialog, progress
import sys, json, base64, uuid, re
from calendar import monthrange
from datetime import date
from pathlib import Path
from copy import deepcopy
from collections import defaultdict
from PyQt5.QtCore import *
from PyQt5.QtGui import *
from PyQt5.QtWidgets import *
from i18n import QLabel, QPushButton, QCheckBox, QListWidget, QListWidgetItem, QComboBox, QMenu, set_language, tr


def living_age(person, today=None):
    if person.get('status') not in ('Жив', 'Жива') or person.get('died'):
        return ''
    match=re.fullmatch(r'(?:(?:(\d{1,2})\.)?(\d{1,2})\.)?(\d{1,4})',
                       (person.get('born') or '').strip())
    if not match:
        return ''
    day,month,year=(int(part) if part else None for part in match.groups())
    try:
        earliest=date(year,month or 1,day or 1)
        last_month=month or 12
        latest=date(year,last_month,day or monthrange(year,last_month)[1])
    except ValueError:
        return ''
    today=today or date.today()
    if earliest>today:
        return ''

    def years(birthday):
        return today.year-birthday.year-((today.month,today.day)<(birthday.month,birthday.day))

    older=years(earliest)
    younger=years(min(latest,today))
    if younger!=older:
        return tr('Возраст {}–{}').format(younger,older)
    unit='лет'
    if not 11<=older%100<=14:
        if older%10==1:
            unit='год'
        elif 2<=older%10<=4:
            unit='года'
    return tr('{} '+unit).format(older)


def birthday_today(person, today):
    if person.get('status') in ('Умер', 'Умерла') or person.get('died'):
        return False
    match=re.fullmatch(r'(\d{1,2})\.(\d{1,2})\.(\d{1,4}|—)',
                       (person.get('born') or '').strip())
    if not match:
        return False
    day,month,year=match.groups()
    try:
        birthday=date(2000 if year=='—' else int(year),int(month),int(day))
    except ValueError:
        return False
    return (year=='—' or birthday<=today) and (birthday.month,birthday.day)==(today.month,today.day)


def paint_birthday_badge(painter, avatar):
    painter.save()
    painter.translate(avatar.right()-14,avatar.top()+15)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor('#4b2844'))
    painter.drawEllipse(QPointF(0,0),12,12)
    painter.setBrush(QColor('#ffc4da'))
    painter.drawRoundedRect(QRectF(-6,-1,12,7),2,2)
    painter.setPen(QPen(QColor('#fff2d6'),1.4,Qt.SolidLine,Qt.RoundCap))
    painter.drawLine(QPointF(0,-2),QPointF(0,-5))
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor('#ffbc65'))
    painter.drawEllipse(QPointF(0,-7),1.3,1.7)
    painter.restore()


def patronymic_from_name(name, sex):
    name=name.strip().lower()
    if sex not in (0,1) or not re.fullmatch('[а-яё]+',name):
        return ''
    exceptions={
        'илья':('Ильич','Ильинична'), 'лука':('Лукич','Лукинична'),
        'павел':('Павлович','Павловна'), 'лев':('Львович','Львовна'),
        'пётр':('Петрович','Петровна'), 'петр':('Петрович','Петровна'),
        'николай':('Николаевич','Николаевна'), 'яков':('Яковлевич','Яковлевна'),
        'никита':('Никитич','Никитична'), 'кузьма':('Кузьмич','Кузьминична'),
        'фома':('Фомич','Фоминична'), 'савва':('Саввич','Саввична'),
        'иона':('Ионович','Ионовна'), 'генадий':('Геннадьевич','Геннадьевна'),
        'дмитрий':('Дмитриевич','Дмитриевна'), 'анатолий':('Анатольевич','Анатольевна'),
        'михаил':('Михайлович','Михайловна'), 'данил':('Данилович','Даниловна'),
    }
    if name in exceptions:
        return exceptions[name][sex]
    if name.endswith('ий'):
        stem=name[:-2]+('ь' if name[-3:-2] not in 'кхг' else '')
    elif name.endswith(('й','ь')):
        stem=name[:-1]
    elif name[-1] in 'бвгджзклмнпрстфхцчшщ':
        return name.capitalize()+('ович','овна')[sex]
    else:
        return ''
    return stem.capitalize()+('евич','евна')[sex]


ICONS={
    'tree':'M12 9v5M5 16v-2h14v2 M9 3h6v6H9z M2 16h6v5H2z M16 16h6v5h-6z',
    'search':'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
    'export':'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
    'list':'M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5',
    'photo':'M3 3h18v18H3z M3 17l6-6 4 4 3-3 5 5M16 8a1 1 0 1 1-2 0 1 1 0 1 1 2 0',
    'add':'M5 12h14M12 5v14',
    'fit':'M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6',
    'minus':'M5 12h14',
    'filter':'M3 7h3m4 0h11M3 17h11m4 0h3M10 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M18 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0'
}


def glyph(name,color='#55546b'):
    pix=QPixmap()
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24"><path d="{ICONS[name]}" stroke="{color}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" fill="none"/></svg>'
    pix.loadFromData(svg.encode(),'SVG')
    return QIcon(pix)


def arbor_icon():
    size = 256
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size/64, size/64)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor('#26354a'))
    painter.drawRoundedRect(QRectF(1, 1, 62, 62), 14, 14)

    mint = QColor('#c9efda')
    branch = QPainterPath(QPointF(18.5, 23))
    branch.lineTo(18.5, 30.5)
    branch.lineTo(45.5, 30.5)
    branch.lineTo(45.5, 23)
    branch.moveTo(32, 30.5)
    branch.lineTo(32, 44)
    painter.setPen(QPen(mint, 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.setBrush(Qt.NoBrush)
    painter.drawPath(branch)
    painter.setPen(Qt.NoPen)
    painter.setBrush(mint)
    for x, y in ((18.5, 19), (45.5, 19), (32, 46)):
        painter.drawEllipse(QPointF(x, y), 4.2, 4.2)
    painter.end()
    return QIcon(pixmap)


def demo():
    names = ['Иван Орлов','Нина Орлова','Пётр Соколов','Вера Соколова',
             'Андрей Орлов','Анна Орлова','Михаил Орлов','Елена Орлова','Софья Орлова']
    people = {}
    for i, name in enumerate(names):
        people[str(i)] = dict(name=name, sex=int(i%2 or i==8),
            born=str([1936,1940,1939,1942,1964,1967,1991,1994,2018][i]),
            parents={4:['0','1'],5:['2','3'],6:['4','5'],8:['6','7']}.get(i,[]))
    return dict(title='Семья Орловых', root='6', people=people,
                pairs=[['0','1'],['2','3'],['4','5'],['6','7']])


def closure(ids, edges):
    seen=set(ids)
    todo=list(seen)
    while todo:
        for i in edges[todo.pop()]:
            if i not in seen:
                seen.add(i)
                todo.append(i)
    return seen


class FamilyPath(QGraphicsPathItem):
    """Selection overlay, omitted when rendering to a file."""
    def __init__(self,path,color,style):
        super().__init__(path)
        self.setPen(QPen(QColor(color),5.5,style,Qt.RoundCap,Qt.RoundJoin))
        self.setZValue(-1)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.hide()

    def paint(self,p,option,widget):
        if widget is not None:
            super().paint(p,option,widget)


class Card(QGraphicsItem):
    box = QRectF(-92, 0, 184, 186)
    avatar = QRectF(-74, -28, 90, 90)

    def __init__(self, window, key):
        super().__init__()
        self.w, self.key = window, key
        self.setCursor(Qt.PointingHandCursor)
        self.setAcceptHoverEvents(True)
        self.active=False
        self.hot=None
        self.buttons={
            'menu': (QRectF(49,62,32,28),'Другие действия'),
            'add': (QRectF(49,4,32,28),'Добавить родственника'),
            'edit': (QRectF(49,33,32,28),'Редактировать карточку'),
        }

    def boundingRect(self):
        return QRectF(-97,-35,194,228)

    @property
    def controls_visible(self):
        return self.w.selected==self.key or (self.w.selected is None and self.active)

    def shape(self):
        path=QPainterPath()
        if self.w.photo_tiles:
            path.addRoundedRect(self.box.adjusted(0,-29,0,0),4,4)
            return path
        path.addRoundedRect(self.box,4,4)
        path.addRoundedRect(self.avatar.adjusted(-4,-4,4,4),4,4)
        path.setFillRule(Qt.WindingFill)
        return path

    def hoverEnterEvent(self,e):
        self.active=True
        self.setZValue(2)
        self.hoverMoveEvent(e)

    def hoverMoveEvent(self,e):
        self.hot=self.hit(e.pos()) if self.controls_visible else None
        name=self.w.people[self.key]['name']
        self.setToolTip(tr(self.buttons[self.hot][1] if self.hot else
                        (name if self.controls_visible and len(name)>18 else '')))
        self.update()

    def hit(self,point):
        return next((k for k,(r,_) in self.buttons.items() if r.contains(point)),None)

    def hoverLeaveEvent(self,e):
        self.active=False
        self.hot=None
        self.setToolTip(tr(''))
        self.setZValue(0)
        self.update()

    def controls(self,p,d):
        dark=self.w.dark_mode
        accent=QColor('#f0bb83' if dark else '#935127')
        ink=accent
        if self.w.photo_tiles:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#302b29' if dark else '#ffffff'))
            p.drawRoundedRect(QRectF(48,2,34,90),7,7)
        for key,(rect,_) in self.buttons.items():
            p.save()
            p.translate(rect.center())
            p.setPen(Qt.NoPen)
            if self.hot==key:
                p.setBrush(QColor('#584433' if dark else '#f3e3cb'))
                p.drawRoundedRect(QRectF(-13,-13,26,26),6,6)
            p.setPen(QPen(ink,1.6,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            if key=='menu':
                p.setBrush(ink)
                for x in (-5,0,5): p.drawEllipse(QPointF(x,0),.8,.8)
            elif key=='add':
                p.drawEllipse(QPointF(-3,-4),3,3)
                p.drawArc(QRectF(-9,2,12,10),0,180*16)
                p.drawLine(4,-1,10,-1)
                p.drawLine(7,-4,7,2)
            elif key=='edit':
                p.rotate(45)
                p.drawRect(QRectF(-2,-7,4,11))
                p.drawLine(-2,-4,2,-4)
                p.drawLine(-2,4,0,7)
                p.drawLine(0,7,2,4)
            p.restore()
        if self.w.hide_node_progress:
            return
        score=progress(d)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#655446' if dark else '#e4d7c6'))
        p.drawRoundedRect(QRectF(-75,166,100,4),2,2)
        p.setBrush(accent)
        p.drawRoundedRect(QRectF(-75,166,score,4),2,2)
        font=QFont('DejaVu Sans')
        font.setPixelSize(10)
        font.setBold(True)
        p.setFont(font)
        p.setPen(ink)
        p.drawText(QRectF(30,159,36,18),Qt.AlignRight|Qt.AlignVCenter,f'{score}%')

    def paint(self,p,option,widget,preview=False):
        d=self.w.people[self.key]
        conjecture=d.get('conjecture',False)
        p.save()
        if conjecture:
            p.setOpacity(p.opacity()*0.84)
        dark=self.w.dark_mode and widget is not None
        main=self.key==self.w.data['root']
        selected=self.key in self.w.selected_cards and widget is not None
        accent=QColor('#f0bb83' if dark else '#935127')
        highlight_main=main and self.w.highlight_main_node
        if highlight_main:
            accent=QColor('#80baff' if dark else '#2563bf')
        tile=self.w.photo_tiles
        box=self.box.adjusted(0,-29,0,0) if tile else self.box
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(48,34,20,20))
        p.drawRoundedRect(box.translated(0,3),4,4)
        fill=QColor('#2e2c2b' if dark else '#ffffff')
        if highlight_main:
            fill=QColor('#24364d' if dark else '#edf5ff')
        if conjecture:
            fill=QColor('#343438' if dark else '#e4e4e8')
        p.setBrush(fill)
        border=accent if highlight_main else QColor('#54504e' if dark else '#e2e0dd')
        p.setPen(QPen(border,2 if highlight_main else 1))
        p.drawRoundedRect(box,4,4)
        p.setPen(Qt.NoPen)
        if tile:
            avatar=QRectF(-91,-28,182,122)
            frame=QRectF()
        else:
            avatar=self.avatar
            frame=avatar.adjusted(-4,-4,4,4)
            p.setBrush(QColor(35,21,10,42))
            p.drawRoundedRect(frame.translated(1,2),4,4)
            p.setBrush(QColor('#f4f2ef' if dark else '#ffffff'))
            p.drawRoundedRect(frame,4,4)
        p.setBrush(QColor('#6a6a6e' if conjecture else ['#566c72','#965e4d','#77695f'][d['sex']]))
        p.drawRoundedRect(avatar,2,2)
        photo=QPixmap()
        if d.get('photo'):
            photo.loadFromData(base64.b64decode(d['photo']))
        parts=d['name'].split()
        if not photo.isNull():
            if conjecture:
                photo=QPixmap.fromImage(photo.toImage().convertToFormat(QImage.Format_Grayscale8))
            path=QPainterPath()
            path.addRoundedRect(avatar,2,2)
            p.save()
            p.setClipPath(path)
            photo=photo.scaled(avatar.size().toSize(),Qt.KeepAspectRatioByExpanding,Qt.SmoothTransformation)
            p.drawPixmap(avatar.center()-QPointF(photo.width()/2,photo.height()/2),photo)
            p.restore()
        else:
            p.setFont(QFont('DejaVu Serif',17,QFont.Bold))
            p.setPen(QColor('#fff9eb'))
            p.drawText(avatar,Qt.AlignCenter,''.join(s[0] for s in parts[:2]))
        if self.w.birthday_reminders and birthday_today(d,self.w.calendar_day):
            paint_birthday_badge(p,avatar)
        status=''
        if self.w.special_cards:
            colors=('#83baff','#ff9098') if dark else ('#2864c5','#c63645')
            if d['sex'] in (0,1):
                p.setPen(QPen(QColor(colors[d['sex']]),2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(avatar.adjusted(1,1,-1,-1),3,3)
            life=d.get('status') or ('Умер' if d.get('died') else '')
            if life=='Умер':
                status='Умерла' if d['sex']==1 else 'Умер'
            elif life=='Жив':
                status='Жива' if d['sex']==1 else 'Жив'
            if status:
                badge=QRectF(25,120,52,18)
                alive=life=='Жив'
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(('#254238' if dark else '#e4f4eb') if alive
                                  else ('#45414d' if dark else '#edeaf0')))
                p.drawRoundedRect(badge,4,4)
                p.setFont(QFont('DejaVu Sans',8))
                p.setPen(QColor(('#a3e6c1' if dark else '#236744') if alive
                                else ('#ded7e6' if dark else '#594f61')))
                p.drawText(badge,Qt.AlignCenter,tr(status))
        dates=' – '.join(filter(None,[d.get('born'),d.get('died')]))
        if self.w.show_living_age:
            age=living_age(d,self.w.calendar_day)
            if age:
                dates=' · '.join(filter(None,[age,dates]))
        detail=tr('Главная персона') if main else d.get('place','')
        ink=QColor('#fff3df' if dark else '#392d26')
        muted=QColor('#d9c7b6' if dark else '#705e50')
        name=d['name'].strip()
        font=QFont('DejaVu Sans' if tile else 'DejaVu Serif')
        font.setBold(True)
        font.setPixelSize(15 if tile else 18)
        p.setFont(font)
        if 'first' in d or 'surname' in d:
            first=d.get('first','').strip()
            surname=d.get('surname','').strip()
        else:
            first,_,surname=name.partition(' ')
            surname=surname.strip()
        given_names=' '.join(filter(None,(first,d.get('patronymic','').strip())))
        lines=[line for line in (surname,given_names) if line] or [name]
        compact=tile and len(lines)==2
        widths=[150]*len(lines)
        if not tile and len(lines)==2 and self.controls_visible and widget is not None and not preview:
            widths[0]=118
        size=14 if compact else font.pixelSize()
        while size>12:
            font.setPixelSize(size)
            metrics=QFontMetricsF(font,p.device())
            if all(metrics.horizontalAdvance(line)<=width for line,width in zip(lines,widths)):
                break
            size-=1
        font.setPixelSize(size)
        p.setFont(font)
        p.setPen(ink)
        for i,(line,width) in enumerate(zip(lines,widths)):
            center=(103+16*i if compact else 107) if tile else (85+22*i if len(lines)>1 else 101)
            advance=QFontMetricsF(font,p.device()).horizontalAdvance(line)
            p.save()
            p.translate(-75,center)
            p.scale(min(1,width/max(1,advance)),1)
            p.drawText(QRectF(0,-12,max(width,advance+2),24),Qt.AlignLeft|Qt.AlignVCenter,line)
            p.restore()
        for y,s,size in [(126 if compact else 119,dates,13),(142 if compact else 138,detail,12)]:
            font=QFont('DejaVu Sans')
            font.setPixelSize(size)
            p.setFont(font)
            p.setPen(accent if main and y==138 else muted)
            width=95 if status and y==119 else 152
            p.drawText(QRectF(-75,y,width,20),Qt.AlignLeft|Qt.AlignVCenter,
                       p.fontMetrics().elidedText(s,Qt.ElideRight,width))
        hover_only=self.active and not self.controls_visible
        if (selected or hover_only) and widget is not None:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(accent,2.5 if selected else 1.2))
            outline=QPainterPath()
            outline.addRoundedRect(box.adjusted(-2,-2,2,2),6,6)
            p.save()
            clip=QPainterPath()
            clip.addRect(self.boundingRect())
            cutout=QPainterPath()
            cutout.addRect(frame)
            p.setClipPath(clip.subtracted(cutout))
            p.drawPath(outline)
            p.restore()
        p.restore()
        if not preview and self.controls_visible and widget is not None:
            self.controls(p,d)

    def mousePressEvent(self,e):
        key,w,pos=self.key,self.w,e.screenPos()
        hit=None
        if e.button()==Qt.LeftButton:
            if e.modifiers() & Qt.ShiftModifier:
                w.select_card(key,extend=True)
                e.accept()
                return
            if self.controls_visible:
                hit=self.hit(e.pos())
            if not hit:
                w.select_card(None if w.selected_cards=={key} else key)
                e.accept()
                return
            w.select_card(key)
        elif e.button()!=Qt.RightButton:
            e.ignore()
            return
        callback={'add':w.add,'edit':w.edit}.get(hit,lambda i:w.actions(i,pos))
        QTimer.singleShot(0,lambda:callback(key))
        e.accept()


class Canvas(QGraphicsView):
    background_press = None
    moved = False
    clear_on_background_click = True
    fit_on_resize = True

    def mousePressEvent(self,event):
        if event.button()==Qt.LeftButton:
            self.background_press = (event.pos() if not isinstance(self.itemAt(event.pos()),Card)
                                     else None)
            self.moved = False
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self.background_press is not None and event.pos()!=self.background_press:
            self.moved = True
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.LeftButton:
            click = self.background_press == event.pos() and not self.moved
            self.background_press = None
            if click and self.clear_on_background_click:
                self.clear_selection()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:
            self.clear_selection()
            return
        super().keyPressEvent(event)

    def pan(self,dx,dy):
        self.auto_fit=False
        for scrollbar,delta in ((self.horizontalScrollBar(),dx),
                                (self.verticalScrollBar(),dy)):
            if delta:
                scrollbar.setValue(scrollbar.value()+delta)

    def drawBackground(self,p,r):
        dark=self.window().dark_mode
        p.save()
        p.resetTransform()
        if dark:
            background=QLinearGradient(0,0,0,self.height())
            background.setColorAt(0,QColor('#211d2c'))
            background.setColorAt(1,QColor('#171622'))
        else:
            background=QColor('#f2f2f4')
        p.fillRect(self.viewport().rect(),background)
        p.restore()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.fit_on_resize and getattr(self,'auto_fit',False):
            self.fit_tree()

    def wheelEvent(self,event):
        pixels=event.pixelDelta()
        steps=pixels.y()/90 if not pixels.isNull() else event.angleDelta().y()/120
        if steps:
            self.zoom(1.15**max(-2,min(2,steps)))
        event.accept()

    def zoom(self,k):
        if .025 < self.transform().m11()*k < 3:
            self.auto_fit=False
            self.scale(k,k)
            self.zoom_changed()


class ProjectMenu(QMenu):
    rename_requested = pyqtSignal(object)

    def mousePressEvent(self,event):
        if event.button()==Qt.RightButton:
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.RightButton:
            action=self.actionAt(event.pos())
            if action and action.data() is not None:
                self.rename_requested.emit(action.data())
            event.accept()
            return
        super().mouseReleaseEvent(event)


class Tree(QWidget):
    def __init__(self,folder):
        super().__init__()
        self.folder=Path(folder)
        self.folder.mkdir(parents=True,exist_ok=True)
        self.preferences=QSettings(str(self.folder/'preferences.ini'),QSettings.IniFormat)
        self.language=self.preferences.value('language',type=str)
        if self.language not in ('ru','en'):
            system_locale=QLocale.system()
            ui_languages=system_locale.uiLanguages()
            primary=QLocale(ui_languages[0]) if ui_languages else system_locale
            self.language='ru' if primary.language()==QLocale.Russian else 'en'
            self.preferences.setValue('language',self.language)
        set_language(self.language)
        self.dark_mode=self.preferences.value('dark_mode',True,type=bool)
        self.inline_dialogs=self.preferences.value('inline_dialogs',True,type=bool)
        self.inline_resize=self.preferences.value('inline_resize',False,type=bool)
        self.highlight_main_node=self.preferences.value('highlight_main_node',True,type=bool)
        self.transparent_panels=self.preferences.value('transparent_panels',True,type=bool)
        self.relative_menu_style=self.preferences.value('relative_menu_style','orbit')
        self.map_overlay=self.preferences.value('map_overlay',False,type=bool)
        self.photo_tiles=self.preferences.value('node_style','archive')=='photo'
        self.focus_new_relative=self.preferences.value('focus_new_relative',True,type=bool)
        self.auto_patronymic=self.preferences.value('auto_patronymic',False,type=bool)
        self.hide_male_maiden=self.preferences.value('hide_male_maiden',True,type=bool)
        self.person_reading_mode=self.preferences.value('person_reading_mode',False,type=bool)
        self.questionnaire_mode=self.preferences.value('questionnaire_mode',False,type=bool)
        self.special_cards=self.preferences.value('special_cards',False,type=bool)
        self.extended_contacts=self.preferences.value('extended_contacts',False,type=bool)
        self.hide_node_progress=self.preferences.value('hide_node_progress',False,type=bool)
        self.show_living_age=self.preferences.value('show_living_age',True,type=bool)
        self.birthday_reminders=self.preferences.value('birthday_reminders',True,type=bool)
        self.calendar_day=date.today()
        self.last=self.folder/'last'
        self.path=self.folder/'demo.json'
        if self.last.exists():
            previous=self.folder/Path(self.last.read_text()).name
            if previous.is_file() and previous.suffix=='.json': self.path=previous
        self.history=[]
        self.setWindowTitle(tr('Arbor • Семейное древо'))
        self.resize(1200,850)
        self.setMinimumSize(900,600)
        self.setStyleSheet("""
        QWidget {font: 14px 'DejaVu Sans'; color:#26253b; background:white}
        QPushButton,QComboBox,QLineEdit,QSpinBox,QTextEdit {border:1px solid #e6e5ef;
        border-radius:9px; padding:9px; background:white}
        QPushButton:hover,QMenu::item:selected {background:#eeebff;color:#593bf1}
        QPushButton#primary {background:#6148ee;color:white;font-weight:bold}
        QMenu::item {padding:9px 18px}
        QListWidget {border:0} QListWidget::item {padding:10px}
        QGraphicsView {border:0} """)
        self.main_layout=layout=QGridLayout(self)
        layout.setRowStretch(1,1)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        self.setStyleSheet(self.styleSheet()+"""
        #top, #bottom {background:white}
        #top {border-bottom:1px solid #e3e4ee}
        #bottom {border-top:1px solid #e3e4ee}
        QPushButton[tool="true"] {border:0;padding:9px 10px;font-size:13px;border-radius:7px}
        QPushButton[tool="true"]:hover {background:#f0edff}
        QPushButton#newRelative {background:#624ad8;color:white;border:0;padding:10px 14px;font-weight:bold}
        QPushButton#newRelative:hover {background:#5038c4}
        QPushButton#treeTitle {font:bold 15px "DejaVu Sans";border:none;padding:8px}
        QComboBox#filter {border:1px solid #e1e3ef;padding:7px 22px 7px 10px;font-size:13px}
        QComboBox#filter::drop-down {width:24px;border:0}
        QComboBox#filter::down-arrow {image:url('ARROW');width:10px;height:7px}
        """.replace('ARROW',Path(__file__).with_name('chevron.svg').as_posix()))
        def strip(name):
            frame=QFrame()
            frame.setObjectName(name)
            layout.addWidget(frame,0 if name=='top' else 2,0)
            row=QHBoxLayout(frame)
            row.setContentsMargins(18,12,18,12)
            row.setSpacing(5)
            return row
        def button(row,icon,text,fn,tip='',primary=False):
            b=QPushButton(text)
            b.setCursor(Qt.PointingHandCursor)
            b.setProperty('tool',True)
            if primary: b.setObjectName('newRelative')
            if icon:
                b.setProperty('glyphName',icon)
                b.setIcon(glyph(icon,'white' if primary else '#55546b'))
            b.setIconSize(QSize(18,18))
            b.setToolTip(tr(tip or text))
            b.setAccessibleName(tr(tip or text))
            b.clicked.connect(lambda:fn())
            row.addWidget(b)
            return b
        def divider(row):
            rule=QFrame()
            rule.setFixedSize(1,24)
            rule.setStyleSheet('background:#e2e2ed')
            row.addSpacing(7)
            row.addWidget(rule)
            row.addSpacing(7)
        bar=strip('top')
        mark=QLabel()
        mark.setFixedSize(34,34)
        mark.setAlignment(Qt.AlignCenter)
        brand_icon=arbor_icon()
        mark.setPixmap(brand_icon.pixmap(34,34))
        self.setWindowIcon(brand_icon)
        bar.addWidget(mark)
        logo=QLabel('Arbor')
        logo.setStyleSheet('font:bold 20px "DejaVu Sans";color:#39354e')
        bar.addWidget(logo)
        divider(bar)
        self.title=button(bar,None,'',self.projects,'Выбрать или создать древо')
        self.title.setObjectName('treeTitle')
        self.title.setMaximumWidth(195)
        self.title.setContextMenuPolicy(Qt.CustomContextMenu)
        self.title.customContextMenuRequested.connect(self.project_context)
        bar.addStretch()
        button(bar,'search','Поиск',self.search,'Поиск по древу · Ctrl+F')
        button(bar,'filter','Настройки',self.settings)
        bar.addSpacing(7)
        button(bar,'add','Родственник',lambda:self.add(self.selected or self.data['root']),
               'Добавить к выбранной или главной персоне',True)
        self.scene=QGraphicsScene(self)
        self.selected=None
        self.selected_cards=set()
        self.view=Canvas(self.scene)
        self.view.fit_on_resize=self.preferences.value('fit_on_resize',True,type=bool)
        self.view.clear_on_background_click=self.preferences.value('clear_on_background_click',True,type=bool)
        self.view.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.view.clear_selection=lambda:self.select_card(None)
        self.view.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        self.view.setDragMode(QGraphicsView.ScrollHandDrag)
        self.view.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        bottom=strip('bottom')
        self.theme_button=button(bottom,None,'☾',self.toggle_theme)
        self.theme_button.setAccessibleName(tr('Включить тёмную тему'))
        self.theme_button.setToolTip(tr('Включить тёмную тему'))
        divider(bottom)
        self.count=QLabel()
        self.count.setStyleSheet('font-size:13px;color:#625f78')
        bottom.addWidget(self.count)
        divider(bottom)
        self.mode=QComboBox()
        self.mode.addItems(['Все персоны','Кровные с партнёрами','Только кровные','Предки и потомки','Только предки','Только потомки'])
        self.depth=QComboBox()
        self.depth.addItems(['Все поколения','1 поколение','2 поколения','3 поколения','4 поколения','5 поколений','6 поколений','7 поколений'])
        self.filter_button=button(bottom,'filter','Фильтр',self.tree_filter,
                                  'Фильтры родства и поколений')
        bottom.addStretch()
        divider(bottom)
        button(bottom,'minus','',lambda:self.view.zoom(1/1.2),'Уменьшить')
        self.zoom_label=QLabel()
        self.zoom_label.setFixedWidth(48)
        self.zoom_label.setAlignment(Qt.AlignCenter)
        bottom.addWidget(self.zoom_label)
        button(bottom,'add','',lambda:self.view.zoom(1.2),'Увеличить')
        button(bottom,'fit','Вписать',self.fit,'Показать всё древо')
        self.view.zoom_changed=lambda:self.zoom_label.setText(f'{self.view.transform().m11():.0%}')
        self.view.fit_tree=self.fit
        self.panels=(bar.parentWidget(),bottom.parentWidget())
        self.update_panel_style()
        self.mode.currentIndexChanged.connect(self.draw)
        self.depth.currentIndexChanged.connect(self.draw)
        for key,dx,dy in [(Qt.Key_Left,-70,0),(Qt.Key_Right,70,0),
                          (Qt.Key_Up,0,-70),(Qt.Key_Down,0,70)]:
            QShortcut(QKeySequence(key),self,
                      activated=lambda dx=dx,dy=dy:self.view.pan(dx,dy),
                      context=Qt.WidgetWithChildrenShortcut)
        physical_bindings={}
        for keys,action in [
            (('Ctrl+N','Ctrl+Т'),lambda:self.add(self.selected or self.data['root'])),
            (('Ctrl+R','Ctrl+К'),lambda:self.edit(self.selected or self.data['root'])),
            (('Ctrl+F','Ctrl+А'),self.search),
            (('Ctrl+Z','Ctrl+Я'),self.undo),
        ]:
            physical_bindings[int(Qt.ControlModifier),keys[0][-1].lower()]=action
            for key in keys:
                QShortcut(QKeySequence(key),self,activated=action,
                          context=Qt.WidgetWithChildrenShortcut)
        for key in (Qt.Key_Return,Qt.Key_Enter):
            QShortcut(QKeySequence(key),self,activated=self.open_selected_card,
                      context=Qt.WidgetWithChildrenShortcut)
        for keys,dx,dy in [('AHФР',-1,0),('DLВД',1,0),
                           ('WKЦЛ',0,-1),('SJЫО',0,1)]:
            navigate=lambda dx=dx,dy=dy:self.navigate_cards(dx,dy)
            for key in keys[:2]:
                physical_bindings[int(Qt.NoModifier),key.lower()]=navigate
            for key in keys:
                QShortcut(QKeySequence(key),self,activated=navigate,
                          context=Qt.WidgetWithChildrenShortcut)
        self.physical_shortcuts=PhysicalShortcuts(self,physical_bindings)
        if not self.path.exists():
            self.path=next(iter(sorted(self.folder.glob('*.json'))),self.path)
        self.load(self.path)
        if self.dark_mode:
            self.apply_theme()
        QTimer.singleShot(0,self.fit)
        self.calendar_timer=QTimer(self)
        self.calendar_timer.timeout.connect(self.refresh_calendar_day)
        self.calendar_timer.start(60_000)
        self.view.setFocus()

    def refresh_calendar_day(self):
        today=date.today()
        if today!=self.calendar_day:
            self.calendar_day=today
            if self.birthday_reminders or self.show_living_age:
                self.scene.update()

    def update_panel_style(self):
        layout=self.main_layout
        layout.removeWidget(self.view)
        if self.transparent_panels:
            layout.addWidget(self.view,0,0,3,1)
        else:
            layout.addWidget(self.view,1,0)
        for panel in self.panels:
            panel.setStyleSheet(
                f'QFrame#{panel.objectName()} {{background:transparent;border:none}} '
                f'QFrame#{panel.objectName()} QLabel {{background:transparent}}'
                if self.transparent_panels else '')
            panel.raise_()

    def toggle_theme(self):
        self.dark_mode=not self.dark_mode
        self.preferences.setValue('dark_mode',self.dark_mode)
        self.preferences.sync()
        self.apply_theme()

    def apply_theme(self):
        theme_styles(self,self.dark_mode)
        label='Включить светлую тему' if self.dark_mode else 'Включить тёмную тему'
        self.theme_button.setAccessibleName(tr(label))
        self.theme_button.setToolTip(tr(label))
        for button in self.findChildren(QPushButton):
            icon=button.property('glyphName')
            if icon and button.objectName()!='newRelative':
                button.setIcon(glyph(icon,'#cfc4e5' if self.dark_mode else '#55546b'))
        self.update_panel_style()
        self.view.viewport().update()

    @property
    def people(self):
        return self.data['people']

    def load(self,path):
        try:
            data=load_family(path) if path.exists() else demo()
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as err:
            message(self,'Ошибка чтения дерева',f'{path.name} — {err}')
            if hasattr(self,'data'):
                return
            path=family_path(self.folder,'Пример')
            data=demo()
        self.selected=None
        self.selected_cards=set()
        self.path=path
        self.data=data
        self.history=[]
        self.mode.setCurrentIndex(0)
        self.depth.setCurrentIndex(0)
        self.save()

    def save(self, *, infer_patronymics=True, redraw=True):
        if self.auto_patronymic and infer_patronymics:
            for person in self.people.values():
                if person.get('patronymic','').strip():
                    continue
                fathers=[self.people[key] for key in person['parents']
                         if key in self.people and self.people[key]['sex']==0]
                if len(fathers)==1:
                    father=fathers[0]
                    name=father.get('first',father['name'].partition(' ')[0])
                    patronymic=patronymic_from_name(name,person['sex'])
                    if patronymic:
                        person['patronymic']=patronymic
        try:
            save_family(self.path,self.data)
            self.last.write_text(self.path.name)
        except OSError as err:
            message(self,'Ошибка сохранения',str(err))
        if redraw:
            self.draw()

    def before(self):
        self.history=(self.history+[deepcopy(self.data)])[-30:]

    def undo(self):
        if self.history:
            self.data=self.history.pop()
            self.save(infer_patronymics=False)

    def projects(self):
        menu=popup(self,ProjectMenu)
        rename_target=[]
        def request_rename(file):
            rename_target.append(file)
            menu.close()
        menu.rename_requested.connect(request_rename)
        for file in sorted(self.folder.glob('*.json')):
            try:
                title=json.loads(file.read_text())['title']
            except (OSError,ValueError,KeyError,TypeError):
                title=file.name
            action=menu.addAction(title,lambda checked=False,f=file:self.load(f))
            action.setData(file)
        menu.addSeparator()
        menu.addAction('Новое древо',self.new)
        menu.exec_(self.title.mapToGlobal(self.title.rect().bottomLeft()))
        if rename_target:
            self.rename(rename_target[0])

    def project_context(self,point):
        menu=popup(self.title)
        menu.addAction('Переименовать',self.rename)
        menu.exec_(self.title.mapToGlobal(point))

    def tree_filter(self):
        dialog=RowsDialog(self,'Фильтр дерева',460)
        for label_text,source in [('Кого показывать',self.mode),
                                  ('Глубина дерева',self.depth)]:
            label=QLabel(label_text)
            label.setStyleSheet('font-weight:bold')
            field=QComboBox()
            field.addItems([source.itemText(index) for index in range(source.count())])
            field.setCurrentIndex(source.currentIndex())
            label.setBuddy(field)
            field.setAccessibleName(tr(label_text))
            dialog.body.addWidget(label)
            dialog.body.addWidget(field)
            if source is self.mode:
                mode_field=field
                dialog.body.addSpacing(8)
            else:
                depth_field=field
        dialog.action('Отмена',dialog.reject)
        dialog.action('Применить',dialog.accept,'main')
        if dialog.exec_():
            mode_index=mode_field.currentIndex()
            depth_index=depth_field.currentIndex()
            if (mode_index,depth_index)!=(self.mode.currentIndex(),self.depth.currentIndex()):
                mode_blocker=QSignalBlocker(self.mode)
                depth_blocker=QSignalBlocker(self.depth)
                self.mode.setCurrentIndex(mode_index)
                self.depth.setCurrentIndex(depth_index)
                del mode_blocker,depth_blocker
                self.draw()
            active=(mode_index!=0)+(depth_index!=0)
            self.filter_button.setText(f'Фильтр · {active}' if active else 'Фильтр')
        dialog.deleteLater()

    def settings(self):
        dialog=RowsDialog(self,'Настройки дерева',710)
        dialog.resize(710,340)
        dialog.setStyleSheet(dialog.styleSheet()+"""
            QListWidget#sections {border:0;outline:0;selection-background-color:#edeafd;selection-color:#503bc2}
            QListWidget#sections::item {padding:10px 12px;border-radius:7px;border-bottom:1px solid #ececf3}
            QListWidget#sections::item:selected {background:#edeafd;color:#503bc2}
        """)
        columns=QHBoxLayout()
        columns.setSpacing(22)
        dialog.body.addLayout(columns)
        sections=QListWidget()
        sections.setObjectName('sections')
        sections.setAccessibleName(tr('Разделы настроек'))
        sections.setFixedWidth(156)
        columns.addWidget(sections)
        divider=QFrame()
        divider.setFixedWidth(1)
        divider.setStyleSheet('background:#e4e4ee')
        columns.addWidget(divider)
        pages=QStackedWidget()
        columns.addWidget(pages,1)

        sections.addItem('Главные')
        general_page=QWidget()
        general_layout=QVBoxLayout(general_page)
        general_layout.setContentsMargins(0,0,0,0)
        pages.addWidget(general_page)

        general_layout.setSpacing(8)
        language_row=QHBoxLayout()
        language_row.addWidget(QLabel('Язык интерфейса'))
        language=QComboBox()
        language.addItem('Русский','ru')
        language.addItem('English','en')
        language.setCurrentIndex(max(0,language.findData(self.language)))
        language_row.addWidget(language,1)
        general_layout.addLayout(language_row)
        border,active,accent,disabled=(
            ('#51495f','#393052','#ad96fb','#91899f') if self.dark_mode else
            ('#e2dfea','#f0edff','#795ad3','#898399'))

        def setting(label,checked):
            checkbox=QCheckBox(label)
            checkbox.setCursor(Qt.PointingHandCursor)
            checkbox.setFixedHeight(46)
            checkbox.setStyleSheet(f"""
                QCheckBox {{border:1px solid {border};border-radius:7px;
                            padding:0 12px;spacing:12px}}
                QCheckBox:checked {{background:{active};border-color:{accent}}}
                QCheckBox:hover {{border-color:{accent}}}
                QCheckBox:disabled {{color:{disabled};background:transparent;border-color:{border}}}
                QCheckBox::indicator {{width:16px;height:16px}}
            """)
            checkbox.setChecked(checked)
            general_layout.addWidget(checkbox)
            return checkbox

        resize=setting('Вписывать дерево при изменении размера окна',
                       self.view.fit_on_resize)
        clear=setting('Снимать выделение щелчком по фону',
                      self.view.clear_on_background_click)
        highlight=setting('Подсвечивать главную ноду синим',self.highlight_main_node)
        inline=setting('Открывать окна внутри программы',self.inline_dialogs)
        inline_resize=setting('Разрешить менять размер встроенных окон',self.inline_resize)
        inline_resize.setEnabled(inline.isChecked())
        inline.toggled.connect(inline_resize.setEnabled)
        general_layout.addStretch()
        sections.addItem('Семьи')
        family_page=QWidget()
        family_layout=QVBoxLayout(family_page)
        family_layout.setContentsMargins(0,0,0,0)
        families=QTableWidget(0,1)
        families.setObjectName('families')
        families.setHorizontalHeaderLabels([tr('Название семьи')])
        families.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        families.verticalHeader().hide()
        families.setShowGrid(False)
        families.setSelectionBehavior(QAbstractItemView.SelectRows)
        families.setSelectionMode(QAbstractItemView.SingleSelection)
        families.setEditTriggers(QAbstractItemView.NoEditTriggers)
        family_layout.addWidget(families)
        rename_button=QPushButton('Переименовать')
        rename_button.setObjectName('main')
        family_actions=QHBoxLayout()
        folder_button=QPushButton('Папка семей')
        folder_button.clicked.connect(lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder.resolve()))))
        family_actions.addWidget(folder_button)
        family_actions.addStretch()
        delete_button=QPushButton('Удалить')
        delete_button.setObjectName('danger')
        family_actions.addWidget(delete_button)
        family_actions.addWidget(rename_button)
        root_button=QPushButton('Главная персона')
        family_actions.addWidget(root_button)
        family_layout.addLayout(family_actions)
        pages.addWidget(family_page)

        def refresh_families(selected):
            families.setRowCount(0)
            for file in sorted(self.folder.glob('*.json')):
                try:
                    title=json.loads(file.read_text())['title']
                except (OSError,ValueError,KeyError):
                    continue
                row=families.rowCount()
                families.insertRow(row)
                item=QTableWidgetItem(title)
                item.setData(Qt.UserRole,file)
                families.setItem(row,0,item)
                if file==selected:
                    families.selectRow(row)
            if families.rowCount() and families.currentRow()<0:
                families.selectRow(0)
            rename_button.setEnabled(families.currentItem() is not None)
            root_button.setEnabled(families.currentItem() is not None)

        def rename_family():
            item=families.currentItem()
            if item is not None:
                file=item.data(Qt.UserRole)
                self.rename(file,parent=dialog)
                refresh_families(file)

        def delete_family():
            item=families.currentItem()
            if item is not None and self.delete_family(item.data(Qt.UserRole),item.text(),dialog):
                refresh_families(self.path)

        def choose_family_root():
            item=families.currentItem()
            if item is not None:
                self.choose_root(item.data(Qt.UserRole),dialog)

        root_button.clicked.connect(choose_family_root)
        delete_button.clicked.connect(delete_family)
        families.currentItemChanged.connect(
            lambda item,_:delete_button.setEnabled(item is not None))
        delete_button.setEnabled(False)
        refresh_families(self.path)
        rename_button.clicked.connect(rename_family)
        families.itemActivated.connect(lambda _:rename_family())
        sections.addItem('Импорт / экспорт')
        transfer_page=QWidget()
        transfer_layout=QVBoxLayout(transfer_page)
        transfer_layout.setContentsMargins(0,0,0,0)
        tabs=QTabWidget()
        tabs.setObjectName('transferTabs')
        transfer_layout.addWidget(tabs)

        def import_and_refresh(markdown=False,txt=False):
            if self.import_json(dialog,markdown=markdown,txt=txt):
                refresh_families(self.path)

        for name,actions in [
            ('Импорт',[
                ('Импортировать семью из JSON',lambda:import_and_refresh()),
                ('Импортировать семью из TXT',lambda:import_and_refresh(txt=True)),
                ('Импортировать семью из Markdown',lambda:import_and_refresh(True)),
            ]),
            ('Экспорт',[
                ('Экспортировать открытую семью в JSON',lambda:self.export_json(dialog)),
                ('Экспортировать открытую семью в TXT',lambda:self.export_json(dialog,txt=True)),
                ('Экспортировать открытую семью в Markdown',lambda:self.export_json(dialog,markdown=True)),
                ('Экспортировать дерево в PDF или PNG',lambda:self.export(dialog,image_only=True)),
            ]),
        ]:
            page=QWidget()
            actions_layout=QVBoxLayout(page)
            for label,action in actions:
                button=QPushButton(label)
                button.clicked.connect(action)
                actions_layout.addWidget(button,0,Qt.AlignLeft)
            actions_layout.addStretch()
            tabs.addTab(page,name)
        pages.addWidget(transfer_page)
        sections.addItem('Вид')
        view_page=QWidget()
        view_layout=QVBoxLayout(view_page)
        view_layout.setContentsMargins(0,0,0,0)
        style_selector=QComboBox()
        style_selector.setAccessibleName(tr('Стиль карточек'))
        style_selector.addItem('Семейный архив','archive')
        style_selector.addItem('Фотоплитка','photo')
        style_selector.setCurrentIndex(int(self.photo_tiles))
        view_layout.addWidget(QLabel('Стиль карточек'))
        view_layout.addWidget(style_selector)
        map_style=QComboBox()
        map_style.setAccessibleName(tr('Окно выбора места'))
        map_style.addItems(['Список слева','Карта с поиском'])
        map_style.setCurrentIndex(int(self.map_overlay))
        view_layout.addWidget(QLabel('Окно выбора места'))
        view_layout.addWidget(map_style)
        relative_menu=QComboBox()
        relative_menu.setAccessibleName(tr('Меню добавления родственника'))
        relative_menu.addItem('Орбита','orbit')
        relative_menu.addItem('Радиальное меню','radial')
        relative_menu.setCurrentIndex(int(self.relative_menu_style=='radial'))
        view_layout.addWidget(QLabel('Меню добавления родственника'))
        view_layout.addWidget(relative_menu)
        transparent=QCheckBox('Прозрачные панели на главном экране')
        transparent.setChecked(self.transparent_panels)
        view_layout.addWidget(transparent)
        hide_progress=QCheckBox('Не показывать полосу заполнения ноды')
        hide_progress.setChecked(self.hide_node_progress)
        view_layout.addWidget(hide_progress)
        show_living_age=QCheckBox('Показывать возраст живых родственников')
        show_living_age.setChecked(self.show_living_age)
        view_layout.addWidget(show_living_age)
        birthday_reminders=QCheckBox('Напоминать о днях рождения родственников')
        birthday_reminders.setChecked(self.birthday_reminders)
        view_layout.addWidget(birthday_reminders)
        extended_contacts=QCheckBox('Расширенные контакты')
        extended_contacts.setChecked(self.extended_contacts)
        view_layout.addWidget(extended_contacts)
        special_cards=QCheckBox('Особое оформление карточек')
        special_cards.setChecked(self.special_cards)
        view_layout.addWidget(special_cards)
        focus_new_relative=QCheckBox('Переключать камеру на новых родственников')
        focus_new_relative.setChecked(self.focus_new_relative)
        view_layout.addWidget(focus_new_relative)
        auto_patronymic=QCheckBox('Заполнять отчество по имени отца')
        auto_patronymic.setChecked(self.auto_patronymic)
        view_layout.addWidget(auto_patronymic)
        hide_male_maiden=QCheckBox('Скрывать фамилию при рождении у мужчин')
        hide_male_maiden.setChecked(self.hide_male_maiden)
        view_layout.addWidget(hide_male_maiden)
        person_reading_mode=QCheckBox('Показывать поля карточки как текст до редактирования')
        person_reading_mode.setChecked(self.person_reading_mode)
        view_layout.addWidget(person_reading_mode)
        questionnaire=QCheckBox('Режим «Анкета» в редакторе персоны')
        questionnaire.setChecked(self.questionnaire_mode)
        view_layout.addWidget(questionnaire)
        view_layout.addStretch()
        pages.addWidget(view_page)
        sections.currentRowChanged.connect(pages.setCurrentIndex)
        sections.setCurrentRow(0)
        dialog.action('Отмена',dialog.reject)
        dialog.action('Применить',dialog.accept,'main')
        if dialog.exec_():
            self.relative_menu_style=relative_menu.currentData()
            self.preferences.setValue('relative_menu_style',self.relative_menu_style)
            self.map_overlay=map_style.currentIndex()==1
            self.preferences.setValue('map_overlay',self.map_overlay)
            self.photo_tiles=style_selector.currentData()=='photo'
            self.preferences.setValue('node_style',style_selector.currentData())
            self.highlight_main_node=highlight.isChecked()
            self.preferences.setValue('highlight_main_node',self.highlight_main_node)
            self.transparent_panels=transparent.isChecked()
            self.preferences.setValue('transparent_panels',self.transparent_panels)
            self.hide_node_progress=hide_progress.isChecked()
            self.preferences.setValue('hide_node_progress',self.hide_node_progress)
            self.show_living_age=show_living_age.isChecked()
            self.preferences.setValue('show_living_age',self.show_living_age)
            self.birthday_reminders=birthday_reminders.isChecked()
            self.preferences.setValue('birthday_reminders',self.birthday_reminders)
            self.update_panel_style()
            self.scene.update()
            self.inline_dialogs=inline.isChecked()
            self.inline_resize=inline_resize.isChecked()
            self.view.fit_on_resize=resize.isChecked()
            self.view.clear_on_background_click=clear.isChecked()
            self.preferences.setValue('inline_dialogs',self.inline_dialogs)
            self.preferences.setValue('inline_resize',self.inline_resize)
            self.preferences.setValue('fit_on_resize',self.view.fit_on_resize)
            self.preferences.setValue('clear_on_background_click',self.view.clear_on_background_click)
            self.hide_male_maiden=hide_male_maiden.isChecked()
            self.preferences.setValue('hide_male_maiden',self.hide_male_maiden)
            self.person_reading_mode=person_reading_mode.isChecked()
            self.preferences.setValue('person_reading_mode',self.person_reading_mode)
            self.questionnaire_mode=questionnaire.isChecked()
            self.preferences.setValue('questionnaire_mode',self.questionnaire_mode)
            self.special_cards=special_cards.isChecked()
            self.preferences.setValue('special_cards',self.special_cards)
            self.extended_contacts=extended_contacts.isChecked()
            self.preferences.setValue('extended_contacts',self.extended_contacts)
            self.focus_new_relative=focus_new_relative.isChecked()
            self.preferences.setValue('focus_new_relative',self.focus_new_relative)
            enable_patronymic=auto_patronymic.isChecked() and not self.auto_patronymic
            self.auto_patronymic=auto_patronymic.isChecked()
            self.preferences.setValue('auto_patronymic',self.auto_patronymic)
            selected_language=language.currentData()
            self.preferences.setValue('language',selected_language)
            self.preferences.sync()
            if selected_language!=self.language:
                message(self,'Язык интерфейса изменён','Перезапустите Arbor, чтобы применить выбранный язык.')
            if enable_patronymic:
                self.before()
                self.save()
        dialog.deleteLater()

    def delete_family(self,file,title,parent):
        if not message(parent,'Удалить семью?',
                       f'Древо «{title}» будет удалено из списка. Копия сохранится в папке deleted.',
                       'Удалить'):
            return False
        active=file==self.path
        alternatives=[path for path in sorted(self.folder.glob('*.json')) if path!=file]
        try:
            archive=self.folder/'deleted'
            archive.mkdir(exist_ok=True)
            file.replace(archive/(uuid.uuid4().hex+'.json'))
        except OSError as err:
            message(parent,'Ошибка удаления',str(err))
            return False
        if active:
            for candidate in alternatives:
                try:
                    data=json.loads(candidate.read_text())
                    if data['root'] in data['people']:
                        self.load(candidate)
                        return True
                except (OSError,ValueError,KeyError,TypeError):
                    continue
            self.create_tree('Моя семья')
        return True

    def choose_root(self,file,parent):
        active=file==self.path
        try:
            data=self.data if active else load_family(file)
            dialog=RowsDialog(parent,'Главная персона · '+data['title'])
            choices=QComboBox()
            for key,person in data['people'].items():
                choices.addItem(person['name'],key)
                if key==data['root']:
                    choices.setCurrentIndex(choices.count()-1)
            dialog.body.addWidget(choices)
            dialog.action('Отмена',dialog.reject)
            dialog.action('Сохранить',dialog.accept,'main')
            accepted=dialog.exec_()
            key=choices.currentData()
            dialog.deleteLater()
            if not accepted or key==data['root']:
                return
            if active:
                self.before()
                data['root']=key
                self.save()
            else:
                data['root']=key
                save_family(file,data)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as err:
            message(parent,'Ошибка выбора главной персоны',str(err))

    def rename(self,file=None,parent=None):
        file=self.path if file is None else file
        active=file==self.path
        try:
            data=self.data if active else json.loads(file.read_text())
            title,ok=prompt(parent or self,'Переименовать древо','Название древа',text=data['title'])
            if not ok or not title.strip() or title.strip()==data['title']:
                return
            if active:
                self.before()
                self.data['title']=title.strip()
                self.save()
            else:
                data['title']=title.strip()
                temporary=file.with_suffix('.tmp')
                temporary.write_text(format_family_json(family_document(data)),encoding='utf-8')
                temporary.replace(file)
        except (OSError,ValueError) as err:
            message(parent or self,'Ошибка переименования',str(err))

    def new(self):
        title,ok=prompt(self,'Новое древо','Название древа')
        if not ok or not title.strip(): return
        self.create_tree(title.strip())

    def create_tree(self,title):
        d=dict(name='Я',first='Я',surname='',sex=2,parents=[])
        self.selected=None
        self.selected_cards=set()
        self.data=dict(title=title.strip(),root='0',people={'0':d},pairs=[])
        self.history=[]
        self.path=family_path(self.folder,title)
        self.mode.setCurrentIndex(0)
        self.depth.setCurrentIndex(0)
        self.save()

    def open_selected_card(self):
        if self.selected in self.cards:
            self.edit(self.selected)

    def navigate_cards(self,dx,dy):
        if not self.pos:
            return
        current=self.selected
        if current not in self.pos:
            target=self.data['root']
            if target not in self.pos:
                target=next(iter(self.pos))
        else:
            x,y=self.pos[current]
            candidates=[]
            for key,(other_x,other_y) in self.pos.items():
                forward=(other_x-x)*dx+(other_y-y)*dy
                if forward>1:
                    across=(other_x-x)*dy-(other_y-y)*dx
                    candidates.append((forward**2+4*across**2,key))
            if not candidates:
                return
            target=min(candidates)[1]
        self.select_card(target)
        self.view.ensureVisible(self.cards[target].sceneBoundingRect(),24,24)

    def select_card(self,key,*,extend=False,preserve=False):
        previous=self.selected_cards.copy()
        if preserve:
            self.selected_cards.intersection_update(self.cards)
        elif extend:
            self.selected_cards.symmetric_difference_update({key})
        else:
            self.selected_cards={key} if key is not None else set()
        self.selected=key if key in self.selected_cards else next(
            (i for i in self.cards if i in self.selected_cards),None)
        for i,card in self.cards.items():
            if card.active or i in previous or i in self.selected_cards:
                card.update()
        parents={parent for i in self.selected_cards for parent in self.people[i]['parents']}
        for (a,b),path in self.paths.items():
            sibling=a in parents and b in self.children[a]
            path.setVisible(a in self.selected_cards or b in self.selected_cards or sibling)

    def draw(self):
        self.scene.clear()
        self.cards={}
        self.paths={}
        self.title.setToolTip(tr(self.data['title']+' • ПКМ для переименования'))
        self.title.setText(self.title.fontMetrics().elidedText(self.data['title'],Qt.ElideRight,160)+'  ▾')
        root=self.data['root']
        up,down,partners=defaultdict(list),defaultdict(list),defaultdict(list)
        for i,d in self.people.items():
            up[i]=d['parents']
            for parent in up[i]: down[parent].append(i)
        for a,b in self.data['pairs']:
            partners[a].append(b)
            partners[b].append(a)
        siblings=defaultdict(list)
        for a,b in self.data.get('siblings',[]):
            siblings[a].append(b)
            siblings[b].append(a)
        levels={root:0}
        queue=[root]
        for i in queue:
            for edges,step in [(up,-1),(down,1),(partners,0),(siblings,0)]:
                for j in edges[i]:
                    if j not in levels:
                        levels[j]=levels[i]+step
                        queue.append(j)
        ancestors=closure([root],up)
        children=closure([root],down)
        blood=closure(ancestors,{key:down[key]+siblings[key] for key in self.people})
        visible=[set(self.people),blood.union(*(partners[i] for i in blood)),blood,
                 ancestors|children,ancestors,children][self.mode.currentIndex()]
        rows=defaultdict(list)
        for i in self.people:
            level=levels.get(i,0)
            if i in visible and (self.depth.currentIndex()==0 or abs(level)<self.depth.currentIndex()):
                rows[level].append(i)
        column_step=Card.box.width()+90
        portrait_overhang=-Card.avatar.top()+4
        row_step=Card.box.height()+portrait_overhang+240
        pos={}
        ordered_rows=[]
        family_rows=[]
        shown={key for row in rows.values() for key in row}
        links=defaultdict(list)
        # Keep explicit couples together before placing other co-parents.
        for a,b in self.data['pairs']:
            links[levels.get(a,0)].append((a,b))
        for child in self.people:
            if child in shown and len(up[child])==2:
                a,b=up[child]
                links[levels.get(a,0)].append((a,b))
        for level,row in sorted(rows.items()):
            def center(i):
                xs=[pos[a][0] for a in up[i] if a in pos]
                return sum(xs)/len(xs) if xs else 0
            rank={key:n for n,key in enumerate(sorted(row,key=center))}
            chains={key:[key] for key in row}
            for a,b in links[level]:
                if a not in chains or b not in chains:
                    continue
                left,right=chains[a],chains[b]
                if left is right or a not in (left[0],left[-1]) or b not in (right[0],right[-1]):
                    continue
                if len(left)>1:
                    swap=left[0]==a
                elif len(right)>1:
                    swap=right[-1]==b
                else:
                    swap=rank[a]>rank[b]
                if swap:
                    a,b,left,right=b,a,right,left
                if left[-1]!=a:
                    left.reverse()
                if right[0]!=b:
                    right.reverse()
                merged=left+right
                for key in merged:
                    chains[key]=merged
            # Keep additional co-parents beside the couple, even when both
            # immediate neighbours of the shared parent are already occupied.
            for a,b in links[level]:
                if a not in chains or b not in chains or chains[a] is chains[b]:
                    continue
                if len(chains[a])<len(chains[b]):
                    a,b=b,a
                family,extra=chains[a],chains[b]
                index=family.index(a)
                partner_left=any(key in partners[a] for key in family[:index])
                if partner_left or index>(len(family)-1)/2:
                    merged=family+extra
                else:
                    merged=extra+family
                for key in merged:
                    chains[key]=merged
            # Attach siblings to the nearest free end of the family block.
            sibling_links={key:list(siblings[key]) for key in row}
            previous_child={}
            for key in rank:
                parent_set=tuple(sorted(parent for parent in up[key] if parent in shown))
                if parent_set:
                    if parent_set in previous_child:
                        sibling_links[previous_child[parent_set]].append(key)
                    previous_child[parent_set]=key
            for a in row:
                for b in sibling_links[a]:
                    if b not in chains or chains[a] is chains[b]:
                        continue
                    left,right=chains[a],chains[b]
                    if left.index(a)<len(left)//2:
                        left.reverse()
                    if right.index(b)>len(right)//2:
                        right.reverse()
                    merged=left+right
                    for key in merged:
                        chains[key]=merged
            ordered=[]
            families_in_row=[]
            for key in rank:
                if key in chains:
                    families_in_row.append(chains[key])
                    for member in chains[key]:
                        ordered.append(member)
                        del chains[member]
            family_rows.append(families_in_row)
            ordered_rows.append(ordered)
            for n,i in enumerate(ordered):
                pos[i]=((n-(len(row)-1)/2)*column_step,level*row_step)
        self.children=down
        def connection(points,color,edge=None,style=Qt.SolidLine,overlay_only=False):
            path=QPainterPath(QPointF(*points[0]))
            for point in points[1:]:
                path.lineTo(*point)
            if not overlay_only:
                pen=QPen(QColor(color),3,style,Qt.RoundCap,Qt.RoundJoin)
                item=self.scene.addPath(path,pen)
                item.setZValue(-2)
            if edge:
                overlay=FamilyPath(path,color,style)
                self.scene.addItem(overlay)
                self.paths[edge]=overlay

        # A couple and all their children share a single branch.
        branches=defaultdict(list)
        couples={}
        for a,b in self.data['pairs']:
            if a in pos and b in pos:
                key=tuple(sorted((a,b)))
                couples[key]=(a,b)
                branches[key]=[]
        for child in pos:
            key=tuple(sorted(a for a in up[child] if a in pos))
            if key:
                branches[key].append(child)
        # Align the outermost siblings with the midpoint of their parents.
        # Alternate family alignment and row spacing for shared ancestors.
        xs={i:x for i,(x,y) in pos.items()}
        groups=[(parents,kids) for parents,kids in branches.items() if kids]
        # Distribute cards evenly between parents when a branch spans a row.
        spans=[]
        for parents,kids in groups:
            if len(parents)!=2:
                continue
            a,b=parents
            if pos[a][1]!=pos[b][1]:
                continue
            row=rows[levels.get(a,0)]
            ordered=sorted(row,key=xs.get)
            left,right=sorted((ordered.index(a),ordered.index(b)))
            if right-left>1:
                spans.append(ordered[left:right+1])
        minimum_x={key:n*column_step for row in ordered_rows for n,key in enumerate(row)}
        # Two independent ancestor trees need enough space above their children.
        layout_rows=[]
        for families in family_rows:
            units=[]
            for family in families:
                start=0
                has_ancestors=False
                for n,key in enumerate(family):
                    anchored=any(parent in shown for parent in up[key])
                    if anchored and has_ancestors and not set(up[key]).intersection(up[family[n-1]]):
                        units.append(family[start:n])
                        start=n
                    has_ancestors=has_ancestors or anchored
                units.append(family[start:])
            layout_rows.append(units)
        for iteration in range(100):
            error=0
            for parents,kids in groups:
                target=sum(xs[i] for i in parents)/len(parents)
                left=min(kids,key=xs.get)
                right=max(kids,key=xs.get)
                delta=target-(xs[left]+xs[right])/2
                error=max(error,abs(delta))
                for i in kids:
                    xs[i]+=delta/2
                for i in parents:
                    xs[i]-=delta/2
            for span in spans:
                start=xs[span[0]]
                step=(xs[span[-1]]-start)/(len(span)-1)
                for n,key in enumerate(span[1:-1],1):
                    delta=start+n*step-xs[key]
                    error=max(error,abs(delta))
                    xs[key]+=delta/2
            for row,families in zip(ordered_rows,layout_rows):
                # Translate whole families together so distant descendants
                # cannot pull a couple apart.

                blocks=[]
                for family in families:
                    offset=sum(xs[i]-minimum_x[i] for i in family)/len(family)
                    blocks.append((offset,len(family)))
                    while len(blocks)>1 and blocks[-2][0]>blocks[-1][0]:
                        b,m=blocks.pop()
                        a,k=blocks.pop()
                        blocks.append(((a*k+b*m)/(k+m),k+m))
                n=0
                for offset,count in blocks:
                    for _ in range(count):
                        xs[row[n]]=offset+minimum_x[row[n]]
                        n+=1
                # Limit extra space for independent ancestor trees while
                # preserving the row centre and the minimum card spacing.
                compact=[xs[row[0]]]
                for left,right in zip(row,row[1:]):
                    gap=xs[right]-xs[left]
                    limit=2*column_step if right in partners[left] else 3*column_step
                    compact.append(compact[-1]+min(gap,limit))
                shift=(sum(xs[key] for key in row)-sum(compact))/len(row)
                for key,x in zip(row,compact):
                    xs[key]=x+shift
            if error<0.01:
                break
        # Order siblings and couples as whole blocks, from older rows down,
        # so each row uses the final positions of its visible parents.
        for index,blocks in enumerate(family_rows):
            row=ordered_rows[index]
            members=set(row)
            incoming=[]
            for parents,kids in groups:
                if members.issuperset(kids) and not members.intersection(parents):
                    origin=sum(xs[key] for key in parents)/len(parents)
                    level=tuple(sorted({pos[key][1] for key in parents}))
                    incoming.append((origin,level,kids))
            # Keep co-parents compact, even when their own ancestors are far apart.
            parent_pairs=[pair for pair,kids in groups if len(pair)==2 and members.issuperset(pair)]
            if blocks and (incoming or parent_pairs):
                start=min(xs[key] for key in row)
                gaps=[xs[right[0]]-xs[left[-1]] for left,right in zip(blocks,blocks[1:])]
                for block in blocks:
                    indices={key:n for n,key in enumerate(block)}
                    pairs=[pair for pair in parent_pairs if all(k in indices for k in pair)]
                    if not pairs:
                        continue
                    partners_here=[pair for pair in couples if all(k in indices for k in pair)]

                    def separation(order):
                        rank={key:n for n,key in enumerate(order)}
                        return (sum(abs(rank[a]-rank[b]) for a,b in pairs),
                                sum(abs(rank[a]-rank[b]) for a,b in partners_here))

                    best_gap=separation(block)
                    for key in dict.fromkeys(k for pair in pairs for k in pair):
                        rest=[k for k in block if k!=key]
                        for slot in range(len(block)):
                            trial=rest[:slot]+[key]+rest[slot:]
                            gap_score=separation(trial)
                            if gap_score<best_gap:
                                block[:]=trial
                                best_gap=gap_score
                offsets={}
                for block in blocks:
                    relative=[n*column_step for n in range(len(block))]
                    if len(block)==2 and block[1] in partners[block[0]]:
                        relative[1]=max(column_step,min(2*column_step,abs(xs[block[1]]-xs[block[0]])))
                    offsets[tuple(block)]=relative
                    offsets[tuple(reversed(block))]=relative

                def place(order):
                    positions={}
                    cursor=start
                    for block,gap in zip(order,gaps+[0]):
                        relative=offsets[tuple(block)]
                        positions.update((key,cursor+x) for key,x in zip(block,relative))
                        cursor+=max(relative)+gap
                    return positions

                def score(order):
                    positions=place(order)
                    connections=[]
                    distance=0
                    for origin,level,kids in incoming:
                        columns=[positions[key] for key in kids]
                        center=(min(columns)+max(columns))/2
                        connections.append((origin,level,columns))
                        distance+=(origin-center)**2
                    crossings=0
                    for n,(origin,level,columns) in enumerate(connections):
                        for other,other_level,other_columns in connections[:n]:
                            if level!=other_level or origin==other:
                                continue
                            crossings+=sum((origin-other)*(x-y)<0
                                           for x in columns for y in other_columns)
                    return round(distance,3),crossings

                parent_targets=defaultdict(list)
                for origin,_,kids in incoming:
                    for key in kids:
                        parent_targets[key].append(origin)

                def desired_center(block):
                    points=[origin for key in block for origin in parent_targets[key]]
                    return (sum(points)/len(points) if points
                            else (xs[block[0]]+xs[block[-1]])/2)

                ordered=sorted(blocks,key=desired_center)
                best=min((list(blocks),ordered),key=score)
                best_score=score(best)
                # Compare neighbouring exchanges in both directions. Each
                # accepted exchange strictly improves the layout score.
                for slots in (range(len(best)-1),range(len(best)-2,-1,-1)):
                    for slot in slots:
                        candidate=best[:]
                        candidate[slot:slot+2]=reversed(candidate[slot:slot+2])
                        candidate_score=score(candidate)
                        if candidate_score<best_score:
                            best,best_score=candidate,candidate_score
                for slot,block in enumerate(best):
                    if len(block)<2:
                        continue
                    candidate=best[:]
                    candidate[slot]=block[::-1]
                    candidate_score=score(candidate)
                    if candidate_score<best_score:
                        best,best_score=candidate,candidate_score
                blocks[:]=best
                xs.update(place(blocks))
                row=[key for block in blocks for key in block]
                ordered_rows[index]=row
            members=set(row)
            targets=[]
            for parents,kids in groups:
                if not members.issuperset(kids) or members.intersection(parents):
                    continue
                parent_mid=sum(xs[p] for p in parents)/len(parents)
                child_mid=(min(xs[k] for k in kids)+max(xs[k] for k in kids))/2
                targets.append((parent_mid-child_mid,parents in couples,parents))
            if not targets:
                continue

            def bend_cost(shift):
                cost=0
                directions=set()
                bent=defaultdict(set)
                for target,paired,parents in targets:
                    delta=shift-target
                    distance=abs(delta)
                    cost+=distance
                    if distance>=40:
                        cost+=column_step*(1.5 if paired else 0.6)
                        directions.add(delta>0)
                        for parent in parents:
                            bent[parent].add(delta>0)
                # Avoid branches from one person fanning out in opposite directions.
                cost+=sum(2*column_step for sides in bent.values() if len(sides)>1)
                if len(directions)>1:
                    cost+=column_step*0.8
                return cost,abs(shift)

            shifts=[0]+[target for target,_,_ in targets]
            shift=min(shifts,key=bend_cost)
            for key in row:
                xs[key]+=shift

            # Give each child group its own target. Blocks without visible
            # parents yield space while keeping their internal spacing.
            family_of={key:index for index,block in enumerate(blocks) for key in block}
            desired=defaultdict(list)
            for target,_,parents in targets:
                kids=branches[parents]
                index=family_of[kids[0]]
                if all(family_of[key]==index for key in kids):
                    desired[index].append(target-shift)
            packed=[]
            minimum=0
            minima=[]
            for index,block in enumerate(blocks):
                minima.append(minimum)
                offsets=desired[index]
                weight=len(offsets) or 0.05
                adjustment=sum(offsets)/len(offsets) if offsets else 0
                offset=xs[block[0]]-minimum+adjustment
                packed.append((offset,weight,1))
                while len(packed)>1 and packed[-2][0]>packed[-1][0]:
                    right,rw,rc=packed.pop()
                    left,lw,lc=packed.pop()
                    packed.append(((left*lw+right*rw)/(lw+rw),lw+rw,lc+rc))
                minimum+=xs[block[-1]]-xs[block[0]]+column_step

            shifts_by_family=[]
            for offset,_,count in packed:
                for _ in range(count):
                    index=len(shifts_by_family)
                    shifts_by_family.append(minima[index]+offset-xs[blocks[index][0]])
            before=sum((target-shift)**2 for target,_,_ in targets)
            after=0
            for target,_,parents in targets:
                kids=branches[parents]
                old_center=(min(xs[key] for key in kids)+max(xs[key] for key in kids))/2
                moved=[xs[key]+shifts_by_family[family_of[key]] for key in kids]
                new_center=(min(moved)+max(moved))/2
                after+=(target-shift-(new_center-old_center))**2
            if after+0.01<before:
                for block,offset in zip(blocks,shifts_by_family):
                    for key in block:
                        xs[key]+=offset
        pos={i:(xs[i],y) for i,(_,y) in pos.items()}
        anchor=Card.box.center().y()
        row_index={key:n for row in ordered_rows for n,key in enumerate(row)}

        # Give each family its own exit on a shared parent's card.
        ports=defaultdict(list)
        parent_tracks=defaultdict(list)
        tracks_by_pair={}
        families=[]
        child_branches=defaultdict(int)
        for parents,kids in groups:
            for parent in parents:
                child_branches[parent]+=1
        for pair in branches:
            indices=[row_index[k] for k in pair]
            shared=branches[pair] and any(child_branches[key]>1 for key in pair)
            if pair in couples and max(indices)-min(indices)==1 and not shared:
                continue
            for key in pair:
                ports[key].append(pair)
            if len(pair)>1:
                families.append(pair)

        offsets={}
        for key,pairs in ports.items():
            pairs.sort(key=lambda pair:sum(xs[k] for k in pair)/len(pair))
            spacing=min(10,120/max(1,len(pairs)-1))
            for n,pair in enumerate(pairs):
                offsets[key,pair]=(n-(len(pairs)-1)/2)*spacing

        # Only the actual horizontal segments compete for a lane.
        segments=[]
        for pair in families:
            exits=[xs[k]+offsets[k,pair] for k in pair]
            segments.append((min(exits),max(exits),pair))
        for left,right,pair in sorted(segments,key=lambda segment:segment[1]-segment[0]):
            bottom=max(pos[k][1] for k in pair)+Card.box.height()
            tracks=parent_tracks[bottom]
            for track,intervals in enumerate(tracks):
                if all(right<x or left>u for x,u in intervals):
                    break
            else:
                track=len(tracks)
                tracks.append([])
            tracks[track].append((left,right))
            tracks_by_pair[pair]=track

        def junction(members):
            starts=[(xs[key]+offsets.get((key,members),0),pos[key][1]+anchor) for key in members]
            joint_x=sum(x for x,y in starts)/len(starts)
            joint_y=max(y for x,y in starts)
            if members in tracks_by_pair:
                bottom=joint_y-anchor+Card.box.height()
                step=min(10,60/len(parent_tracks[bottom]))
                joint_y=bottom+54+step*tracks_by_pair[members]
            return starts,joint_x,joint_y

        # Prefer distinct colours for branches meeting at the same card.
        palette=('#398bd1','#d98339','#28a38e','#a279d5','#d66487','#839e38','#5182ac','#bf659e')
        used=defaultdict(set)
        def pick_color(members,index):
            taken=set().union(*(used[key] for key in members))
            for offset in range(len(palette)):
                color=palette[(index+offset)%len(palette)]
                if color not in taken:
                    break
            else:
                color=QColor.fromHsv((index*137)%360,160,197).name()
            for key in members:
                used[key].add(color)
            return color

        branch_colors={}
        for index,pair in enumerate(sorted(branches)):
            branch_colors[pair]=pick_color((*pair,*branches[pair]),index)

        for pair,(a,b) in couples.items():
            ((x,y),(u,v)),_,joint_y=junction(pair)
            connection([(x,y),(x,joint_y),(u,joint_y),(u,v)],branch_colors[pair],(a,b))
        # Reserve separate horizontal lanes only where family spans overlap.
        lanes=defaultdict(list)
        branch_lanes={}
        def lane_order(group):
            parents,kids=group
            _,midpoint,_=junction(parents)
            target=(min(xs[k] for k in kids)+max(xs[k] for k in kids))/2
            return -midpoint if target>midpoint else midpoint

        for parents,kids in sorted(groups,key=lane_order):
            _,midpoint,_=junction(parents)
            bottom=max(pos[parent][1] for parent in parents)+Card.box.height()
            points=[midpoint]+[pos[child][0] for child in kids]
            left,right=min(points),max(points)
            tracks=lanes[bottom]
            for track,intervals in enumerate(tracks):
                if all(right+10<x or left>u+10 for x,u in intervals):
                    break
            else:
                track=len(tracks)
                tracks.append([])
            tracks[track].append((left,right))
            branch_lanes[parents]=(bottom,track)

        for parents,kids in groups:
            starts,joint_x,joint_y=junction(parents)
            if len(starts)>1 and parents not in couples:
                for x,y in starts:
                    connection([(x,y),(x,joint_y),(joint_x,joint_y)],branch_colors[parents])
            bottom,track=branch_lanes[parents]
            top=min(pos[child][1] for child in kids)-portrait_overhang
            # Keep parallel runs close together just above the child portraits.
            lane_count=len(lanes[bottom])
            spacing=min(10,64/max(1,lane_count-1))
            rail=top-46-spacing*(lane_count-1-track)
            # Keep the reserved parent exit and absorb small offsets inside
            # the child card. Draw the aligned stem in one pass at every zoom.
            aligned=next((key for key in kids if abs(xs[key]-joint_x)<40),None)
            ends={key:joint_x if key==aligned else xs[key] for key in kids}
            color=branch_colors[parents]
            stem_end=pos[aligned][1] if aligned is not None else rail
            connection([(joint_x,joint_y),(joint_x,stem_end)],color)
            columns=[joint_x,*ends.values()]
            if min(columns)<max(columns):
                connection([(min(columns),rail),(max(columns),rail)],color)
            for child,x in ends.items():
                y=pos[child][1]
                tail=[(joint_x,joint_y)]
                if child!=aligned:
                    tail.extend([(joint_x,rail),(x,rail)])
                    connection([(x,rail),(x,y)],color)
                tail.append((x,y))
                for parent,(u,v) in zip(parents,starts):
                    connection([(u,v),(u,joint_y)]+tail,color,(parent,child),overlay_only=True)
        # Shared visible parents already connect siblings via their family branch.
        sibling_graph=defaultdict(list)
        sibling_edges=defaultdict(list)
        sibling_groups=[]
        for a,b in self.data.get('siblings',[]):
            if a not in pos or b not in pos or (set(up[a]) & set(up[b]) & shown):
                continue
            if pos[a][1]!=pos[b][1]:
                sibling_groups.append(([a,b],[(a,b)]))
                continue
            sibling_graph[a].append(b)
            sibling_graph[b].append(a)
            sibling_edges[a].append((a,b))

        # Draw one rail per group, retaining individual paths for selection.
        visited=set()
        for key in sibling_graph:
            if key in visited:
                continue
            members=sorted(closure([key],sibling_graph),key=xs.get)
            visited.update(members)
            edges=[edge for member in members for edge in sibling_edges[member]]
            sibling_groups.append((members,edges))

        sibling_lanes=defaultdict(list)
        for members,edges in sibling_groups:
            color=pick_color(members,len(used))
            level=min(pos[key][1] for key in members)
            left=min(xs[key] for key in members)
            right=max(xs[key] for key in members)
            if len(members)==2:
                a,b=edges[0]
                if pos[a][1]==pos[b][1] and abs(row_index[a]-row_index[b])==1:
                    connection([(xs[a],level+anchor),(xs[b],level+anchor)],color,(a,b))
                    continue
            tracks=sibling_lanes[level]
            for lane,segments in enumerate(tracks):
                if all(right<lo or left>hi for lo,hi in segments):
                    break
            else:
                lane=len(tracks)
                tracks.append([])
            tracks[lane].append((left,right))
            rail=level-portrait_overhang-18-12*lane
            connection([(left,rail),(right,rail)],color)
            for key in members:
                connection([pos[key],(xs[key],rail)],color)
            for a,b in edges:
                connection([pos[a],(xs[a],rail),(xs[b],rail),pos[b]],
                           color,(a,b),overlay_only=True)
        for i,(x,y) in pos.items():
            card=Card(self,i)
            self.cards[i]=card
            card.setPos(x,y)
            self.scene.addItem(card)
        self.pos=pos
        self.select_card(self.selected,preserve=True)
        self.count.setText(f'Персоны   {len(pos)} из {len(self.people)}')
        self.bounds=self.scene.itemsBoundingRect().adjusted(-40,-28,40,28)
        self.scene.setSceneRect(self.bounds.adjusted(-3000,-3000,3000,3000))
        self.fit()

    def fit(self):
        self.view.resetTransform()
        k=min(1,self.view.viewport().width()/self.bounds.width(),self.view.viewport().height()/self.bounds.height())
        self.view.scale(k,k)
        self.view.auto_fit=True
        self.view.zoom_changed()
        self.view.centerOn(self.bounds.center())

    def edit_links(self,key,parent=None):
        person=self.people[key]
        partners={b if a==key else a for a,b in self.data['pairs'] if key in (a,b)}
        children={i for i,data in self.people.items() if key in data['parents']}
        dialog=RowsDialog(parent or self,'Редактировать связи · '+person['name'],610)
        dialog.resize(610,470)
        head=dialog.findChild(QFrame,'head').layout()
        heading=dialog.findChild(QLabel,'heading')
        heading.setText('Редактирование связей')
        head.removeWidget(heading)
        caption=QVBoxLayout()
        caption.setSpacing(2)
        caption.addWidget(heading)
        def label(text,style):
            widget=QLabel(text)
            widget.setTextFormat(Qt.PlainText)
            widget.setObjectName(style)
            widget.setStyleSheet(row_style)
            return widget
        head.insertLayout(0,caption,1)
        dialog.body.setContentsMargins(18,10,18,10)
        border,surface,accent,muted=(
            ('#59435e','#41244b','#e2a8ff','#c6b6d1') if self.dark_mode else
            ('#ddd5e6','#f2e8fc','#7240a0','#695d77'))
        row_style=f"""
            QFrame#relationshipCard {{border:1px solid {border};border-radius:8px}}
            QFrame#relationshipCard:hover {{background:{surface};border-color:{accent}}}
            QFrame#relationshipCard QLabel {{background:transparent;border:none}}
            QLabel#linkSubtitle {{color:{muted};font-size:13px}}
            QLabel#linkName {{font-weight:bold}}
            QFrame#relationshipCard QLabel#initials {{background:{surface};color:{accent};
                border-radius:6px;font-weight:bold}}
            QPushButton#relationshipMenu {{background:transparent;border:none;padding:0;
                min-height:32px;font-size:20px}}
            QPushButton#relationshipMenu:hover {{color:{accent}}}
            QPushButton#relationshipMenu::menu-indicator {{image:none;width:0}}
        """
        caption.addWidget(label(person['name'],'linkSubtitle'))
        role_names=(('Отец','Мать','Родитель'),('Сын','Дочь','Ребёнок'),
                    ('Супруг','Супруга','Партнёр'),('Брат','Сестра','Брат/сестра'),
                    ('Друг','Подруга','Друг'))
        titles=('Родители','Дети','Партнёры','Братья и сёстры','Друзья')
        roles=('Родитель','Ребёнок','Партнёр','Брат/сестра','Друг')
        groups=[list(person['parents']),list(children),list(partners)]
        for field in ('siblings','friends'):
            groups.append(list(dict.fromkeys(b if a==key else a
                                             for a,b in self.data.get(field,[]) if key in (a,b))))
        scroll=QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        dialog.body.addWidget(scroll)

        def choose_link(other=None,group=None):
            editor=RowsDialog(dialog,'Новая связь' if other is None else 'Изменить тип связи',440)
            people=QComboBox()
            if other is None:
                for candidate,data in self.people.items():
                    if candidate!=key:
                        people.addItem(data['name'],candidate)
                editor.body.addWidget(QLabel('Персона'))
                editor.body.addWidget(people)
            else:
                editor.body.addWidget(QLabel(self.people[other]['name']))
            relation=QComboBox()
            relation.addItems(roles)
            relation.setCurrentIndex(group if group is not None else 0)
            editor.body.addWidget(QLabel('Тип связи'))
            editor.body.addWidget(relation)
            editor.action('Отмена',editor.reject)
            editor.action('Готово',editor.accept,'main')
            if editor.exec_():
                candidate=people.currentData() if other is None else other
                target=relation.currentIndex()
                if candidate is not None:
                    if group is not None:
                        groups[group].remove(candidate)
                    if candidate not in groups[target]:
                        groups[target].append(candidate)
                    refresh()
            editor.deleteLater()

        def remove_link(other,group):
            groups[group].remove(other)
            refresh()

        def refresh():
            previous=scroll.takeWidget()
            if previous is not None:
                previous.deleteLater()
            content=QWidget()
            layout=QVBoxLayout(content)
            layout.setContentsMargins(0,0,0,0)
            layout.setSpacing(7)
            if not any(groups):
                layout.addWidget(label('Нет связей','linkSubtitle'))
            for group,title in enumerate(titles):
                if not groups[group]:
                    continue
                layout.addWidget(label(title,'linkSubtitle'))
                for other in groups[group]:
                    card=QFrame()
                    card.setObjectName('relationshipCard')
                    card.setStyleSheet(row_style)
                    card.setAttribute(Qt.WA_StyledBackground)
                    row=QHBoxLayout(card)
                    row.setContentsMargins(10,7,8,7)
                    row.setSpacing(10)
                    data=self.people[other]
                    initials=''.join(word[0] for word in data['name'].split()[:2]).upper()
                    avatar=label(initials,'initials')
                    avatar.setFixedSize(38,38)
                    avatar.setAlignment(Qt.AlignCenter)
                    row.addWidget(avatar)
                    details=QVBoxLayout()
                    details.setSpacing(1)
                    name=label(data['name'],'linkName')
                    name.setWordWrap(True)
                    details.addWidget(name)
                    details.addWidget(label(role_names[group][data.get('sex',2)],'linkSubtitle'))
                    row.addLayout(details,1)
                    more=QPushButton('⋯')
                    more.setObjectName('relationshipMenu')
                    more.setStyleSheet(row_style)
                    more.setFixedSize(34,32)
                    more.setCursor(Qt.PointingHandCursor)
                    more.setAccessibleName(tr('Действия · '+self.people[other]['name']))
                    menu=QMenu(more)
                    menu.addAction('Изменить тип связи',
                                   lambda checked=False,o=other,g=group:choose_link(o,g))
                    menu.addAction('Удалить связь',
                                   lambda checked=False,o=other,g=group:remove_link(o,g))
                    more.setMenu(menu)
                    row.addWidget(more)
                    layout.addWidget(card)
            layout.addStretch()
            scroll.setWidget(content)

        refresh()

        def save_links():
            new_parents,new_children,new_partners,new_siblings,new_friends=groups
            parent_map=defaultdict(list,{i:list(data['parents']) for i,data in self.people.items()})
            parent_map[key]=new_parents
            for i,parents in parent_map.items():
                if i==key:
                    continue
                if i in new_children and key not in parents:
                    parents.append(key)
                elif i not in new_children and key in parents:
                    parents.remove(key)
            if any(len(parents)>2 for parents in parent_map.values()):
                message(dialog,'Проверьте связи','У персоны может быть не больше двух родителей.')
                return
            if any(i in closure(parent_map[i],parent_map) for i in [key,*new_children]):
                message(dialog,'Проверьте связи','Эти связи образуют цикл в родословной.')
                return
            pairs=[pair for pair in self.data['pairs'] if key not in pair]
            pairs.extend([key,partner] for partner in new_partners)
            self.before()
            for i,parents in parent_map.items():
                self.people[i]['parents']=parents
            self.data['pairs']=pairs
            for field,contacts in [('siblings',new_siblings),('friends',new_friends)]:
                links=[pair for pair in self.data.get(field,[]) if key not in pair]
                links.extend([key,contact] for contact in contacts)
                if links:
                    self.data[field]=links
                else:
                    self.data.pop(field,None)
            self.save()
            dialog.accept()

        add=QPushButton('＋ Новая связь')
        add.clicked.connect(lambda:choose_link())
        head.addWidget(add)
        add.setEnabled(len(self.people)>1)
        dialog.action('Отмена',dialog.reject)
        dialog.action('Сохранить',save_links,'main')
        accepted=dialog.exec_()
        dialog.deleteLater()
        return accepted

    def actions(self,i,pos):
        m=popup(self)
        m.addAction('Карточка • '+self.people[i]['name'],lambda:self.edit(i))
        m.addAction('＋ Добавить родственника',lambda:self.add(i))
        m.addAction('Редактировать связи',lambda:self.edit_links(i))
        label='Снять отметку «Догадка»' if self.people[i].get('conjecture') else 'Пометить как догадку'
        m.addAction(label,lambda:self.toggle_conjecture(i))
        m.addSeparator()
        add_delete_action(m,lambda:self.remove(i),enabled=i!=self.data['root'])
        m.exec_(pos)

    def toggle_conjecture(self,i):
        self.before()
        person=self.people[i]
        if person.get('conjecture'):
            person.pop('conjecture')
        else:
            person['conjecture']=True
        self.save(redraw=False)
        if i in self.cards:
            self.cards[i].update()

    def remove(self,i):
        if not message(self,'Удалить персону?',f"Карточка «{self.people[i]['name']}» и её связи будут удалены.",'Удалить'): return
        self.before()
        del self.people[i]
        for d in self.people.values():
            if i in d['parents']: d['parents'].remove(i)
        for field in ('pairs','siblings','friends'):
            if field in self.data:
                self.data[field]=[pair for pair in self.data[field] if i not in pair]
        self.save()

    def form(self,data,options=None):
        dialog=PersonDialog(self,data,options)
        dialog.person_key=next((k for k,v in self.people.items() if v is data),None)
        if dialog.exec_():
            return dialog.data

    def edit(self,i):
        d=self.form(self.people[i])
        if d:
            self.before()
            self.people[i]=d
            self.save()

    def add(self,i,role=None):
        parents=self.people[i]['parents']
        choices=['Сын','Дочь','Партнёр','Партнёрша','Брат','Сестра','Друг']
        if len(parents)<2:
            choices+=[s for n,s in enumerate(['Отец','Мать']) if all(self.people[a]['sex']!=n for a in parents)]
        if role is None:
            if getattr(self,'dialog_overlay',None) is None:
                self.dialog_overlay=Orbit(self,self.cards.get(i) or Card(self,i),choices)
            return
        choices.remove(role)
        choices.insert(0,role)
        if role in ('Отец','Мать'):
            eligible=self.eligible_siblings(i,role)
            if eligible:
                self.choose_siblings(i,role,eligible,set(),
                                     lambda selected:self.create_relative(i,choices,None,selected))
                return
        if role in ('Сын','Дочь'):
            candidates=[b if a==i else a for a,b in self.data['pairs'] if i in (a,b)]
            for person in self.people.values():
                if i in person['parents']:
                    candidates.extend(key for key in person['parents'] if key!=i)
            candidates=list(dict.fromkeys(candidates))
            if len(candidates)>1:
                self.choose_second_parent(i,choices,candidates)
                return
        else:
            candidates=[]
        self.create_relative(i,choices,candidates[0] if candidates else None)

    def eligible_siblings(self,i,role):
        sex=0 if role=='Отец' else 1
        parents=set(self.people[i]['parents'])
        related={b if a==i else a for a,b in self.data.get('siblings',[]) if i in (a,b)}
        eligible=[]
        for key,person in self.people.items():
            existing=person['parents']
            if key==i or (key not in related and not parents.intersection(existing)):
                continue
            if len(existing)<2 and all(self.people[p]['sex']!=sex for p in existing):
                eligible.append(key)
        return eligible

    def choose_siblings(self,i,role,candidates,selected,complete,page=0):
        keys=candidates[page:page+4]
        marks={n:key in selected for n,key in enumerate(keys)}
        labels=[self.people[key]['name'] for key in keys]
        labels.append('Готово')
        if len(candidates)>4:
            labels.append('Другие варианты →')

        def select(index):
            for n,key in enumerate(keys):
                if marks[n]:
                    selected.add(key)
                else:
                    selected.discard(key)
            if index==len(keys)+1:
                next_page=page+4 if page+4<len(candidates) else 0
                self.choose_siblings(i,role,candidates,selected,complete,next_page)
                return
            complete(selected)

        title='Кому ещё добавить отца?' if role=='Отец' else 'Кому ещё добавить мать?'
        self.dialog_overlay=Orbit(self,self.cards.get(i) or Card(self,i),labels,
                                  parent_selected=select,title=title,marks=marks)

    def choose_second_parent(self,i,choices,candidates,page=0):
        keys=candidates[page:page+5]
        labels=[self.people[key]['name'] for key in keys]
        labels.append('Не указан')
        if len(candidates)>5:
            labels.append('Другие варианты →')

        def select(index):
            if index>len(keys):
                next_page=page+5 if page+5<len(candidates) else 0
                self.choose_second_parent(i,choices,candidates,next_page)
                return
            self.create_relative(i,choices,keys[index] if index<len(keys) else None)

        self.dialog_overlay=Orbit(self,self.cards.get(i) or Card(self,i),labels,parent_selected=select)

    def create_relative(self,i,choices,second,shared_with=()):
        relation=(self.people[i]['name'],choices)
        d=self.form({},relation)
        if not d: return
        role=d.pop('_role')
        if role in ('Отец','Мать') and role!=choices[0]:
            eligible=self.eligible_siblings(i,role)
            if eligible:
                self.choose_siblings(i,role,eligible,set(),
                                     lambda selected:self.commit_relative(i,d,role,second,selected))
                return
            shared_with=()
        self.commit_relative(i,d,role,second,shared_with)

    def commit_relative(self,i,d,role,second,shared_with):
        transform=self.view.transform()
        auto_fit=self.view.auto_fit
        camera_center=self.view.mapToScene(self.view.viewport().rect().center())
        previous_anchor=self.pos.get(i)
        parents=self.people[i]['parents']
        child=role in ('Сын','Дочь')
        self.before()
        key=str(len(self.people)+1)
        while key in self.people:
            key=str(int(key)+1)
        self.people[key]=d
        if child:
            d['parents']=[i] if second is None else [i,second]
        elif role in ('Брат','Сестра'):
            d['parents']=parents.copy()
            self.data.setdefault('siblings',[]).append([i,key])
        elif role=='Друг':
            self.data.setdefault('friends',[]).append([i,key])
        elif role in ('Мать','Отец'):
            parents.append(key)
            for sibling in shared_with:
                self.people[sibling]['parents'].append(key)
        else: self.data['pairs'].append([i,key])
        self.mode.setCurrentIndex(0)
        self.depth.setCurrentIndex(0)
        self.save()
        if previous_anchor is not None and i in self.pos:
            camera_center+=QPointF(*self.pos[i])-QPointF(*previous_anchor)
        self.view.setTransform(transform)
        self.view.auto_fit=auto_fit
        self.view.zoom_changed()
        if self.focus_new_relative and key in self.cards:
            self.select_card(key)
            self.view.auto_fit=False
            camera_center=self.cards[key].sceneBoundingRect().center()
        self.view.centerOn(camera_center)

    def search(self,photos=False):
        dialog=Directory(self,photos)
        result=dialog.exec_()
        i=dialog.selected_key()
        dialog.deleteLater()
        if not result or i is None: return
        if result==2: self.edit(i)
        else:
            self.mode.setCurrentIndex(0)
            self.depth.setCurrentIndex(0)
            self.view.resetTransform()
            self.view.auto_fit=False
            self.view.zoom_changed()
            self.view.centerOn(QPointF(*self.pos[i])+QPointF(0,70))
            self.select_card(i)

    def import_json(self,parent,*,markdown=False,txt=False):
        filters='Текст (*.txt)' if txt else 'Markdown (*.md *.markdown)' if markdown else 'JSON (*.json)'
        source,_=choose_file(parent,'Импорт семьи','',filters)
        if not source:
            return False
        try:
            reader=load_family_txt if txt else load_family_markdown if markdown else load_family
            data=reader(Path(source))
            target=family_path(self.folder,data['title'])
            save_family(target,data)
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as err:
            message(parent,'Ошибка импорта',str(err))
            return False
        self.load(target)
        message(parent,'Семья импортирована',self.data['title'])
        return True

    def export_json(self,parent,*,markdown=False,txt=False):
        filters='Текст (*.txt)' if txt else 'Markdown (*.md)' if markdown else 'JSON (*.json)'
        path,_=choose_file(parent,'Экспорт семьи',self.data['title'],filters,save=True)
        if not path:
            return
        suffix='.txt' if txt else '.md' if markdown else '.json'
        if not path.lower().endswith(suffix):
            path+=suffix
        try:
            if txt:
                write_family_txt(Path(path),self.data)
            elif markdown:
                write_family_markdown(Path(path),self.data)
            else:
                self.write_json_export(path)
        except OSError as err:
            message(parent,'Ошибка экспорта',str(err))
            return
        message(parent,'Семья экспортирована',Path(path).name)

    def write_json_export(self,path):
        Path(path).write_text(format_family_json(family_document(self.data)),encoding='utf-8')

    def export(self,parent=None,*,image_only=False):
        filters='PDF (*.pdf);;PNG (*.png)'
        if not image_only:
            filters+=';;JSON (*.json)'
        path,fmt=choose_file(parent or self,'Экспорт древа',self.data['title'],filters,save=True)
        if not path: return
        ext=fmt.split('.')[1].rstrip(')')
        if not path.lower().endswith('.'+ext): path+='.'+ext
        try:
            if ext=='json':
                self.write_json_export(path)
                return
            if ext=='pdf':
                target=QPdfWriter(path)
                target.setPageSize(QPageSize(QPageSize.A3))
                target.setPageOrientation(QPageLayout.Landscape)
            else:
                scale=min(2,8192/max(self.bounds.width(),self.bounds.height()))
                target=QImage((self.bounds.size()*scale).toSize(),QImage.Format_RGB32)
                target.fill(QColor('#e8f2ed'))
            p=QPainter(target)
            if not p.isActive(): raise OSError('Не удалось создать файл')
            p.setRenderHint(QPainter.Antialiasing)
            self.scene.render(p,QRectF(),self.bounds)
            p.end()
            if ext=='png' and not target.save(path): raise OSError('Не удалось сохранить PNG')
        except OSError as err:
            message(parent or self,'Экспорт',str(err))


if __name__=='__main__':
    app=QApplication(sys.argv)
    app.setApplicationName('Rodnye')
    # Preserve the data directory used before the rename.
    data_folder=QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)
    app.setApplicationName('Arbor')
    win=Tree(data_folder)
    app.setWindowIcon(win.windowIcon())
    win.show()
    sys.exit(app.exec_())
