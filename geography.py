"""Interactive place picker using Web Mercator map tiles."""
import json
import math
import time
import re
from PyQt5.QtCore import QVariantAnimation, QEasingCurve, QTimer, Qt, QPointF, QRectF, QUrl, QUrlQuery, QStandardPaths
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap, QPainterPath
from PyQt5.QtNetwork import QNetworkAccessManager, QNetworkDiskCache, QNetworkRequest
from PyQt5.QtWidgets import QGridLayout, QFrame, QSplitter, QWidget, QLabel, QLineEdit, QPushButton, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem
from dialogs import RowsDialog, dark_enabled
from i18n import QLabel, QPushButton, QListWidget, QListWidgetItem, tr


def project(lat, lon):
    lat = max(-85.05112878, min(85.05112878, lat))
    return QPointF((lon+180)/360, (1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2)


def coordinates(point):
    return math.degrees(math.atan(math.sinh(math.pi*(1-2*point.y())))), point.x()*360-180


def request(url):
    req = QNetworkRequest(url)
    req.setRawHeader(b'User-Agent', b'ArborDesktop/1.0 (family tree place picker)')
    req.setAttribute(QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.PreferCache)
    if hasattr(req, 'setTransferTimeout'):
        req.setTransferTimeout(15000)
    return req


class MapCanvas(QWidget):
    def __init__(self, picker):
        super().__init__(picker)
        self.picker = picker
        self.setMinimumSize(270, 230)
        self.center = project(55, 25)
        self.zoom = 4.0
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(240)
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        self.animation.valueChanged.connect(self.zoom_frame)
        self.animation.finished.connect(self.update)
        self.marker = None
        self.tiles = {}
        self.pending = set()
        self.failed = set()
        self.setCursor(Qt.CrossCursor)

    @property
    def scale(self):
        return 256 * 2**self.zoom

    def move_center(self, point):
        self.center = QPointF(point.x()%1, max(0, min(1, point.y())))
        self.update()

    def change_zoom(self, step, offset=QPointF()):
        target = self.animation.endValue() if self.animation.state() else self.zoom
        self.animation.stop()
        self.offset = offset
        self.anchor = self.center + offset/self.scale
        self.failed.clear()
        self.animation.setStartValue(float(self.zoom))
        self.animation.setEndValue(float(max(1, min(19, target+step))))
        self.animation.start()

    def zoom_frame(self, value):
        self.zoom = value
        self.move_center(self.anchor-self.offset/self.scale)

    def wheelEvent(self, event):
        if self.childAt(event.position().toPoint()) is not None:
            event.accept()
            return
        pixels = event.pixelDelta()
        steps = pixels.y()/180 if not pixels.isNull() else event.angleDelta().y()/120
        if steps:
            self.change_zoom(max(-2,min(2,steps)), event.position()-QRectF(self.rect()).center())
        event.accept()

    def mousePressEvent(self, event):
        if event.button()==Qt.LeftButton:
            self.animation.stop()
            self.start = event.pos()
            self.origin = self.center
            self.dragged = False

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and hasattr(self,'start'):
            delta = event.pos()-self.start
            if self.dragged or delta.manhattanLength()>4:
                self.dragged = True
                self.move_center(self.origin-QPointF(delta)/self.scale)

    def mouseReleaseEvent(self, event):
        if event.button()==Qt.LeftButton and hasattr(self,'start'):
            del self.start
            if not self.dragged:
                point = self.center+(event.localPos()-QRectF(self.rect()).center())/self.scale
                if 0 <= point.y() <= 1:
                    point.setX(point.x()%1)
                    self.picker.choose(*coordinates(point))

    def load_tile(self, key):
        self.pending.add(key)
        url = QUrl('https://tile.openstreetmap.org/%d/%d/%d.png' % key)
        reply = self.picker.network.get(request(url))
        reply.setProperty('tile', list(key))

    def tile_ready(self, reply, key):
        self.pending.discard(key)
        pix = QPixmap()
        if not reply.error() and pix.loadFromData(bytes(reply.readAll())):
            if len(self.tiles)>=96:
                self.tiles.pop(next(iter(self.tiles)))
            self.tiles[key] = pix
        else:
            self.failed.add(key)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.palette().base())
        origin = QRectF(self.rect()).center()-self.center*self.scale
        level = round(self.zoom)
        failed = False
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        # Keep nearby cached levels underneath until the new tiles arrive.
        layers = {key[0] for key in self.tiles if abs(key[0]-level)<=2}
        for z in sorted(layers | {level}, key=lambda z:abs(z-level), reverse=True):
            n = 2**z
            width = self.scale/n
            first_x = math.floor(-origin.x()/width)
            last_x = math.ceil((self.width()-origin.x())/width)
            first_y = max(0, math.floor(-origin.y()/width))
            last_y = min(n, math.ceil((self.height()-origin.y())/width))
            for x in range(first_x,last_x):
                for y in range(first_y,last_y):
                    key = z,x%n,y
                    if key in self.tiles:
                        pix = self.tiles[key]
                        rect = QRectF(origin.x()+width*x,origin.y()+width*y,width,width)
                        painter.drawPixmap(rect,pix,QRectF(pix.rect()))
                    elif z==level and not self.animation.state():
                        if key in self.failed:
                            failed = True
                        elif key not in self.pending and len(self.pending)<6:
                            self.load_tile(key)
        if failed:
            painter.drawText(self.rect().adjusted(8,8,-8,-8), Qt.AlignTop|Qt.AlignLeft,
                             'Карта загружена не полностью. Проверьте сеть.')
        if self.marker is not None:
            delta = self.marker-self.center
            delta.setX(delta.x()-round(delta.x()))
            painter.translate(QRectF(self.rect()).center()+delta*self.scale)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(QPen(QColor('white'), 2))
            pin = QPainterPath(QPointF(0,0))
            pin.cubicTo(-3,-5,-13,-13,-13,-21)
            pin.cubicTo(-13,-38,13,-38,13,-21)
            pin.cubicTo(13,-13,3,-5,0,0)
            painter.setBrush(QColor('#624ad8'))
            painter.drawPath(pin)
            painter.setBrush(Qt.white)
            painter.drawEllipse(QPointF(0,-21), 4, 4)


