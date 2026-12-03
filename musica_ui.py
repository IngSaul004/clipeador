"""
MUSICA (ventana) - by QuttaDev

Buscar musica libre en Openverse, escucharla y elegirla.
Todo es asincrono (QNetworkAccessManager): la ventana nunca se congela.
"""

import json
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QProgressBar, QPushButton, QVBoxLayout, QWidget)

import ayuda_ui
import motor
import musica as M
import tema


def _ic(nombre, rol="texto2", tam=16) -> QIcon:
    return tema.ACTUAL.icono(nombre, rol, tam) if tema.ACTUAL else QIcon()


def _boton(texto, icono=None, nombre=None, rol=None):
    b = QPushButton(texto)
    if nombre:
        b.setObjectName(nombre)
    if icono:
        b.setIcon(_ic(icono, rol or ("#FFFFFF" if nombre == "principal" else
                                     "acento" if nombre == "secundario" else "texto2")))
    b.setCursor(Qt.PointingHandCursor)
    return b


def _pedido(url) -> QNetworkRequest:
    r = QNetworkRequest(QUrl(url))
    r.setRawHeader(b"User-Agent",
                   f"Clipeador/{motor.APP_VERSION} (https://github.com/IngSaul004/clipeador)".encode())
    r.setAttribute(QNetworkRequest.RedirectPolicyAttribute, QNetworkRequest.NoLessSafeRedirectPolicy)
    return r


