"""
REPRODUCTOR DEL EDITOR - by QuttaDev

Reproduce el clip mientras editas los subtitulos.

El clip final ya trae los subtitulos "pegados" en la imagen, asi que no sirve para corregirlos.
Por eso se crea una copia ligera SIN subtitulos (ffmpeg, en segundo plano) y el texto se dibuja
encima con Qt: lo que escribes en la tabla se ve al instante, sin renderizar nada.

Los tiempos son RELATIVOS al inicio original del clip (como en la tabla). La copia trae unos
segundos de mas a cada lado para poder alargar el clip: "desfase" es donde empieza la copia.
"""

import copy
from pathlib import Path

from PySide6.QtCore import QPointF, QProcess, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QtAudio
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGraphicsItem,
                               QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QHBoxLayout,
                               QLabel, QSizePolicy, QSlider, QVBoxLayout, QWidget)

import numpy as np

import render

MARGEN = 0.25          # segundos extra antes y despues de la frase (para oirla completa)
PAUSA_REPETIR = 450    # ms de silencio entre repeticiones


class TextoSubtitulo(QGraphicsItem):
    """Un subtitulo con borde y sombra, parecido a como lo dibuja ffmpeg en el clip final."""

    def __init__(self, ancho, alto):
        super().__init__()
        self._ancho, self._alto = ancho, alto
        self._texto, self._estilo = "", dict(render.ESTILO_DEFAULT)
        self._camino = QPainterPath()

    def boundingRect(self):
        return QRectF(0, 0, self._ancho, self._alto)

    def zona(self) -> QRectF:
        """Donde se puede agarrar el texto con el mouse (vacio si no hay texto)."""
        r = self._camino.boundingRect()
        return r.adjusted(-8, -8, 8, 8) if not r.isEmpty() else QRectF()

    def base(self) -> float:
        return self._alto * self._estilo["altura"]

    def poner(self, texto, estilo=None):
        if estilo is not None:
            self._estilo = {**render.ESTILO_DEFAULT, **estilo}
        elif texto == self._texto:
            return
        self._texto = texto
        self._camino = self._dibujar()
        self.update()

    def _dibujar(self) -> QPainterPath:
        e, camino, texto = self._estilo, QPainterPath(), self._texto.strip()
        if not texto:
            return camino
        if e.get("censurar"):
            texto = render.censurar(texto)
        if e["mayusculas"]:
            texto = texto.upper()
        # en los .ass el tamano es la altura TOTAL de la linea; en Qt es solo la de la letra
        alto_linea = max(e["tamano"] * self._alto / render.ALTO_V, 4)
        fuente = QFont(e["fuente"])
        fuente.setBold(bool(e["negrita"]))
        fuente.setPixelSize(100)
        fuente.setPixelSize(max(round(100 * alto_linea / QFontMetricsF(fuente).height()), 4))
        fm = QFontMetricsF(fuente)
        maximo = self._ancho * (1 - 120 / render.ANCHO_V)
        lineas, actual = [], ""
        for palabra in texto.split():
            prueba = f"{actual} {palabra}".strip()
            if actual and fm.horizontalAdvance(prueba) > maximo:
                lineas.append(actual)
                actual = palabra
            else:
                actual = prueba
        lineas.append(actual)
        y = self._alto * e["altura"] - fm.descent() - fm.height() * (len(lineas) - 1)
        for linea in lineas:
            camino.addText((self._ancho - fm.horizontalAdvance(linea)) / 2, y, fuente, linea)
            y += fm.height()
        return camino

    def paint(self, p, *_):
        if self._camino.isEmpty():
            return
        p.setRenderHint(QPainter.Antialiasing)
        k, e = self._alto / render.ALTO_V, self._estilo
        borde = QPen(QColor(e["borde_color"]), max(e["borde"] * 2 * k, 0.01), Qt.SolidLine,
                     Qt.RoundCap, Qt.RoundJoin)
        if e["sombra"]:
            sombra = QColor(0, 0, 0, 130)
            p.save()
            p.translate(e["sombra"] * k, e["sombra"] * k)
            p.strokePath(self._camino, QPen(sombra, borde.widthF()))
            p.fillPath(self._camino, QBrush(sombra))
            p.restore()
        if e["borde"]:
            p.strokePath(self._camino, borde)
        p.fillPath(self._camino, QBrush(QColor(e["color"])))


