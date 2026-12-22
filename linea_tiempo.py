"""
LINEA DE TIEMPO - by QuttaDev

Las pistas de abajo del editor: subtitulos, video, audio y musica.

Solo DIBUJA y avisa lo que hiciste con el mouse (senales). No guarda subtitulos propios:
los pide cada vez con leer_subs(). El editor decide que hacer con cada senal.

Todos los tiempos son segundos RELATIVOS al inicio original del clip. Pueden ser negativos:
es lo que hay ANTES del clip, por si quieres alargarlo.
"""

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QScrollArea, QToolTip, QWidget

REGLA, SUBS, VIDEO, AUDIO, MUSICA, HUECO = 24, 34, 48, 40, 24, 6
BORDE = 7                 # pixeles para agarrar una orilla
IMAN = 7                  # pixeles: distancia a la que un bloque se "pega"
MIN_SUB, MIN_CLIP = 0.15, 3.0


class LineaTiempo(QWidget):
    buscar = Signal(float)                    # mover el cabezal
    elegido = Signal(int)                     # clic en un subtitulo (fila de la tabla)
    editar = Signal(int)                      # doble clic en un subtitulo
    sub_moviendo = Signal(int, float, float)  # fila, inicio, fin (mientras arrastras)
    rango_moviendo = Signal(float, float)     # inicio, fin del clip (mientras arrastras)
    soltado = Signal()                        # terminaste de arrastrar: guardar en "Deshacer"
    zoom_pedido = Signal(float, float)        # factor, x del mouse

    def __init__(self, leer_subs, color):
        super().__init__()
        self._leer, self._color = leer_subs, color
        self.desde, self.hasta = 0.0, 30.0    # lo que se puede ver (clip + margen para alargar)
        self.ini, self.fin = 0.0, 30.0        # lo que quedara en el clip
        self.pps = 30.0                       # pixeles por segundo (zoom)
        self.t = 0.0
        self.fila = -1
        self.ondas, self.ondas_desde = None, 0.0
        self.cuadros, self.cuadros_desde = [], 0.0
        self.musica = ""
        self._accion = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self._ajustar()

    # -- medidas --------------------------------------------------------------
    def sizeHint(self):
        return QSize(int((self.hasta - self.desde) * self.pps) + 24, self.alto_total())

    def alto_total(self):
        return REGLA + SUBS + VIDEO + AUDIO + HUECO * 4 + (MUSICA + HUECO if self.musica else 0)

    def _ajustar(self):
        self.setFixedSize(self.sizeHint())
        self.update()

    def x(self, t):
        return 12 + (t - self.desde) * self.pps

    def tiempo(self, x):
        return min(max(self.desde + (x - 12) / self.pps, self.desde), self.hasta)

    def poner_limites(self, desde, hasta):
        self.desde, self.hasta = desde, max(hasta, desde + 1)
        self._ajustar()

    def poner_rango(self, ini, fin):
        self.ini, self.fin = ini, fin
        self.update()

    def poner_zoom(self, pps):
        self.pps = pps
        self._ajustar()

    def poner_tiempo(self, t):
        a, b = self.x(self.t), self.x(t)
        self.t = t
        for x in (a, b):                      # redibujar solo la franja del cabezal
            self.update(int(x) - 8, 0, 17, self.height())

    def poner_musica(self, titulo):
        if titulo != self.musica:
            self.musica = titulo
            self._ajustar()

    def _zonas(self):
        y = REGLA + HUECO
        subs = (y, SUBS)
        video = (y + SUBS + HUECO, VIDEO)
        audio = (video[0] + VIDEO + HUECO, AUDIO)
        musica = (audio[0] + AUDIO + HUECO, MUSICA)
        return subs, video, audio, musica

    # -- dibujo ---------------------------------------------------------------
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = lambda rol: QColor(self._color(rol))
        r = ev.rect()
        p.fillRect(r, c("superficie"))
        subs, video, audio, musica = self._zonas()
        x0, x1 = self.x(self.ini), self.x(self.fin)
        self._pintar_regla(p, r, c)

        # video: cuadritos del clip
        y, h = video
        todo = QRectF(self.x(self.desde), y, (self.hasta - self.desde) * self.pps, h)
        p.fillRect(todo, c("elevado"))
        if self.cuadros:
            ancho = self.cuadros[0].width() * h / self.cuadros[0].height()
            n0 = max(int((r.left() - todo.left()) // ancho), 0)
            n1 = int((min(r.right(), todo.right()) - todo.left()) // ancho) + 1
            p.save()
            p.setClipRect(todo)
            for n in range(n0, n1):
                x = todo.left() + n * ancho
                t = self.desde + n * ancho / self.pps
                k = min(max(int(t - self.cuadros_desde), 0), len(self.cuadros) - 1)
                p.drawImage(QRectF(x, y, ancho, h), self.cuadros[k])
            p.restore()

        # audio: la forma de onda (los picos son donde hablas)
        y, h = audio
        p.fillRect(QRectF(todo.left(), y, todo.width(), h), c("superficie2"))
        if self.ondas is not None and len(self.ondas):
            p.setPen(QPen(c("acento2"), 1))
            for x in range(max(r.left(), int(todo.left())), min(r.right() + 1, int(todo.right()))):
                a = int((self.tiempo(x) - self.ondas_desde) * 100)
                b = max(int((self.tiempo(x + 1) - self.ondas_desde) * 100), a + 1)
                if a < 0 or a >= len(self.ondas):
                    continue
                alto = max(float(self.ondas[a:b].max()) * (h - 4), 1)
                p.drawLine(QPointF(x + .5, y + (h - alto) / 2), QPointF(x + .5, y + (h + alto) / 2))

        if self.musica:
            y, h = musica
            caja = QRectF(x0, y, x1 - x0, h)
            p.setPen(Qt.NoPen)
            p.setBrush(c("exito"))
            p.setOpacity(0.35)
            p.drawRoundedRect(caja, 5, 5)
            p.setOpacity(1)
            p.setPen(c("texto"))
            p.drawText(caja.adjusted(8, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, "♪ " + self.musica)

        # lo que queda fuera del clip se ve apagado
        sombra = c("superficie")
        sombra.setAlpha(190)
        alto = self.height() - video[0]
        p.fillRect(QRectF(todo.left(), video[0], max(x0 - todo.left(), 0), alto), sombra)
        p.fillRect(QRectF(x1, video[0], max(todo.right() - x1, 0), alto), sombra)

        # asas de recorte
        y, h = video
        p.setPen(QPen(c("acento"), 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(x0, y, x1 - x0, h), 4, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(c("acento"))
        for x in (x0, x1 - 8):
            p.drawRoundedRect(QRectF(x, y, 8, h), 3, 3)
        p.setPen(QPen(QColor("#FFFFFF"), 1.5))
        for x in (x0 + 4, x1 - 4):
            p.drawLine(QPointF(x, y + h * .35), QPointF(x, y + h * .65))

        # subtitulos
        y, h = subs
        fuente = QFont(self.font())
        fuente.setPixelSize(12)
        p.setFont(fuente)
        for fila, i, f, texto in self._leer():
            caja = QRectF(self.x(i) + .5, y, max((f - i) * self.pps - 1, 3), h)
            if caja.right() < r.left() or caja.left() > r.right():
                continue
            sel = fila == self.fila
            p.setOpacity(1 if f > self.ini and i < self.fin else 0.35)
            p.setPen(QPen(c("acento2"), 2) if sel else Qt.NoPen)
            p.setBrush(c("acento") if sel else c("acento_suave"))
            p.drawRoundedRect(caja, 5, 5)
            p.setPen(QColor("#FFFFFF") if sel else c("texto"))
            dentro = caja.adjusted(6, 0, -4, 0)
            if dentro.width() > 10:
                p.drawText(dentro, Qt.AlignVCenter | Qt.AlignLeft,
                           p.fontMetrics().elidedText(texto, Qt.ElideRight, int(dentro.width())))
        p.setOpacity(1)

        # cabezal
        x = self.x(self.t)
        p.setPen(QPen(c("peligro"), 2))
        p.drawLine(QPointF(x, 10), QPointF(x, self.height()))
        p.setPen(Qt.NoPen)
        p.setBrush(c("peligro"))
        p.drawPolygon(QPolygonF([QPointF(x - 6, 4), QPointF(x + 6, 4), QPointF(x + 6, 11),
                                 QPointF(x, 18), QPointF(x - 6, 11)]))

    def _pintar_regla(self, p, r, c):
        paso = next((s for s in (.1, .5, 1, 2, 5, 10, 15, 30, 60) if s * self.pps >= 55), 60)
        fuente = QFont(self.font())
        fuente.setPixelSize(10)
        p.setFont(fuente)
        n = math.floor((self.tiempo(r.left() - 60) - self.ini) / paso)
        while True:
            t = self.ini + n * paso           # el 0:00 es donde empieza TU clip
            x = self.x(t)
            if x > r.right() + 60 or t > self.hasta:
                break
            if t >= self.desde - 1e-6:
                p.setPen(c("borde_fuerte"))
                p.drawLine(QPointF(x, REGLA - 6), QPointF(x, REGLA))
                p.setPen(c("tenue"))
                s = abs(n * paso)
                texto = f"{'-' if n < 0 else ''}{int(s // 60)}:{int(s % 60):02}"
                if paso < 1:
                    texto += f".{int(round(s * 10)) % 10}"
                p.drawText(QPointF(x + 3, REGLA - 8), texto)
            n += 1

    # -- mouse ----------------------------------------------------------------
    def _que_hay(self, pos):
        subs, video, _, _ = self._zonas()
        x, y = pos.x(), pos.y()
        if subs[0] <= y <= subs[0] + subs[1]:
            candidatos = []
            for s in self._leer():
                a, b = self.x(s[1]), self.x(s[2])
                if a - 3 <= x <= b + 3:
                    borde = min(BORDE, (b - a) / 4)   # en bloques chiquitos queda centro para moverlos
                    zona = "sub_ini" if x < a + borde else "sub_fin" if x > b - borde else "sub"
                    candidatos.append((s[0] != self.fila, abs(x - (a + b) / 2), zona, s))
            if candidatos:
                return min(candidatos, key=lambda k: k[:2])[2:]
        if video[0] <= y <= video[0] + video[1]:
            for t, zona in ((self.ini, "rango_ini"), (self.fin, "rango_fin")):
                centro = self.x(t) + (4 if zona == "rango_ini" else -4)
                if abs(x - centro) <= BORDE + 3:
                    return zona, None
        return "buscar", None

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        zona, sub = self._que_hay(e.position())
        self._accion, self._x0, self._movio = zona, e.position().x(), False
        self._rango0 = (self.ini, self.fin)
        if sub:
            self._sub0 = sub
            self.fila = sub[0]
            otros = [s for s in self._leer() if s[0] != sub[0]]
            # hasta donde puede moverse sin encimarse con los vecinos
            self._min = max([s[2] for s in otros if s[2] <= sub[1] + .02], default=self.desde)
            self._max = min([s[1] for s in otros if s[1] >= sub[2] - .02], default=self.hasta)
            self.elegido.emit(sub[0])
            self.update()
        elif zona == "buscar":
            self.buscar.emit(self.tiempo(e.position().x()))

    def _pegar(self, t):
        """Iman: se pega al cabezal, a los vecinos y a las orillas del clip."""
        cerca = min((self.t, self._min, self._max, self.ini, self.fin), key=lambda c: abs(c - t))
        return cerca if abs(cerca - t) * self.pps <= IMAN else t

    def mouseMoveEvent(self, e):
        x = e.position().x()
        if not self._accion:
            zona, _ = self._que_hay(e.position())
            self.setCursor(Qt.SizeHorCursor if zona in ("sub_ini", "sub_fin", "rango_ini", "rango_fin")
                           else Qt.OpenHandCursor if zona == "sub" else Qt.ArrowCursor)
            return
        if self._accion == "buscar":
            self.buscar.emit(self.tiempo(x))
            return
        if not self._movio and abs(x - self._x0) < 4:
            return                            # un clic con pulso tembloroso no mueve nada
        self._movio = True
        d = (x - self._x0) / self.pps
        if self._accion.startswith("rango"):
            ini, fin = self._rango0
            if self._accion == "rango_ini":
                ini = min(max(ini + d, self.desde), fin - MIN_CLIP)
            else:
                fin = max(min(fin + d, self.hasta), ini + MIN_CLIP)
            self.poner_rango(ini, fin)
            self.rango_moviendo.emit(ini, fin)
            aviso = f"Duración: {fin - ini:.1f} s"
        else:
            fila, i, f, _ = self._sub0
            dur = f - i
            if self._accion == "sub":
                self.setCursor(Qt.ClosedHandCursor)
                nuevo = self._pegar(i + d)
                if nuevo == i + d:            # el inicio no se pego: probar con el final
                    nuevo = self._pegar(f + d) - dur
                i = max(min(nuevo, self._max - dur), self._min)
                f = i + dur
            elif self._accion == "sub_ini":
                i = min(max(self._pegar(i + d), self._min), f - MIN_SUB)
            else:
                f = max(min(self._pegar(f + d), self._max), i + MIN_SUB)
            self.sub_moviendo.emit(fila, i, f)
            aviso = f"{i - self.ini:.2f} s → {f - self.ini:.2f} s"
        QToolTip.showText(e.globalPosition().toPoint(), aviso, self)
        self.update()

    def mouseReleaseEvent(self, e):
        movio = self._accion and self._accion != "buscar" and self._movio
        self._accion = None
        if movio:
            self.soltado.emit()

    def mouseDoubleClickEvent(self, e):
        zona, sub = self._que_hay(e.position())
        if sub:
            self._accion = None
            self.editar.emit(sub[0])

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.zoom_pedido.emit(1.2 if e.angleDelta().y() > 0 else 1 / 1.2, e.position().x())
            e.accept()
        else:
            e.ignore()                        # la rueda sola mueve la linea (AreaTiempo)

    def keyPressEvent(self, e):
        paso = {Qt.Key_Left: -1 / 30, Qt.Key_Right: 1 / 30}.get(e.key())
        if paso is None:
            return super().keyPressEvent(e)
        if e.modifiers() & Qt.ShiftModifier:
            paso *= 30                        # Shift + flecha: 1 segundo
        self.buscar.emit(min(max(self.t + paso, self.desde), self.hasta))


class AreaTiempo(QScrollArea):
    """La linea de tiempo con desplazamiento, zoom y seguimiento del cabezal."""
    zoom_cambio = Signal(float)

    def __init__(self, linea: LineaTiempo):
        super().__init__()
        self.linea = linea
        self.setWidget(linea)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFixedHeight(linea.alto_total() + 18)
        linea.zoom_pedido.connect(self._zoom_mouse)
        self._encajado = False

    def zoom_minimo(self):
        ancho = max(self.viewport().width() - 26, 100)
        return max(min(ancho / (self.linea.hasta - self.linea.desde), 30), 2)

    def encajar(self):
        """Todo el clip a la vista."""
        self._encajado = True
        ancho = max(self.viewport().width() - 60, 100)
        self.poner_zoom(ancho / max(self.linea.fin - self.linea.ini, 1), encajar=True)
        self.horizontalScrollBar().setValue(int(self.linea.x(self.linea.ini) - 24))

    def poner_zoom(self, pps, x=None, encajar=False):
        """El punto bajo el mouse (o el cabezal) se queda quieto al acercar."""
        l, barra = self.linea, self.horizontalScrollBar()
        x = l.x(l.t) if x is None else x
        t, en_pantalla = l.tiempo(x), x - barra.value()
        l.poner_zoom(min(max(pps, self.zoom_minimo()), 300))
        self.setFixedHeight(l.alto_total() + 18)
        self._encajado = encajar
        barra.setValue(int(l.x(t) - en_pantalla))
        self.zoom_cambio.emit(l.pps)

    def _zoom_mouse(self, factor, x):
        self.poner_zoom(self.linea.pps * factor, x)

    def seguir(self):
        """Durante la reproduccion, avanza la pantalla cuando el cabezal llega a la orilla."""
        x, barra = self.linea.x(self.linea.t), self.horizontalScrollBar()
        if not barra.value() + 10 <= x <= barra.value() + self.viewport().width() - 40:
            barra.setValue(int(x - 60))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._encajado:
            self.encajar()

    def wheelEvent(self, e):
        d = e.angleDelta()
        barra = self.horizontalScrollBar()
        barra.setValue(barra.value() - (d.x() or d.y()))
        e.accept()