class BuscarMusica(QDialog):
    """Al aceptar, self.elegida tiene el diccionario de la cancion y self.archivo su ruta."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Música libre para tus clips")
        self.resize(820, 560)
        self.red = QNetworkAccessManager(self)
        self.resultados, self.elegida, self.archivo = [], None, None
        self._descarga = None

        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 16)
        v.setSpacing(10)
        fila = QHBoxLayout()
        t = QLabel("Música libre para monetizar")
        t.setObjectName("seccion")
        fila.addWidget(t)
        fila.addWidget(ayuda_ui.BotonAyuda("musica_licencias"))
        fila.addStretch()
        v.addLayout(fila)

        fila = QHBoxLayout()
        self.texto = QLineEdit()
        self.texto.setPlaceholderText("Busca en inglés: epic, funny, lofi, rock, chiptune...")
        self.texto.addAction(_ic("search", "tenue", 14), QLineEdit.LeadingPosition)
        self.texto.returnPressed.connect(lambda: self.buscar(self.texto.text()))
        fila.addWidget(self.texto, 1)
        b = _boton("Buscar", "sparkles", "secundario")
        b.clicked.connect(lambda: self.buscar(self.texto.text()))
        fila.addWidget(b)
        v.addLayout(fila)

        fila = QHBoxLayout()
        fila.setSpacing(6)
        for nombre, consulta in M.ESTADOS.items():
            c = QPushButton(nombre)
            c.setObjectName("chip")
            c.setCursor(Qt.PointingHandCursor)
            c.clicked.connect(lambda _=False, q=consulta: (self.texto.setText(q), self.buscar(q)))
            fila.addWidget(c)
        fila.addStretch()
        v.addLayout(fila)

        cuerpo = QHBoxLayout()
        self.lista = QListWidget()
        self.lista.setObjectName("lista_publicar")
        self.lista.currentRowChanged.connect(self._elegir)
        cuerpo.addWidget(self.lista, 3)

        detalle = QWidget()
        dv = QVBoxLayout(detalle)
        dv.setContentsMargins(6, 0, 0, 0)
        self.d_titulo = QLabel("Elige una canción")
        self.d_titulo.setObjectName("seccion")
        self.d_titulo.setWordWrap(True)
        dv.addWidget(self.d_titulo)
        self.d_info = QLabel("")
        self.d_info.setObjectName("tenue")
        self.d_info.setWordWrap(True)
        self.d_info.setTextFormat(Qt.RichText)
        self.d_info.setOpenExternalLinks(True)
        dv.addWidget(self.d_info)
        self.btn_oir = _boton("Escuchar", "play")
        self.btn_oir.clicked.connect(self._escuchar)
        self.btn_oir.setEnabled(False)
        dv.addWidget(self.btn_oir)
        self.barra = QProgressBar()
        self.barra.setTextVisible(False)
        self.barra.hide()
        dv.addWidget(self.barra)
        dv.addStretch()
        self.btn_usar = _boton("Usar esta canción", "check", "principal")
        self.btn_usar.setEnabled(False)
        self.btn_usar.clicked.connect(self._usar)
        dv.addWidget(self.btn_usar)
        cuerpo.addWidget(detalle, 2)
        v.addLayout(cuerpo, 1)

        self.estado = QLabel("Busca algo o elige un estado de ánimo.")
        self.estado.setObjectName("muy_tenue")
        self.estado.setWordWrap(True)
        v.addWidget(self.estado)
        pie = QLabel("Catálogo: Openverse (Jamendo, Freesound, Wikimedia). Solo se muestran "
                     "licencias que permiten monetizar: CC0, dominio público y CC BY (el crédito "
                     "se agrega solo al publicar).")
        pie.setObjectName("muy_tenue")
        pie.setWordWrap(True)
        v.addWidget(pie)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.6)
        self.player.setAudioOutput(self.audio)
        self.player.playbackStateChanged.connect(self._estado_player)

    # -- buscar ---------------------------------------------------------------
    def buscar(self, texto):
        self.estado.setText("Buscando...")
        self.lista.clear()
        respuesta = self.red.get(_pedido(M.url_busqueda(texto)))
        respuesta.finished.connect(lambda: self._resultados(respuesta))

    def _resultados(self, respuesta: QNetworkReply):
        respuesta.deleteLater()
        if respuesta.error() != QNetworkReply.NoError:
            codigo = respuesta.attribute(QNetworkRequest.HttpStatusCodeAttribute)
            self.estado.setText("Demasiadas búsquedas seguidas: espera un minuto." if codigo == 429
                                else f"No se pudo buscar: {respuesta.errorString()}")
            return
        try:
            self.resultados = M.leer_resultados(json.loads(bytes(respuesta.readAll())))
        except ValueError:
            self.estado.setText("La respuesta del catálogo no es válida. Intenta de nuevo.")
            return
        for m in self.resultados:
            item = QListWidgetItem(f"{m['titulo']}\n{m['autor']}  ·  {M.texto_licencia(m)}  ·  "
                                   f"{M.mmss(m['duracion_s'])}")
            self.lista.addItem(item)
        self.estado.setText(f"{len(self.resultados)} canciones." if self.resultados
                            else "Sin resultados. Prueba con otras palabras (en inglés).")

    def _elegir(self, fila):
        if not (0 <= fila < len(self.resultados)):
            return
        self.player.stop()
        m = self.resultados[fila]
        self.d_titulo.setText(m["titulo"])
        credito = "Requiere dar crédito (se agrega solo)." if M.requiere_atribucion(m) \
            else "No requiere crédito."
        enlace = f"<a href='{m['pagina']}'>Ver en {m['proveedor'] or 'la web'}</a>" if m["pagina"] else ""
        self.d_info.setText(f"de <b>{m['autor']}</b><br>Licencia: <b>{M.texto_licencia(m)}</b> · "
                            f"{credito}<br>Duración: {M.mmss(m['duracion_s'])}<br>{enlace}")
        self.btn_oir.setEnabled(True)
        self.btn_usar.setEnabled(True)

    def _escuchar(self):
        fila = self.lista.currentRow()
        if not (0 <= fila < len(self.resultados)):
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            return
        self.player.setSource(QUrl(self.resultados[fila]["url"]))
        self.player.play()

    def _estado_player(self, estado):
        si = estado == QMediaPlayer.PlayingState
        self.btn_oir.setText("Pausar" if si else "Escuchar")
        self.btn_oir.setIcon(_ic("pause" if si else "play"))

    # -- descargar ------------------------------------------------------------
    def _usar(self):
        fila = self.lista.currentRow()
        if not (0 <= fila < len(self.resultados)):
            return
        m = self.resultados[fila]
        self.player.stop()
        destino = M.carpeta_cache() / M.nombre_archivo(m)
        if destino.exists() and destino.stat().st_size > 10_000:      # ya estaba descargada
            self.elegida, self.archivo = m, destino
            self.accept()
            return
        self.btn_usar.setEnabled(False)
        self.barra.show()
        self.estado.setText("Descargando la canción...")
        self._destino = destino
        self._datos = bytearray()
        self._descarga = self.red.get(_pedido(m["url"]))
        self._descarga.readyRead.connect(lambda: self._datos.extend(bytes(self._descarga.readAll())))
        self._descarga.downloadProgress.connect(
            lambda r, t: (self.barra.setMaximum(max(t, 1)), self.barra.setValue(r)))
        self._descarga.finished.connect(lambda: self._descargada(m))

    def _descargada(self, m):
        r = self._descarga
        self._datos.extend(bytes(r.readAll()))
        r.deleteLater()
        self._descarga = None
        self.barra.hide()
        if r.error() != QNetworkReply.NoError or len(self._datos) < 10_000:
            self.estado.setText("No se pudo descargar esa canción. Prueba con otra.")
            self.btn_usar.setEnabled(True)
            return
        self._destino.write_bytes(bytes(self._datos))
        self.elegida, self.archivo = m, self._destino
        self.accept()

    def done(self, r):
        self.player.stop()
        if self._descarga:
            self._descarga.abort()
        super().done(r)
