"""
REPRODUCTOR DEL EDITOR - by QuttaDev

Reproduce el clip mientras editas los subtitulos.

El clip final ya trae los subtitulos "pegados" en la imagen, asi que no sirve para corregirlos.
Por eso se crea una copia ligera SIN subtitulos (ffmpeg, en segundo plano) y el texto se dibuja
encima con Qt: lo que escribes en la tabla se ve al instante, sin renderizar nada.
"""

from pathlib import Path

from PySide6.QtCore import QProcess, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QtAudio
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGraphicsItem, QGraphicsScene,
                               QGraphicsView, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout,
                               QWidget)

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


class ReproductorSubtitulos(QWidget):
    """
    leer_subs() -> [(fila, inicio, fin, texto)] : siempre se lee de la tabla, asi nunca hay
                   dos copias de los subtitulos que se puedan contradecir.
    """
    fila_activa = Signal(int)      # la frase que se esta oyendo (reproduccion normal)
    fallo = Signal(str)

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

        self.vista = QGraphicsView()
        self.vista.setFrameShape(QFrame.NoFrame)
        self.vista.setFixedSize(324, 576)
        self.vista.setStyleSheet("background:#000; border-radius:12px;")
        self.vista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.vista.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.vista.setFocusPolicy(Qt.NoFocus)
        self.escena = QGraphicsScene(self)
        self.vista.setScene(self.escena)
        self.item_video = QGraphicsVideoItem()
        self.escena.addItem(self.item_video)
        self.texto = None

        self.rep = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.rep.setAudioOutput(self.audio)
        self.rep.setVideoOutput(self.item_video)
        self.rep.mediaStatusChanged.connect(self._estado_medio)
        self.rep.playbackStateChanged.connect(self._estado)
        self.rep.durationChanged.connect(lambda d: self.barra.setRange(0, d))
        self.rep.errorOccurred.connect(lambda _e, txt: self._fallar(txt))

        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        v.addWidget(self.vista, 0, Qt.AlignHCenter)
        self.barra = QSlider(Qt.Horizontal)
        self.barra.sliderMoved.connect(self._mover)
        v.addWidget(self.barra)

        fila = QHBoxLayout()
        self.btn_play = self._boton("play", "Reproducir o pausar todo el clip (Ctrl+Espacio)")
        self.btn_play.clicked.connect(self.play_pausa)
        fila.addWidget(self.btn_play)
        self.lbl = QLabel("0.0 s")
        self.lbl.setMinimumWidth(48)
        fila.addWidget(self.lbl)
        self.velocidad = QComboBox()
        for x in (1.0, 0.75, 0.5):
            self.velocidad.addItem(f"{x:g}x", x)
        self.velocidad.setToolTip("Más lento, para entender lo que se dice")
        self.velocidad.currentIndexChanged.connect(
            lambda *_: self.rep.setPlaybackRate(self.velocidad.currentData()))
        fila.addWidget(self.velocidad)
        fila.addStretch()
        ico = QLabel()
        ico.setPixmap(icono("volume-2").pixmap(16, 16))
        fila.addWidget(ico)
        self.volumen = QSlider(Qt.Horizontal, minimum=0, maximum=100, value=volumen)
        self.volumen.setFixedWidth(80)
        self.volumen.valueChanged.connect(self._aplicar_volumen)
        fila.addWidget(self.volumen)
        v.addLayout(fila)
        self.chk_repetir = QCheckBox("Repetir la frase mientras la edito")
        self.chk_repetir.setChecked(True)
        v.addWidget(self.chk_repetir)
        v.addStretch()
        # sin foco: usar los controles no cierra la celda que estas editando
        for w in (self.barra, self.velocidad, self.volumen, self.chk_repetir):
            w.setFocusPolicy(Qt.NoFocus)
        self._aplicar_volumen()

        self._reloj = QTimer(self, interval=30)
        self._reloj.timeout.connect(self._tic)
        self._otra_vez = QTimer(self, singleShot=True, interval=PAUSA_REPETIR)
        self._otra_vez.timeout.connect(self._reiniciar_tramo)

    def _boton(self, icono, tip):
        b = QPushButton()
        b.setIcon(self._icono(icono))
        b.setToolTip(tip)
        b.setFocusPolicy(Qt.NoFocus)
        b.setCursor(Qt.PointingHandCursor)
        return b

    def _aplicar_volumen(self, *_):
        self.audio.setVolume(QtAudio.convertVolume(
            self.volumen.value() / 100, QtAudio.LogarithmicVolumeScale, QtAudio.LinearVolumeScale))

    # -- preparar la copia sin subtitulos -------------------------------------
    def preparar(self, video, ini, fin, carpeta: Path, diseno, dims, pista=0):
        """Crea la copia ligera con ffmpeg SIN congelar la ventana (QProcess es asincrono)."""
        self.cancelar_proceso()
        self.detener()
        self.listo = self._cargando = False
        self.rep.setSource(QUrl())
        self._borrar_archivos()
        self._numero += 1
        destino = Path(carpeta) / f"_editar_{self._numero}.mp4"
        self._archivos.append(destino)
        args, ancho, alto = render.args_clip_editar(video, ini, fin, destino, diseno, dims, pista)
        k = min(self.vista.width() / ancho, self.vista.height() / alto)
        w, h = ancho * k, alto * k
        self.item_video.setSize(QRectF(0, 0, w, h).size())
        self.escena.setSceneRect(0, 0, w, h)
        if self.texto:
            self.escena.removeItem(self.texto)
        self.texto = TextoSubtitulo(w, h)
        self.escena.addItem(self.texto)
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
        self._cargando = True
        self.rep.setSource(QUrl.fromLocalFile(str(destino)))

    def _fallar(self, texto):
        self.listo = False
        self._reloj.stop()
        self.fallo.emit(texto)

    def _estado_medio(self, estado):
        if estado == QMediaPlayer.LoadedMedia and self._cargando:
            self.listo, self._cargando = True, False
            self.rep.pause()             # muestra el primer fotograma
            self.refrescar()
        elif estado == QMediaPlayer.EndOfMedia and self._tramo:
            self._fin_tramo()            # la frase llega hasta el final del clip

    # -- reproducir -----------------------------------------------------------
    def play_pausa(self):
        if not self.listo:
            return
        if self.rep.playbackState() == QMediaPlayer.PlayingState:
            self.rep.pause()
            self._otra_vez.stop()
            self._repetir = False
        else:
            self._tramo, self._repetir = None, False
            self.rep.play()

    def frase(self, ini, fin, repetir=False):
        """Reproduce solo esa frase; con repetir=True la vuelve a poner hasta que se detenga."""
        if not self.listo:
            return
        self._tramo = (max(ini - MARGEN, 0), fin + MARGEN)
        self._repetir = repetir and self.chk_repetir.isChecked()
        self._reiniciar_tramo()

    def cambiar_tramo(self, ini, fin):
        """Cambiaron los tiempos de la frase que suena: usar los nuevos."""
        if self._tramo:
            self._tramo = (max(ini - MARGEN, 0), fin + MARGEN)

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
            self.rep.setPosition(int(self._tramo[0] * 1000))
            self.rep.play()

    def _fin_tramo(self):
        self.rep.pause()
        if self._repetir and self.chk_repetir.isChecked():
            self._otra_vez.start()
        else:
            self._tramo = None

    def _mover(self, ms):
        self._tramo, self._repetir = None, False
        self._otra_vez.stop()
        self.rep.setPosition(ms)
        QTimer.singleShot(60, self.refrescar)

    def _estado(self, estado):
        sonando = estado == QMediaPlayer.PlayingState
        self.btn_play.setIcon(self._icono("pause" if sonando else "play"))
        if sonando:
            self._reloj.start()
        else:
            self._reloj.stop()

    def _tic(self):
        self.refrescar()
        if self._tramo and self.rep.position() / 1000 >= self._tramo[1]:
            self._fin_tramo()

    def refrescar(self, estilo=None):
        """Pone en pantalla el subtitulo que toca en este instante."""
        if not self.texto:
            return
        t = self.rep.position() / 1000
        if not self.barra.isSliderDown():
            self.barra.setValue(self.rep.position())
        self.lbl.setText(f"{t:.1f} s")
        activo = next((s for s in self._leer() if s[1] <= t < s[2]), None)
        self.texto.poner(activo[3] if activo else "", estilo)
        if activo and not self._tramo and self.rep.playbackState() == QMediaPlayer.PlayingState:
            self.fila_activa.emit(activo[0])

    # -- limpieza -------------------------------------------------------------
    def cancelar_proceso(self):
        p, self._proceso = self._proceso, None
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