class VistaVideo(QGraphicsView):
    """El video, siempre completo dentro del espacio disponible. Arrastra el subtitulo para
    subirlo o bajarlo, o la marca de tu canal para ponerla donde quieras. Un clic en cualquier
    otro lado reproduce o pausa."""
    clic = Signal()
    altura = Signal(float)         # nueva posicion vertical del texto (0 a 1)
    marca_movida = Signal(float, float)      # centro de la marca (0 a 1)

    def __init__(self):
        super().__init__()
        self.texto = self.marca = None
        self._arrastre = self._arrastre_marca = None
        self.guias = (False, False)      # lineas de "esta centrado" mientras mueves la marca
        self.setFrameShape(QFrame.NoFrame)
        self.setMinimumSize(220, 260)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setStyleSheet("background:#000; border-radius:12px;")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setRenderHint(QPainter.SmoothPixmapTransform)
        self.setFocusPolicy(Qt.NoFocus)
        self.setMouseTracking(True)

    def encajar(self):
        if self.scene() and not self.sceneRect().isEmpty():
            self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.encajar()

    def _sobre_texto(self, pos):
        return bool(self.texto) and self.texto.zona().contains(self.mapToScene(pos))

    def _sobre_marca(self, pos):
        return bool(self.marca) and self.marca.isVisible() and \
            self.marca.sceneBoundingRect().adjusted(-4, -4, 4, 4).contains(self.mapToScene(pos))

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pos = e.position().toPoint()
        if self._sobre_marca(pos):
            self._arrastre_marca = self.mapToScene(pos) - self.marca.sceneBoundingRect().center()
            self.setCursor(Qt.ClosedHandCursor)
        elif self._sobre_texto(pos):
            self._arrastre = self.mapToScene(pos).y() - self.texto.base()
        else:
            self.clic.emit()

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        r = self.sceneRect()
        if self._arrastre_marca is not None:
            c = self.mapToScene(pos) - self._arrastre_marca
            m = self.marca.sceneBoundingRect()
            # sin salirse del video, y con iman al centro
            x = min(max(c.x(), m.width() / 2), r.width() - m.width() / 2) / r.width()
            y = min(max(c.y(), m.height() / 2), r.height() - m.height() / 2) / r.height()
            self.guias = (abs(x - .5) < .02, abs(y - .5) < .015)
            self.marca_movida.emit(.5 if self.guias[0] else x, .5 if self.guias[1] else y)
            self.viewport().update()
        elif self._arrastre is not None:
            y = self.mapToScene(pos).y() - self._arrastre
            self.altura.emit(min(max(y / r.height(), 0.10), 0.97))
        else:
            self.setCursor(Qt.OpenHandCursor if self._sobre_marca(pos) else
                           Qt.SizeVerCursor if self._sobre_texto(pos) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        self._arrastre = self._arrastre_marca = None
        self.guias = (False, False)
        self.setCursor(Qt.ArrowCursor)
        self.viewport().update()

    def drawForeground(self, p, _rect):
        r = self.sceneRect()
        p.setPen(QPen(QColor("#64D2FF"), 0))
        if self.guias[0]:
            p.drawLine(QPointF(r.center().x(), r.top()), QPointF(r.center().x(), r.bottom()))
        if self.guias[1]:
            p.drawLine(QPointF(r.left(), r.center().y()), QPointF(r.right(), r.center().y()))


class ReproductorSubtitulos(QWidget):
    """
    leer_subs() -> [(fila, inicio, fin, texto)] : siempre se lee de la tabla, asi nunca hay
                   dos copias de los subtitulos que se puedan contradecir.
    """
    fila_activa = Signal(int)      # la frase que se esta oyendo (reproduccion normal)
    fallo = Signal(str)
    avance = Signal(float)         # el cabezal se movio (segundos relativos al clip)
    sonando = Signal(bool)
    lista = Signal()               # la copia ya se puede reproducir
    ondas = Signal(object, float)          # picos de volumen (100 por segundo), desfase
    cuadros = Signal(object, float)        # miniaturas (1 por segundo), desfase

    def __init__(self, leer_subs, icono, volumen=60, parent=None):
        super().__init__(parent)
        self._leer, self._icono = leer_subs, icono
        self.listo = False
        self._cargando = False       # se acaba de abrir la copia nueva y falta que cargue
        self._tramo = None           # (inicio, fin) si solo se oye una frase
        self._repetir = False
        self._proceso = None
        self._numero = 0
        self._archivos = []
        self._extras = []            # procesos que sacan la onda y las miniaturas
        self.desfase = 0.0
        self.cubre = (0.0, 0.0)      # tramo que trae la copia
        self.rango = (0.0, 0.0)      # tramo que quedara en el clip (recorte)
        self._t_pendiente = None     # a donde ir cuando cargue la copia
        self._estilo = {}

        self.vista = VistaVideo()
        self.vista.clic.connect(self.play_pausa)
        self.escena = QGraphicsScene(self)
        self.vista.setScene(self.escena)
        self.item_video = QGraphicsVideoItem()
        self.escena.addItem(self.item_video)
        self.texto = None
        self.marca = QGraphicsPixmapItem()
        self.marca.setTransformationMode(Qt.SmoothTransformation)
        self.marca.setZValue(2)
        self.escena.addItem(self.marca)
        self.vista.marca = self.marca

        self.rep = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.rep.setAudioOutput(self.audio)
        self.rep.setVideoOutput(self.item_video)
        self.rep.mediaStatusChanged.connect(self._estado_medio)
        self.rep.playbackStateChanged.connect(self._estado)
        self.rep.errorOccurred.connect(lambda _e, txt: self._fallar(txt))

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        v.addWidget(self.vista, 1)

        fila = QHBoxLayout()
        self.lbl = QLabel("0.0 / 0.0 s")
        self.lbl.setMinimumWidth(84)
        fila.addWidget(self.lbl)
        self.velocidad = QComboBox()
        for x in (1.0, 0.75, 0.5):
            self.velocidad.addItem(f"{x:g}x", x)
        self.velocidad.setToolTip("Más lento, para entender lo que se dice")
        self.velocidad.currentIndexChanged.connect(
            lambda *_: self.rep.setPlaybackRate(self.velocidad.currentData()))
        fila.addWidget(self.velocidad)
        self.chk_repetir = QCheckBox("Repetir al editar")
        self.chk_repetir.setToolTip("La frase que estás editando se repite sola mientras escribes")
        self.chk_repetir.setChecked(True)
        fila.addWidget(self.chk_repetir)
        fila.addStretch()
        ico = QLabel()
        ico.setPixmap(icono("volume-2").pixmap(16, 16))
        fila.addWidget(ico)
        self.volumen = QSlider(Qt.Horizontal, minimum=0, maximum=100, value=volumen)
        self.volumen.setFixedWidth(80)
        self.volumen.valueChanged.connect(self._aplicar_volumen)
        fila.addWidget(self.volumen)
        v.addLayout(fila)
        # sin foco: usar los controles no cierra la celda que estas editando
        for w in (self.velocidad, self.volumen, self.chk_repetir):
            w.setFocusPolicy(Qt.NoFocus)
        self._aplicar_volumen()

        self._reloj = QTimer(self, interval=30)
        self._reloj.timeout.connect(self._tic)
        self._otra_vez = QTimer(self, singleShot=True, interval=PAUSA_REPETIR)
        self._otra_vez.timeout.connect(self._reiniciar_tramo)

    def _aplicar_volumen(self, *_):
        self.audio.setVolume(QtAudio.convertVolume(
            self.volumen.value() / 100, QtAudio.LogarithmicVolumeScale, QtAudio.LinearVolumeScale))

    # -- preparar la copia sin subtitulos -------------------------------------
    def preparar(self, video, base, desde, hasta, carpeta: Path, diseno, dims, pista=0):
        """Crea la copia ligera con ffmpeg SIN congelar la ventana (QProcess es asincrono).
        base: segundo del video donde empieza el clip original. desde/hasta: que trozo copiar."""
        self._t_pendiente = self.tiempo() if self.listo else (self._t_pendiente or 0.0)
        self.cancelar_proceso()
        self.detener()
        self.listo = self._cargando = False
        self.rep.setSource(QUrl())
        self._borrar_archivos()
        self._numero += 1
        self._nuevo_desfase = desde - base
        self._nuevo_cubre = (desde - base, hasta - base)
        destino = Path(carpeta) / f"_editar_{self._numero}.mp4"
        self._archivos.append(destino)
        args, w, h = render.args_clip_editar(video, desde, hasta, destino, diseno, dims, pista)
        self._diseno, self._dims, self._tam = copy.deepcopy(diseno), dims, (w, h)
        self.item_video.setSize(QRectF(0, 0, w, h).size())
        self.escena.setSceneRect(0, 0, w, h)
        if self.texto:
            self.escena.removeItem(self.texto)
        self.texto = self.vista.texto = TextoSubtitulo(w, h)
        self.texto.setZValue(1)
        self.escena.addItem(self.texto)
        self.vista.encajar()
        p = self._proceso = QProcess(self)
        p.finished.connect(lambda codigo, _e, p=p, d=destino: self._preparado(p, codigo, d))
        p.errorOccurred.connect(lambda _e, p=p: self._preparado(p, 1, destino)
                                if p.state() == QProcess.NotRunning else None)
        p.start(render.ffmpeg_exe(), args)

    def _preparado(self, proceso, codigo, destino):
        if proceso is not self._proceso:
            return                       # ya se cancelo o se pidio otra copia
        self._proceso = None
        if codigo != 0 or not destino.exists():
            self._fallar(bytes(proceso.readAllStandardError()).decode("utf-8", "replace")[-400:])
            return
        self.desfase, self.cubre = self._nuevo_desfase, self._nuevo_cubre
        self._cargando = True
        self.rep.setSource(QUrl.fromLocalFile(str(destino)))
        self._sacar_pistas(destino)

    def _sacar_pistas(self, archivo):
        """La onda de audio y las miniaturas para la linea de tiempo (en segundo plano)."""
        w, h = self._tam
        mini_h = 48
        mini_w = max(int(round(mini_h * w / h / 2)) * 2, 2)
        desfase = self.desfase

        def onda(datos):
            x = np.abs(np.frombuffer(datos[: len(datos) // 2 * 2], np.int16).astype(np.float32))
            x = x[: len(x) // 80 * 80].reshape(-1, 80).max(axis=1)      # 100 picos por segundo
            if len(x):
                x = np.clip(x / max(np.percentile(x, 99.5), 1500), 0, 1)
            self.ondas.emit(x, desfase)

        def minis(datos):
            n = mini_w * mini_h * 3
            self.cuadros.emit([QImage(datos[k:k + n], mini_w, mini_h, mini_w * 3,
                                      QImage.Format_RGB888).copy()
                               for k in range(0, len(datos) - n + 1, n)], desfase)

        base = ["-nostdin", "-loglevel", "error", "-i", str(archivo)]
        self._extra([*base, "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], onda)
        self._extra([*base, "-an", "-vf", f"fps=1,scale={mini_w}:{mini_h}", "-pix_fmt", "rgb24",
                     "-f", "rawvideo", "-"], minis)

    def _extra(self, args, al_terminar):
        p = QProcess(self)
        self._extras.append(p)

        def fin(codigo, _estado):
            if p in self._extras:             # si no esta, ya se cancelo
                self._extras.remove(p)
                if codigo == 0:
                    al_terminar(bytes(p.readAllStandardOutput()))
            p.deleteLater()
        p.finished.connect(fin)
        p.start(render.ffmpeg_exe(), args)

    def _fallar(self, texto):
        self.listo = False
        self._reloj.stop()
        self.fallo.emit(texto)

    def _estado_medio(self, estado):
        if estado == QMediaPlayer.LoadedMedia and self._cargando:
            self.listo, self._cargando = True, False
            self.rep.pause()             # muestra un fotograma aunque no este reproduciendo
            self.rep.setPlaybackRate(self.velocidad.currentData())
            self.lista.emit()
            self.ir(self._t_pendiente or 0.0)
            self._t_pendiente = None
        elif estado == QMediaPlayer.EndOfMedia and self._tramo:
            self._fin_tramo()            # la frase llega hasta el final de la copia

    # -- reproducir -----------------------------------------------------------
    def tiempo(self) -> float:
        return self.rep.position() / 1000 + self.desfase

    def _poner(self, t):
        t = min(max(t, self.cubre[0]), self.cubre[1] - 0.05)
        self.rep.setPosition(max(int(round((t - self.desfase) * 1000)), 0))
        return t

    def ir(self, t):
        """Mover el cabezal (sin cambiar si esta sonando o no)."""
        if not self.listo:
            self._t_pendiente = t
            self.avance.emit(t)
            return
        self._tramo, self._repetir = None, False
        self._otra_vez.stop()
        t = self._poner(t)
        self.refrescar(t=t)              # el reproductor tarda un poco en moverse: no esperarlo

    def play_pausa(self):
        if not self.listo:
            return
        if self.rep.playbackState() == QMediaPlayer.PlayingState or self._otra_vez.isActive():
            self.rep.pause()
            self._otra_vez.stop()
            self._repetir = False
        else:
            self._tramo, self._repetir = None, False
            t = self.tiempo()
            if t >= self.rango[1] - 0.08 or t < self.rango[0]:
                self._poner(self.rango[0])       # al final (o fuera del clip): desde el inicio
            self.rep.play()

    def frase(self, ini, fin, repetir=False):
        """Reproduce solo esa frase; con repetir=True la vuelve a poner hasta que se detenga."""
        if not self.listo:
            return
        self._tramo = (max(ini - MARGEN, self.cubre[0]), fin + MARGEN)
        self._repetir = repetir and self.chk_repetir.isChecked()
        self._reiniciar_tramo()

    def dejar_de_repetir(self):
        """Termina de sonar la frase actual y ya no se repite."""
        self._repetir = False
        self._otra_vez.stop()

    def detener(self):
        self._tramo, self._repetir = None, False
        self._otra_vez.stop()
        self.rep.pause()

    def _reiniciar_tramo(self):
        self._otra_vez.stop()
        if self._tramo and self.listo:
            self._poner(self._tramo[0])
            self.rep.play()

    def _fin_tramo(self):
        self.rep.pause()
        if self._repetir and self.chk_repetir.isChecked():
            self._otra_vez.start()
        else:
            self._tramo = None

    def _estado(self, estado):
        sonando = estado == QMediaPlayer.PlayingState
        if sonando:
            self._reloj.start()
        else:
            self._reloj.stop()
        self.sonando.emit(sonando)

    def _tic(self):
        t = self.tiempo()
        self.refrescar(t=t)
        if self._tramo:
            if t >= self._tramo[1]:
                self._fin_tramo()
        elif t >= self.rango[1]:
            self.rep.pause()                 # termino el clip (lo demas esta recortado)

    def refrescar(self, estilo=None, t=None):
        """Pone en pantalla el subtitulo que toca en este instante."""
        if not self.texto:
            return
        t = self.tiempo() if t is None else t
        self.lbl.setText(f"{max(t - self.rango[0], 0):.1f} / {self.rango[1] - self.rango[0]:.1f} s")
        activo = next((s for s in self._leer() if s[1] <= t < s[2]), None)
        self.texto.poner(activo[3] if activo else "", estilo)
        if estilo is not None:
            self._poner_marca(estilo)
        self.avance.emit(t)
        if activo and not self._tramo and self.rep.playbackState() == QMediaPlayer.PlayingState:
            self.fila_activa.emit(activo[0])

    def _poner_marca(self, estilo):
        """El logo y nombre del canal, en el mismo lugar que en el clip final."""
        ruta = render.marca_activa(estilo)
        self.marca.setVisible(bool(ruta))
        if not ruta:
            return
        w, h = self._tam
        _, ancho, alto = render.construir_filtro(self._diseno, *self._dims)
        pix = QPixmap(str(ruta))
        k = w / ancho * (min(ancho, alto) / render.ANCHO_V)
        self.marca.setPixmap(pix)
        self.marca.setScale(k)
        y = render._y_marca(self._diseno, *self._dims, alto, estilo.get("marca_pos", "arriba"))
        if y.endswith("-h/2"):
            y_px = float(y[:-4]) * h / alto - pix.height() * k / 2
        else:
            y_px = float(y) * h / alto
        x_px = (w - pix.width() * k) / 2
        if estilo.get("marca_pos") == "libre":
            mw, mh = pix.width() * k, pix.height() * k
            x_px = min(max(w * estilo["marca_x"] - mw / 2, 0), w - mw)
            y_px = min(max(h * estilo["marca_y"] - mh / 2, 0), h - mh)
        self.marca.setPos(x_px, y_px)

    # -- limpieza -------------------------------------------------------------
    def cancelar_proceso(self):
        procesos = [self._proceso, *self._extras]
        self._proceso, self._extras = None, []
        for p in procesos:
            if p and p.state() != QProcess.NotRunning:
                p.kill()
                p.waitForFinished(2000)

    def _borrar_archivos(self):
        quedan = []
        for a in self._archivos:
            try:
                a.unlink(missing_ok=True)
            except OSError:              # Windows: todavia lo tiene abierto el reproductor
                quedan.append(a)
        self._archivos = quedan

    def cerrar(self):
        self.cancelar_proceso()
        self.detener()
        self.listo = self._cargando = False
        self.rep.stop()
        self.rep.setSource(QUrl())
        self._borrar_archivos()