class PlaceResults(QListWidget):
    def wheelEvent(self, event):
        super().wheelEvent(event)
        # Keep wheel events in the list even at either scroll limit.
        event.accept()


class PlacePicker(RowsDialog):
    next_search = 0.0

    def __init__(self, parent, value):
        super().__init__(parent, 'Выбор места', 850)
        self.findChild(QWidget, 'head').hide()
        self.findChild(QWidget, 'foot').setStyleSheet('QFrame#foot {border: none}')
        self.resize(850, 580)
        self.network = QNetworkAccessManager(self)
        self.network.finished.connect(self.response_ready)
        cache = QNetworkDiskCache(self.network)
        cache.setCacheDirectory(QStandardPaths.writableLocation(QStandardPaths.CacheLocation)+'/rodnye-map')
        self.network.setCache(cache)
        self.value = ''
        self.query = QLineEdit(value)
        self.query.setPlaceholderText(tr('Город или адрес'))
        self.query.setToolTip(tr('Город, адрес или широта, долгота'))
        self.body.setContentsMargins(0,0,0,0)
        self.body.setSpacing(0)
        host = parent
        while host is not None and not hasattr(host, 'map_overlay'):
            host = host.parentWidget()
        self.floating = bool(host and host.map_overlay)
        sidebar = QFrame()
        sidebar.setMinimumWidth(210)
        left = QVBoxLayout(sidebar)
        if self.floating:
            sidebar.setObjectName('floatingSearch')
            sidebar.setStyleSheet('QFrame#floatingSearch {background:white;border-radius:10px}')
            sidebar.setMaximumWidth(340)
            left.setContentsMargins(7,7,7,7)
            left.setSpacing(4)
        else:
            left.setContentsMargins(16,18,16,12)
            left.setSpacing(12)
        self.search_button = QPushButton('Найти')
        self.search_button.setStyleSheet('QPushButton {padding:8px;color:#513bc8;border:none}')
        self.search_button.setAutoDefault(False)
        self.search_button.clicked.connect(self.search)
        self.query.returnPressed.connect(self.search)
        top = QHBoxLayout()
        top.addWidget(self.query,1)
        top.addWidget(self.search_button)
        top.setSpacing(6)
        left.addLayout(top)
        self.results = PlaceResults()
        self.results.setWordWrap(True)
        self.results.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.results.setSpacing(2)
        self.results.setStyleSheet("""
            QListWidget {border:0}
            QListWidget::item {padding:10px 8px;border-radius:8px}
            QListWidget::item:hover {background:#f0edff}
            QListWidget::item:selected {background:#edeafd;color:#503bc2}
        """)
        self.results.currentItemChanged.connect(self.select_result)
        left.addWidget(self.results,1)
        self.canvas = MapCanvas(self)
        overlay = QVBoxLayout()
        overlay.setSpacing(5)
        if self.floating:
            self.body.addWidget(self.canvas,1)
            self.results.setMaximumHeight(175)
            self.results.hide()
            self.results.itemClicked.connect(self.confirm_result)
            self.results.itemActivated.connect(self.confirm_result)
            grid = QGridLayout(self.canvas)
            grid.setContentsMargins(14,14,12,6)
            grid.addLayout(overlay,0,0)
            grid.addWidget(sidebar,0,0,Qt.AlignTop | Qt.AlignLeft)
            sidebar.setMinimumWidth(300)
        else:
            columns = QSplitter(Qt.Horizontal)
            columns.setChildrenCollapsible(False)
            columns.setHandleWidth(7)
            self.body.addWidget(columns,1)
            columns.addWidget(sidebar)
            columns.addWidget(self.canvas)
            columns.setSizes([360,483])
            handle = columns.handle(1)
            handle.setToolTip(tr('Потяните, чтобы изменить ширину списка'))
            handle.setStyleSheet("""
                QSplitterHandle {background:#e4e4ee}
                QSplitterHandle:hover {background:#9271ed}
            """)
            self.canvas.setLayout(overlay)
            overlay.setContentsMargins(8,14,12,6)
        for text,step,tip in [('+',1,'Приблизить'),('−',-1,'Отдалить')]:
            button = QPushButton(text)
            button.setFixedSize(32,32)
            button.setAccessibleName(tr(tip))
            button.setToolTip(tr(tip))
            button.setAutoDefault(False)
            button.setCursor(Qt.PointingHandCursor)
            button.setStyleSheet('QPushButton {font-size:17px;padding:0;border-radius:6px}')
            button.clicked.connect(lambda checked=False,s=step:self.canvas.change_zoom(s))
            overlay.addWidget(button,0,Qt.AlignRight)
        overlay.addStretch()
        link = '#d7c8ff' if dark_enabled(parent) else '#514965'
        credit = QLabel(f'<a style="color:{link};text-decoration:none" href="https://www.openstreetmap.org/copyright">© OpenStreetMap</a>')
        credit.setStyleSheet('QLabel {font-size:11px;padding:2px 5px;border-radius:4px}')
        credit.setOpenExternalLinks(True)
        overlay.addWidget(credit,0,Qt.AlignRight)
        self.status = QLabel('Выберите место или поставьте метку')
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.footer.takeAt(0)
        selection = QVBoxLayout()
        selection.setSpacing(2)
        self.place_name = QLabel()
        self.place_name.setTextFormat(Qt.PlainText)
        self.place_name.setStyleSheet('font-weight:bold')
        self.place_name.setWordWrap(True)
        self.place_name.hide()
        selection.addWidget(self.place_name)
        self.status.setStyleSheet('font-size:13px;color:#626275')
        selection.addWidget(self.status)
        self.footer.addLayout(selection,1)
        self.action('Отмена',self.reject)
        self.confirm = self.action('Выбрать место',self.accept,'main')
        self.confirm.setEnabled(False)
        self.query.textEdited.connect(self.reset_choice)
        self.query.setFocus()
        self.parse_point(value)

    def reset_choice(self):
        self.results.clear()
        if self.floating:
            self.results.hide()
        self.place_name.hide()
        self.canvas.marker = None
        self.canvas.update()
        self.confirm.setEnabled(False)
        self.value = ''
        self.status.setText('Выберите место или поставьте метку')

    def choose(self, lat, lon, name='', zoom=None):
        if not name:
            self.results.setCurrentRow(-1)
            if self.floating:
                self.results.hide()
        self.canvas.marker = project(lat,lon)
        if zoom is not None:
            self.canvas.animation.stop()
            self.canvas.zoom = zoom
            self.canvas.move_center(self.canvas.marker)
        coords = f'{lat:.6f}, {lon:.6f}'
        self.value = name or coords
        self.place_name.setText(name or 'Метка на карте')
        self.place_name.show()
        self.status.setText(coords)
        self.confirm.setEnabled(True)
        self.canvas.update()

    def parse_point(self, text):
        match = re.fullmatch(r'\s*([+-]?\d+(?:\.\d+)?)\s*[,;]\s*([+-]?\d+(?:\.\d+)?)\s*',text)
        if not match:
            return False
        lat,lon = map(float,match.groups())
        if abs(lat)<=85.05112878 and abs(lon)<=180:
            self.choose(lat,lon,zoom=14)
        else:
            self.status.setText('Проверьте координаты. Карта охватывает широты до ±85,05° и долготы до ±180°.')
        return True

    def confirm_result(self, item):
        self.select_result(item)
        self.results.hide()

    def select_result(self, item):
        if item:
            self.choose(*item.data(Qt.UserRole))


    def search(self):
        text = self.query.text().strip()
        if not text or not self.search_button.isEnabled():
            return
        self.reset_choice()
        if self.parse_point(text):
            return
        self.search_button.setEnabled(False)
        self.status.setText('Идёт поиск…')
        self.search_text = text
        self.send_search()

    def send_search(self, fallback=False):
        if not fallback:
            delay = PlacePicker.next_search-time.monotonic()
            if delay>0:
                QTimer.singleShot(math.ceil(delay*1000), self.send_search)
                return
            PlacePicker.next_search = time.monotonic()+1.1
        url = QUrl('https://photon.komoot.io/api/' if fallback else
                   'https://nominatim.openstreetmap.org/search')
        params = QUrlQuery()
        params.addQueryItem('q',self.search_text.replace('+','%2B'))
        params.addQueryItem('limit','8')
        if not fallback:
            params.addQueryItem('format','jsonv2')
            params.addQueryItem('accept-language','ru,en')
        url.setQuery(params)
        reply = self.network.get(request(url))
        reply.setProperty('query', self.search_text)
        reply.setProperty('fallback', fallback)

    def response_ready(self, reply):
        reply.deleteLater()
        tile = reply.property('tile')
        if tile:
            self.canvas.tile_ready(reply, tuple(tile))
            return
        text = reply.property('query')
        self.search_button.setEnabled(True)
        payload = bytes(reply.readAll())
        if text!=self.query.text().strip() or self.value:
            return
        self.results.clear()
        try:
            result = json.loads(payload)
            if not reply.property('fallback'):
                if not isinstance(result,list):
                    raise ValueError()
                for entry in result:
                    name = entry['display_name']
                    item = QListWidgetItem(name)
                    item.setToolTip(tr(name))
                    zoom = 16 if entry.get('place_rank',0)>=26 else 11
                    item.setData(Qt.UserRole,[float(entry['lat']),float(entry['lon']),name,zoom])
                    self.results.addItem(item)
                features = []
            else:
                features = result['features']
            for entry in features:
                lon,lat = entry['geometry']['coordinates']
                props = entry['properties']
                parts = [props.get(k) for k in ('name','street','housenumber','city','state','country')]
                name = ', '.join(dict.fromkeys(str(v) for v in parts if v)) or text
                item = QListWidgetItem(name)
                item.setData(Qt.UserRole,[lat,lon,name,16 if props.get('street') else 11])
                self.results.addItem(item)
        except (ValueError,TypeError,KeyError,AttributeError):
            if not reply.property('fallback'):
                self.search_button.setEnabled(False)
                self.send_search(True)
                return
            self.status.setText('Поиск недоступен. Проверьте подключение или введите координаты.')
            return
        if not self.results.count() and not reply.property('fallback'):
            self.search_button.setEnabled(False)
            self.send_search(True)
            return
        if self.results.count():
            self.results.setCurrentRow(0)
            if self.floating:
                self.results.show()
        else:
            self.status.setText('Место не найдено. Уточните запрос.')
