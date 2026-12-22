"""
CLIPEADOR - App de escritorio - by QuttaDev

    python app.py

La ventana NO hace el trabajo pesado: se lo pide al Motor (motor.py) en un
hilo aparte. Si lo hiciera en el hilo principal, la ventana se congelaria
("No responde") mientras Whisper transcribe.
"""

import json
import os
import re
import shutil
import threading
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QRectF, QSettings, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QKeySequence,
                           QPainter, QPainterPath, QPixmap, QShortcut)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QtAudio
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
                               QProgressBar, QProgressDialog, QPushButton, QScrollArea, QSlider,
                               QSpinBox, QSplitter, QStackedWidget, QStyle, QStyledItemDelegate,
                               QSystemTrayIcon, QTextBrowser, QVBoxLayout, QWidget)

import actualizador
import ayuda
import ayuda_ui
import palabras_ui
import publicar_ui
from ayuda_ui import BotonAyuda
import editor
import gpu
import motor
import render
import tema
from motor import (APP_AUTOR, APP_NOMBRE, APP_VERSION, MODELOS_WHISPER, Cancelado,
                   ErrorClipeador, Motor, Opciones)


def recurso(nombre: str) -> str:
    # los recursos viajan junto al CODIGO (no dentro del .exe): se actualizan con el
    return str(Path(__file__).resolve().parent / "recursos" / nombre)


def abrir_en_explorador(ruta: Path):
    """Abre la carpeta y, en Windows, deja seleccionado el archivo."""
    if os.name == "nt" and ruta.is_file():
        subprocess.Popen(["explorer", "/select,", str(ruta)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta if ruta.is_dir() else ruta.parent)))


# ---------------------------------------------------------------------------
# Tema e iconos (ver tema.py)
# ---------------------------------------------------------------------------
TEMA: "tema.GestorTema | None" = None
_ICONOS: list = []   # (widget, nombre, rol, tam) para repintar al cambiar de tema


def ic(nombre, rol="texto2", tam=18) -> QIcon:
    return TEMA.icono(nombre, rol, tam) if TEMA else QIcon()


def con_icono(widget, nombre, rol="texto2", tam=18):
    """Pone un icono SVG al widget y lo recuerda para repintarlo si cambia el tema."""
    _ICONOS[:] = [x for x in _ICONOS if x[0] is not widget]    # si cambia, no duplicar
    _ICONOS.append((widget, nombre, rol, tam))
    widget.setIcon(ic(nombre, rol, tam))
    widget.setIconSize(QSize(tam, tam))
    return widget


def repintar_iconos():
    vivos = []
    for w, nombre, rol, tam in _ICONOS:
        try:
            w.setIcon(ic(nombre, rol, tam))
            vivos.append((w, nombre, rol, tam))
        except RuntimeError:      # el widget ya se cerro (por ejemplo, un dialogo)
            pass
    _ICONOS[:] = vivos


def boton(texto="", icono=None, nombre=None, rol=None, tip=None) -> QPushButton:
    b = QPushButton(f" {texto}" if texto and icono else texto)   # aire entre icono y texto
    if nombre:
        b.setObjectName(nombre)
    if icono:
        if rol is None:
            rol = "#FFFFFF" if nombre in ("principal", "enorme", "redondo") else "acento_texto" if nombre == "secundario" else "texto2"
        con_icono(b, icono, rol)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def pixmap_icono(nombre, rol="texto2", tam=16) -> QPixmap:
    return ic(nombre, rol, tam).pixmap(QSize(tam, tam))


class IconoLabel(QLabel):
    """Un QLabel que muestra un icono SVG y se repinta con el tema."""
    def __init__(self, nombre, rol="texto2", tam=16):
        super().__init__()
        self.nombre, self.rol, self.tam = nombre, rol, tam
        self.setFixedSize(tam, tam)
        self.repintar()
        if TEMA:
            TEMA.cambio.connect(self.repintar)

    def poner(self, nombre, rol=None):
        self.nombre, self.rol = nombre, rol or self.rol
        self.repintar()

    def repintar(self):
        try:
            self.setPixmap(pixmap_icono(self.nombre, self.rol, self.tam))
        except RuntimeError:
            pass


# ---------------------------------------------------------------------------
# Trabajador: corre el Motor en otro hilo y avisa a la ventana con senales
# ---------------------------------------------------------------------------
class Trabajador(QObject):
    progreso = Signal(float, str)
    terminado = Signal(str)
    fallo = Signal(str)
    cancelado = Signal()

    def __init__(self, opciones: Opciones):
        super().__init__()
        self.opciones = opciones
        self.motor = None

    def correr(self):
        try:
            self.motor = Motor(self.opciones, progreso=self.progreso.emit)
            carpeta = self.motor.ejecutar()
            self.terminado.emit(str(carpeta))
        except Cancelado:
            self.cancelado.emit()
        except ErrorClipeador as e:
            self.fallo.emit(str(e))
        except Exception as e:  # cualquier error inesperado tambien se muestra
            self.fallo.emit(f"Error inesperado: {type(e).__name__}: {e}")

    def cancelar(self):
        if self.motor:
            self.motor.cancelar()


class TareaFondo(QObject):
    """Corre cualquier funcion en otro hilo (para re-renderizar sin congelar la ventana)."""
    progreso = Signal(int, int, str)
    terminado = Signal()
    fallo = Signal(str)

    def __init__(self, funcion):
        super().__init__()
        self.funcion = funcion

    def correr(self):
        try:
            self.funcion(self.progreso.emit)
            self.terminado.emit()
        except Exception as e:
            self.fallo.emit(str(e))


def panel() -> QFrame:
    f = QFrame()
    f.setObjectName("panel")
    return f


def etiqueta(texto, nombre=None):
    l = QLabel(texto)
    if nombre:
        l.setObjectName(nombre)
    return l


def separador() -> QFrame:
    f = QFrame()
    f.setObjectName("separador")
    return f


def subseccion(texto) -> QLabel:
    l = etiqueta(texto, "subseccion")
    l.setContentsMargins(14, 0, 0, 0)
    return l


def fila_ajuste(titulo, control, clave=None, detalle=None) -> QWidget:
    """Una fila de ajustes: nombre a la izquierda y su control a la derecha.
    detalle = texto gris debajo del nombre (puede ser un QLabel que cambia solo)."""
    w = QWidget()
    w.setObjectName("fila_ajuste")
    h = QHBoxLayout(w)
    h.setContentsMargins(14, 8, 12, 8)
    h.setSpacing(6)
    col = QVBoxLayout()
    col.setSpacing(1)
    arriba = QHBoxLayout()
    arriba.setSpacing(5)
    arriba.addWidget(etiqueta(titulo))
    if clave:
        arriba.addWidget(BotonAyuda(clave))
        control.setToolTip(control.toolTip() or ayuda.OPCIONES[clave]["corto"])
    arriba.addStretch()
    col.addLayout(arriba)
    if detalle is not None:
        d = detalle if isinstance(detalle, QLabel) else etiqueta(detalle, "muy_tenue")
        d.setWordWrap(True)
        col.addWidget(d)
    h.addLayout(col, 1)
    h.addSpacing(10)
    h.addWidget(control, 0, Qt.AlignVCenter)
    return w


def grupo(*filas) -> QFrame:
    """Tarjeta con filas separadas por una linea fina."""
    g = QFrame()
    g.setObjectName("grupo")
    v = QVBoxLayout(g)
    v.setContentsMargins(0, 3, 0, 3)
    v.setSpacing(0)
    for i, f in enumerate(filas):
        if i:
            raya = QWidget()
            h = QHBoxLayout(raya)
            h.setContentsMargins(14, 0, 0, 0)
            h.addWidget(separador())
            v.addWidget(raya)
            f.raya = raya             # si la fila se esconde, su linea tambien
        v.addWidget(f)
    return g


def nombre_proyecto(ruta: Path) -> str:
    """'2026-12-21_2240 - Mi directo' -> 'Mi directo  ·  21 dic'"""
    m = re.match(r"\d{4}-(\d\d)-(\d\d)_\d{4} - (.+)", ruta.name)
    if not m:
        return ruta.name
    mes = "ene feb mar abr may jun jul ago sep oct nov dic".split()[(int(m.group(1)) - 1) % 12]
    return f"{m.group(3)}  ·  {int(m.group(2))} {mes}"


# ---------------------------------------------------------------------------
# Tarjeta de clip en la galeria (se dibuja a mano: miniatura, titulo, datos, puntaje)
# ---------------------------------------------------------------------------
class TarjetaClip(QStyledItemDelegate):
    """Tarjeta de cada clip. El marcador (arriba a la derecha) se puede tocar directo."""
    ALTO = 88
    marcar = Signal(int)

    @staticmethod
    def zona_marca(rect) -> QRectF:
        r = rect.adjusted(4, 4, -4, -4)
        return QRectF(r.right() - 34, r.y() + 4, 32, 32)

    def editorEvent(self, ev, modelo, opcion, indice):
        if ev.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick) \
                and ev.button() == Qt.LeftButton and self.zona_marca(opcion.rect).contains(ev.position()):
            if ev.type() == QEvent.MouseButtonRelease:
                self.marcar.emit(indice.row())
            return True             # el clic en el marcador no cambia el clip seleccionado
        return super().editorEvent(ev, modelo, opcion, indice)

    def sizeHint(self, opcion, indice):
        return QSize(opcion.rect.width(), self.ALTO)

    def paint(self, p: QPainter, opcion, indice):
        c = TEMA.colores if TEMA else tema.OSCURO
        d = indice.data(Qt.UserRole) or {}
        r = opcion.rect.adjusted(4, 4, -4, -4)
        seleccionado = bool(opcion.state & QStyle.State_Selected)
        encima = bool(opcion.state & QStyle.State_MouseOver)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)

        # fondo de la tarjeta (solo si esta elegida o el mouse encima: lista limpia)
        if seleccionado or encima:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["seleccion"] if seleccionado else c["superficie2"]))
            p.drawRoundedRect(QRectF(r), 11, 11)

        # miniatura vertical con esquinas redondeadas
        mini = QRectF(r.x() + 7, r.y() + 6, 40, r.height() - 12)
        ruta = QPainterPath()
        ruta.addRoundedRect(mini, 8, 8)
        p.setClipPath(ruta)
        p.fillRect(mini, QColor(c["video"]))
        pix = d.get("pixmap")
        if pix and not pix.isNull():
            esc = pix.scaled(mini.size().toSize(), Qt.KeepAspectRatioByExpanding,
                             Qt.SmoothTransformation)
            p.drawPixmap(int(mini.x() - (esc.width() - mini.width()) / 2),
                         int(mini.y() - (esc.height() - mini.height()) / 2), esc)
        p.setClipping(False)

        x = int(mini.right()) + 12
        # el tema define la letra en PIXELES (13px), asi que aqui tambien usamos pixeles;
        # pointSizeF() devolveria -1 y la letra saldria diminuta
        f = QFont(opcion.font)

        def linea(texto, y, tam, peso, color, ancho):
            f.setPixelSize(tam)
            f.setWeight(peso)
            p.setFont(f)
            p.setPen(QColor(c[color]))
            p.drawText(x, r.y() + y, p.fontMetrics().elidedText(texto, Qt.ElideRight, int(ancho)))
        ancho = r.right() - x - 10
        linea(d.get("titulo", ""), 24, 14, QFont.DemiBold, "texto", ancho - 26)
        linea(d.get("frase", ""), 43, 12, QFont.Normal, "texto2", ancho)
        # duracion y puntaje, en una sola linea
        linea(d.get("sub", ""), 63, 12, QFont.Normal, "tenue", ancho)
        x += p.fontMetrics().horizontalAdvance(d.get("sub", "")) + 10
        p.drawPixmap(x, r.y() + 52, pixmap_icono("star", "acento_texto", 13))
        x += 17
        linea(f"{d.get('puntaje', 0):.0f}", 63, 12, QFont.DemiBold, "acento_texto", 60)

        # marcador: lleno si es un clip "bueno"; contorno solo al pasar el mouse
        zona = self.zona_marca(opcion.rect)
        if d.get("marcado"):
            p.drawPixmap(int(zona.x() + 6), int(zona.y() + 6), pixmap_icono("bookmark-lleno", "acento", 18))
        elif encima or seleccionado:
            p.drawPixmap(int(zona.x() + 6), int(zona.y() + 6), pixmap_icono("bookmark", "tenue", 18))
        p.restore()


# ---------------------------------------------------------------------------
# Aviso de actualizacion
# ---------------------------------------------------------------------------
class DialogoActualizacion(QDialog):
    def __init__(self, act: "actualizador.Actualizador", info: dict, parent):
        super().__init__(parent)
        self.act, self.info, self.ventana = act, info, parent
        self.setWindowTitle("Actualización disponible")
        self.resize(560, 480)
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 22, 24, 20)
        v.setSpacing(12)
        fila = QHBoxLayout()
        fila.setSpacing(12)
        fila.addWidget(IconoLabel("gift", "acento", 28))
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(etiqueta(f"Nueva versión {info['version']} disponible", "titulo"))
        mb = info.get("tamano", 0) / 1048576
        if info.get("tipo") == "codigo":
            detalle = f"Descarga pequeña: {mb:.1f} MB (solo los cambios)"
        else:
            detalle = f"Descarga completa: {mb:.0f} MB"
        col.addWidget(etiqueta(f"Tienes la versión {APP_VERSION}  ·  {detalle}", "tenue"))
        fila.addLayout(col, 1)
        v.addLayout(fila)
        v.addWidget(subseccion("Novedades"))
        notas = QTextBrowser()
        notas.setOpenExternalLinks(True)
        notas.setMarkdown(info["notas"] or "_Sin notas._")
        v.addWidget(notas, 1)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setTextVisible(False)
        self.barra.hide()
        v.addWidget(self.barra)
        self.lbl = etiqueta("", "tenue")
        v.addWidget(self.lbl)

        fila = QHBoxLayout()
        self.btn_omitir = boton("Omitir esta versión", nombre="plano")
        self.btn_omitir.clicked.connect(self._omitir)
        fila.addWidget(self.btn_omitir)
        fila.addStretch()
        self.btn_luego = boton("Más tarde")
        self.btn_luego.clicked.connect(self._cerrar)
        fila.addWidget(self.btn_luego)
        self.btn_ok = boton("Actualizar ahora", "download", "principal")
        self.btn_ok.clicked.connect(self._actualizar)
        fila.addWidget(self.btn_ok)
        v.addLayout(fila)

        act.progreso.connect(self._progreso)
        act.error.connect(self._error)
        act.listo_para_instalar.connect(self._instalar)

    def _omitir(self):
        self.ventana.ajustes.setValue("omitir_version", self.info["version"])
        self.reject()

    def _cerrar(self):
        self.act.cancelar()
        self.reject()

    def _actualizar(self):
        if actualizador.modo_instalacion() == "codigo":
            QDesktopServices.openUrl(QUrl(actualizador.URL_RELEASES))
            self.lbl.setText("Estás usando el código fuente: actualiza con  git pull")
            return
        if self.ventana.hilo:
            QMessageBox.information(self, APP_NOMBRE, "Espera a que terminen de generarse los "
                                                      "clips antes de actualizar.")
            return
        self.btn_ok.setEnabled(False)
        self.btn_omitir.setEnabled(False)
        self.btn_luego.setText("Cancelar")
        self.barra.show()
        self.lbl.setText("Descargando...")
        self.act.descargar()

    def _progreso(self, recibido, total):
        if total > 0:
            self.barra.setValue(int(recibido * 1000 / total))
            self.lbl.setText(f"Descargando... {recibido / 1048576:.0f} de {total / 1048576:.0f} MB")

    def _error(self, msg):
        self.barra.hide()
        self.lbl.setText("")
        self.btn_ok.setEnabled(True)
        self.btn_omitir.setEnabled(True)
        self.btn_luego.setText("Más tarde")
        QMessageBox.warning(self, APP_NOMBRE, msg)

    def _instalar(self):
        self.lbl.setText("Reiniciando con la versión nueva..." if self.info.get("tipo") == "codigo"
                         else "Instalando... la app se cerrará y volverá a abrir sola.")
        QApplication.processEvents()
        try:
            self.act.instalar()
        except Exception as e:
            self._error(f"No se pudo iniciar la actualización: {e}")
            return
        self.ventana.cerrar_para_actualizar()


# ---------------------------------------------------------------------------
# Ventana principal
# ---------------------------------------------------------------------------
class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NOMBRE} · by {APP_AUTOR}")
        self.setWindowIcon(QIcon(recurso("icono.png")))
        self.resize(1080, 740)
        self.setMinimumSize(860, 600)
        self.ajustes = QSettings(APP_AUTOR, APP_NOMBRE)
        self.hilo = None
        self.trabajador = None
        self.proyecto_actual: Path | None = None
        self.datos_proyecto: dict = {}
        self.info_gpu = None

        raiz = QWidget()
        raiz.setObjectName("raiz")
        self.setCentralWidget(raiz)
        v = QVBoxLayout(raiz)
        v.setContentsMargins(16, 12, 16, 14)
        v.setSpacing(12)
        v.addLayout(self._encabezado())

        # Dos pantallas: primero creas, despues revisas. Una cosa a la vez.
        self.pantallas = QStackedWidget()
        self.pantallas.addWidget(self._pantalla_crear())
        clips = QSplitter(Qt.Horizontal)
        clips.addWidget(self._panel_galeria())
        clips.addWidget(self._panel_reproductor())
        clips.setSizes([330, 700])
        clips.setHandleWidth(12)
        clips.setStretchFactor(1, 1)
        clips.setChildrenCollapsible(False)
        self.pantallas.addWidget(clips)
        v.addWidget(self.pantallas, 1)
        v.addWidget(self._panel_progreso())     # visible en las dos pantallas mientras trabaja

        self._cargar_ajustes()
        self._refrescar_historial()
        if TEMA:
            TEMA.cambio.connect(self._tema_cambio)

        self.actualizador = actualizador.Actualizador(self)
        self.actualizador.hay_actualizacion.connect(self._hay_actualizacion)
        self.actualizador.al_dia.connect(lambda: QMessageBox.information(
            self, APP_NOMBRE, f"Ya tienes la última versión ({APP_VERSION})."))
        self.actualizador.error.connect(self._error_actualizacion)
        if "--sin-actualizar" not in sys.argv:
            QTimer.singleShot(2500, self.actualizador.buscar)
        self._para_actualizar = False
        QTimer.singleShot(0, self._revisar_gpu)
        # descripciones iniciales (las de abajo de Modelo y Formato)
        self.desc_modelo.setText(ayuda.MODELOS.get(self.modelo.currentText(), ""))
        self.desc_formato.setText(ayuda.FORMATOS.get(self.formato.currentData(), ""))
        self._icono_notif()
        if self._notif_activas():
            self._preparar_bandeja()
        primera_vez = not self.ajustes.value("bienvenida_vista")
        if primera_vez and not {"--sin-bienvenida", "--captura"} & set(sys.argv):
            QTimer.singleShot(700, self._bienvenida)

    # -----------------------------------------------------------------------
    # Notificaciones (solo si el usuario las permite)
    # -----------------------------------------------------------------------
    def _notif_activas(self) -> bool:
        return self.ajustes.value("notificaciones") == "si"

    def _preparar_bandeja(self):
        """El icono junto al reloj de Windows: es lo que permite mandar avisos."""
        if getattr(self, "bandeja", None) or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.bandeja = QSystemTrayIcon(QIcon(recurso("icono.png")), self)
        self.bandeja.setToolTip(f"{APP_NOMBRE} · by {APP_AUTOR}")
        menu = QMenu(self)
        menu.addAction("Abrir Clipeador", self._traer_al_frente)
        menu.addAction("Salir", self.close)
        self.bandeja.setContextMenu(menu)
        self.bandeja.messageClicked.connect(self._traer_al_frente)
        self.bandeja.activated.connect(
            lambda razon: razon == QSystemTrayIcon.Trigger and self._traer_al_frente())
        self.bandeja.show()

    def _traer_al_frente(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def notificar(self, titulo, texto, error=False, siempre=False):
        """Aviso de Windows. Solo si el usuario lo permitio y NO esta viendo la app."""
        if not self._notif_activas() or (self.isActiveWindow() and not siempre):
            return
        self._preparar_bandeja()
        if getattr(self, "bandeja", None):
            self.bandeja.showMessage(titulo, texto,
                                     QSystemTrayIcon.Warning if error else QIcon(recurso("icono.png")),
                                     8000)

    def _preguntar_notificaciones(self):
        """La primera vez que generas clips: pedir permiso (no se activan sin preguntar)."""
        if self.ajustes.value("notificaciones") in ("si", "no"):
            return
        caja = QMessageBox(self)
        caja.setWindowTitle("Notificaciones")
        caja.setIconPixmap(pixmap_icono("bell", "acento", 40))
        caja.setText("<b>¿Quieres que te avise cuando tus clips estén listos?</b>")
        caja.setInformativeText("Así puedes hacer otras cosas mientras Clipeador trabaja. "
                                "Te llegará un aviso de Windows al terminar.\n\n"
                                "Puedes cambiarlo cuando quieras en el menú ··· de arriba.")
        si = caja.addButton("Sí, avísame", QMessageBox.AcceptRole)
        caja.addButton("No, gracias", QMessageBox.RejectRole)
        caja.exec()
        self.ajustes.setValue("notificaciones", "si" if caja.clickedButton() is si else "no")
        if self._notif_activas():
            self._preparar_bandeja()
        self._icono_notif()

    def _alternar_notificaciones(self):
        activar = not self._notif_activas()
        self.ajustes.setValue("notificaciones", "si" if activar else "no")
        self._icono_notif()
        if activar:
            self._preparar_bandeja()
            self.notificar("Notificaciones activadas",
                           "Así te avisaremos cuando tus clips estén listos.", siempre=True)
        elif getattr(self, "bandeja", None):
            self.bandeja.hide()
            self.bandeja = None
        self._estado("Notificaciones " + ("activadas." if activar else "desactivadas."))

    def _icono_notif(self):
        activas = self._notif_activas()
        self.acc_notif.setIcon(ic("bell" if activas else "bell-off", "texto2", 16))
        self.acc_notif.setText("Avisarme al terminar: " + ("sí" if activas else "no"))

    def _bienvenida(self):
        ayuda_ui.Bienvenida(self).exec()
        self.ajustes.setValue("bienvenida_vista", 1)

    def _guia(self, seccion=0):
        ayuda_ui.Guia(self, seccion).exec()

    def _tema_cambio(self):
        repintar_iconos()
        self._icono_tema()
        self._icono_notif()
        self.lista.viewport().update()

    # -----------------------------------------------------------------------
    # Estado (texto bajo la barra de progreso)
    # -----------------------------------------------------------------------
    def _estado(self, texto, tipo=""):
        self.estado.setText(texto)
        self.estado.setObjectName({"ok": "estado_ok", "error": "estado_error"}.get(tipo, "tenue"))
        self.estado.style().unpolish(self.estado)
        self.estado.style().polish(self.estado)
        if hasattr(self, "progreso"):
            self.progreso.show()
            self.btn_detalles.setVisible(bool(self.registro.toPlainText()) or self.hilo is not None)
            if not self.hilo:
                self._ocultar_estado.start()    # un aviso suelto se quita solo

    # -----------------------------------------------------------------------
    # GPU NVIDIA
    # -----------------------------------------------------------------------
    def _revisar_gpu(self):
        self.info_gpu = gpu.info_gpu()
        if not self.info_gpu:
            self.lbl_gpu.setText("No se detectó una NVIDIA: se usa el procesador")
            return
        nombre = self.info_gpu["nombre"].replace("NVIDIA GeForce ", "")
        if gpu.instalada():
            self.lbl_gpu.setText(f"{nombre} · lista")
            self.lbl_gpu.setObjectName("acento")
            self.chk_gpu.show()
            self.btn_gpu.hide()
        else:
            self.lbl_gpu.setText(f"{nombre} detectada: actívala para ir más rápido")
            self.btn_gpu.show()
        self.lbl_gpu.style().unpolish(self.lbl_gpu)
        self.lbl_gpu.style().polish(self.lbl_gpu)

    def _activar_gpu(self):
        problema = gpu.problema_driver(self.info_gpu or {})
        if problema:
            QMessageBox.warning(self, APP_NOMBRE, problema)
            return
        if self.hilo:
            QMessageBox.information(self, APP_NOMBRE, "Espera a que terminen los clips actuales.")
            return
        total_gb = gpu.TAMANO_TOTAL / 1024 ** 3
        if QMessageBox.question(
                self, "Activar GPU",
                f"Se descargarán {total_gb:.1f} GB de librerías oficiales de NVIDIA "
                "(cuBLAS 12 y cuDNN 9) desde PyPI.\n\n"
                "Solo se hace una vez y después la transcripción será varias veces más rápida.\n"
                "Necesitas ~4 GB libres en disco. ¿Continuar?") != QMessageBox.Yes:
            return
        self._gpu_cancelar = threading.Event()
        self._gpu_dialogo = QProgressDialog("Preparando descarga...", "Cancelar", 0, 100, self)
        self._gpu_dialogo.setWindowTitle("Activando GPU")
        self._gpu_dialogo.setWindowModality(Qt.WindowModal)
        self._gpu_dialogo.setMinimumDuration(0)
        self._gpu_dialogo.setMinimumWidth(420)
        self._gpu_dialogo.canceled.connect(self._gpu_cancelar.set)
        self._gpu_hilo = QThread(self)
        self._gpu_tarea = TareaFondo(lambda avisar: gpu.instalar(avisar, self._gpu_cancelar))
        self._gpu_tarea.moveToThread(self._gpu_hilo)
        self._gpu_hilo.started.connect(self._gpu_tarea.correr)
        self._gpu_tarea.progreso.connect(self._gpu_progreso)
        self._gpu_tarea.terminado.connect(self._gpu_fin)
        self._gpu_tarea.fallo.connect(self._gpu_fin)
        self._gpu_hilo.start()

    def _gpu_progreso(self, hecho_mb, total_mb, msg):
        self._gpu_dialogo.setMaximum(total_mb)
        self._gpu_dialogo.setValue(min(hecho_mb, total_mb - 1))
        self._gpu_dialogo.setLabelText(f"{msg}\n{hecho_mb} de {total_mb} MB")

    def _gpu_fin(self, error: str = ""):
        self._gpu_hilo.quit()
        self._gpu_hilo.wait()
        self._gpu_dialogo.close()
        self._gpu_hilo = self._gpu_tarea = None
        cancelado = self._gpu_cancelar.is_set()
        self._revisar_gpu()
        if cancelado:
            self._estado("Activación de GPU cancelada (lo descargado se reutiliza si reintentas).")
        elif error:
            QMessageBox.warning(self, APP_NOMBRE, f"No se pudo activar la GPU:\n{error}")
        else:
            msg = "¡GPU activada! Ahora Whisper usará tu tarjeta NVIDIA."
            self.notificar("GPU activada", "Whisper ya puede usar tu tarjeta NVIDIA.")
            if self.modelo.currentText() in ("tiny", "base", "small"):
                if QMessageBox.question(
                        self, APP_NOMBRE, msg + "\n\nCon GPU puedes usar el modelo "
                        "'large-v3-turbo', mucho más preciso y aun así rápido. ¿Cambiar a ese?"
                ) == QMessageBox.Yes:
                    self.modelo.setCurrentText("large-v3-turbo")
            else:
                QMessageBox.information(self, APP_NOMBRE, msg)

    # -----------------------------------------------------------------------
    # Actualizaciones
    # -----------------------------------------------------------------------
    def _hay_actualizacion(self, info):
        manual = self.actualizador._manual
        if not manual and self.ajustes.value("omitir_version") == info["version"]:
            return
        self.btn_update.setText(f" Actualizar a v{info['version']}")
        self.btn_update.setObjectName("secundario")
        _ICONOS.append((self.btn_update, "circle-arrow-up", "acento_texto", 18))
        self.btn_update.setIcon(ic("circle-arrow-up", "acento_texto"))
        self.btn_update.show()
        self.btn_update.style().unpolish(self.btn_update)
        self.btn_update.style().polish(self.btn_update)
        self.notificar(f"Clipeador {info['version']} disponible", "Abre la app para actualizar.")
        dlg = DialogoActualizacion(self.actualizador, info, self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)  # al cerrarse se desconecta de las senales
        dlg.exec()

    def _error_actualizacion(self, msg):
        if not any(isinstance(w, DialogoActualizacion) and w.isVisible()
                   for w in QApplication.topLevelWidgets()):
            QMessageBox.warning(self, APP_NOMBRE, msg)

    def cerrar_para_actualizar(self):
        self._para_actualizar = True
        self._guardar_ajustes()
        QApplication.quit()

    # -----------------------------------------------------------------------
    # Encabezado
    # -----------------------------------------------------------------------
    def _encabezado(self):
        """Logo | [ Crear | Mis clips ] | menu. Todo lo demas vive dentro del menu."""
        izq, der = QHBoxLayout(), QHBoxLayout()
        izq.setSpacing(9)
        logo = QLabel()
        logo.setPixmap(QPixmap(recurso("logo_128.png")).scaled(
            28, 28, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        izq.addWidget(logo)
        izq.addWidget(etiqueta(APP_NOMBRE, "seccion"))
        izq.addStretch()

        marco = QFrame()
        marco.setObjectName("segmentos")
        s = QHBoxLayout(marco)
        s.setContentsMargins(3, 3, 3, 3)
        s.setSpacing(2)
        self.segmentos = []
        for i, texto in enumerate(("Crear", "Mis clips")):
            b = boton(texto, nombre="segmento")
            b.setFocusPolicy(Qt.NoFocus)
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=i: self._ir_a(k))
            s.addWidget(b)
            self.segmentos.append(b)
        self.segmentos[0].setChecked(True)

        der.setSpacing(6)
        der.addStretch()
        self.btn_update = boton("Actualizar", nombre="secundario")   # aparece solo si hay version nueva
        self.btn_update.clicked.connect(lambda: self.actualizador.buscar(manual=True))
        self.btn_update.hide()
        der.addWidget(self.btn_update)
        self.btn_ayuda = boton("", "circle-help", "plano", tip="Ayuda")
        menu = QMenu(self)
        menu.addAction(ic("sparkles", "texto2", 16), "Primeros pasos", self._bienvenida)
        menu.addAction(ic("book-open", "texto2", 16), "Guía completa", lambda: self._guia(0))
        menu.addSeparator()
        for i, (icono_g, titulo_g, _) in enumerate(ayuda.GUIA[1:], 1):
            menu.addAction(ic(icono_g, "texto2", 16), titulo_g, lambda _=False, k=i: self._guia(k))
        self.btn_ayuda.setMenu(menu)
        der.addWidget(self.btn_ayuda)

        self.btn_menu = boton("", "ellipsis", "plano", tip="Más opciones")
        menu = QMenu(self)
        self.menu_tema = menu.addMenu("Apariencia")
        for modo, texto, icono_m in (("sistema", "Igual que Windows", "monitor"),
                                      ("claro", "Claro", "sun"), ("oscuro", "Oscuro", "moon")):
            accion = self.menu_tema.addAction(texto)
            accion.setData((modo, icono_m))
            accion.triggered.connect(lambda _=False, m=modo: self._poner_tema(m))
        self.acc_notif = menu.addAction("Avisarme al terminar", self._alternar_notificaciones)
        menu.addSeparator()
        menu.addAction(ic("folder-open", "texto2", 16), "Abrir carpeta de clips",
                       lambda: abrir_en_explorador(self._carpeta_salida()))
        menu.addAction(ic("refresh-cw", "texto2", 16), "Buscar actualizaciones",
                       lambda: self.actualizador.buscar(manual=True))
        menu.addSeparator()
        menu.addAction(f"{APP_NOMBRE} {APP_VERSION} · by {APP_AUTOR}").setEnabled(False)
        self.btn_menu.setMenu(menu)
        der.addWidget(self.btn_menu)
        self._icono_tema()

        h = QHBoxLayout()
        h.addLayout(izq, 1)
        h.addWidget(marco)
        h.addLayout(der, 1)
        return h

    def _ir_a(self, pantalla: int):
        """0 = Crear, 1 = Mis clips"""
        for i, b in enumerate(self.segmentos):
            b.setChecked(i == pantalla)
        self.pantallas.setCurrentIndex(pantalla)
        if pantalla == 0:
            self.player.pause()

    def _poner_tema(self, modo):
        self.ajustes.setValue("tema", modo)
        if TEMA:
            TEMA.poner_modo(modo)

    def _icono_tema(self):
        if not TEMA:
            return
        nombre = {"sistema": "monitor", "claro": "sun", "oscuro": "moon"}[TEMA.modo]
        self.menu_tema.setIcon(ic(nombre, "texto2", 16))
        for a in self.menu_tema.actions():
            modo, icono_m = a.data()
            a.setIcon(ic(icono_m, "acento_texto" if modo == TEMA.modo else "texto2", 16))

    # -----------------------------------------------------------------------
    # Pantalla 1: crear
    # -----------------------------------------------------------------------
    def _pantalla_crear(self):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # OJO: siempre con selector (#nombre). Un "background: transparent" sin selector
        # se hereda a TODOS los hijos y borra el fondo de botones y campos.
        area.setObjectName("area_crear")
        area.viewport().setObjectName("vista_crear")
        area.setStyleSheet("#area_crear, #vista_crear, #hoja_crear, #columna_crear "
                           "{ background: transparent; }")
        hoja = QWidget()
        hoja.setObjectName("hoja_crear")
        area.setWidget(hoja)
        centro = QHBoxLayout(hoja)
        centro.setContentsMargins(0, 0, 0, 0)
        columna = QWidget()
        columna.setObjectName("columna_crear")
        columna.setMaximumWidth(540)
        centro.addStretch(1)
        centro.addWidget(columna, 100)
        centro.addStretch(1)
        v = QVBoxLayout(columna)
        v.setContentsMargins(4, 14, 4, 14)
        v.setSpacing(9)

        v.addWidget(etiqueta("Crea tus clips", "grande"), 0, Qt.AlignHCenter)
        d = etiqueta("Pega el link de tu directo de YouTube, Twitch o Kick.", "tenue")
        v.addWidget(d, 0, Qt.AlignHCenter)
        v.addSpacing(6)
        self.entrada = QLineEdit()
        self.entrada.setObjectName("entrada")
        self.entrada.setPlaceholderText("Pega el link aquí")
        self.entrada.setClearButtonEnabled(True)
        self._accion_link = self.entrada.addAction(ic("link", "tenue", 16), QLineEdit.LeadingPosition)
        _ICONOS.append((self._accion_link, "link", "tenue", 16))
        self.entrada.returnPressed.connect(self.generar)
        v.addWidget(self.entrada)
        b = boton("o abre un video de tu PC", "folder-open", "enlace", rol="acento_texto")
        b.clicked.connect(self._elegir_archivo)
        v.addWidget(b, 0, Qt.AlignHCenter)
        v.addSpacing(2)

        # --- lo basico: lo que todos entienden ---
        self.n_clips = QSpinBox(minimum=1, maximum=30, value=5)
        self.n_clips.setFixedWidth(118)
        self.duracion = QSpinBox(minimum=10, maximum=180, value=45, singleStep=5, suffix=" s")
        self.duracion.setFixedWidth(118)
        self.formato = QComboBox()
        for clave, texto in (("camara", "Cámara y juego"), ("completo", "Solo juego"),
                             ("horizontal", "Horizontal")):
            self.formato.addItem(texto, clave)
        self.formato.setFixedWidth(160)
        self.desc_formato = etiqueta("", "muy_tenue")
        self.formato.currentIndexChanged.connect(lambda *_: self.desc_formato.setText(
            ayuda.FORMATOS.get(self.formato.currentData(), "")))
        self.subtitulos = QCheckBox()
        self.subtitulos.setAccessibleName("Subtítulos automáticos")
        self.pista = QComboBox()
        self.pista.setFixedWidth(160)
        self.pista.setToolTip("Si grabaste con OBS usando pistas separadas, elige la pista donde\n"
                              "SOLO está tu micrófono. El clip final usa la pista 1 (mezcla completa).")
        # solo aparece si el archivo tiene varias pistas de audio
        self.lbl_pista = fila_ajuste("Pista de tu voz", self.pista, "pista",
                                     "La que tiene solo tu micrófono")
        v.addWidget(grupo(
            fila_ajuste("Cuántos clips", self.n_clips),
            fila_ajuste("Duración de cada uno", self.duracion, None, "Entre 20 y 35 s suele funcionar mejor"),
            fila_ajuste("Formato", self.formato, None, self.desc_formato),
            fila_ajuste("Subtítulos automáticos", self.subtitulos),
            self.lbl_pista))
        self.lbl_pista.hide()
        self.lbl_pista.raya.hide()
        self.pista.hide()
        self._timer_pistas = QTimer(self, singleShot=True, interval=400)
        self._timer_pistas.timeout.connect(self._revisar_pistas)
        self.entrada.textChanged.connect(lambda *_: self._timer_pistas.start())

        self.btn_generar = boton("Crear clips", "sparkles", "enorme")
        self.btn_generar.clicked.connect(self.generar)
        v.addSpacing(3)
        v.addWidget(self.btn_generar)

        # --- lo demas, escondido hasta que lo busques ---
        self.btn_avanzado = boton("Más opciones", "chevron-right", "enlace", rol="acento_texto")
        self.btn_avanzado.clicked.connect(lambda: self._mostrar_avanzado(self.avanzado.isHidden()))
        v.addWidget(self.btn_avanzado, 0, Qt.AlignHCenter)
        self.avanzado = self._opciones_avanzadas()
        self.avanzado.hide()
        v.addWidget(self.avanzado)
        v.addStretch()
        self.area_crear = area
        return area

    def _mostrar_avanzado(self, si: bool):
        self.avanzado.setVisible(si)
        self.btn_avanzado.setText(" Menos opciones" if si else " Más opciones")
        con_icono(self.btn_avanzado, "chevron-down" if si else "chevron-right", "acento_texto")
        if si:                          # llevar la vista a lo que se acaba de abrir
            QTimer.singleShot(30, lambda: self.area_crear.ensureWidgetVisible(self.avanzado, 0, 0))

    def _opciones_avanzadas(self):
        w = QWidget()
        w.setObjectName("avanzado")
        w.setStyleSheet("#avanzado { background: transparent; }")
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(7)

        # --- IA ---
        self.modelo = QComboBox()
        self.modelo.addItems(MODELOS_WHISPER)
        self.modelo.setFixedWidth(160)
        self.desc_modelo = etiqueta("", "muy_tenue")
        self.modelo.currentTextChanged.connect(
            lambda m: self.desc_modelo.setText(ayuda.MODELOS.get(m, "")))
        self.idioma = QComboBox()
        for codigo, nombre in (("es", "Español"), ("en", "Inglés"), ("pt", "Portugués")):
            self.idioma.addItem(nombre, codigo)
        self.idioma.setFixedWidth(160)
        self.subs_precisos = QCheckBox()
        self.subs_precisos.setAccessibleName("Subtítulos precisos")
        self.btn_palabras = boton("Elegir")
        self.btn_palabras.clicked.connect(self._palabras)

        gpu_w = QWidget()
        fila = QHBoxLayout(gpu_w)
        fila.setContentsMargins(0, 0, 0, 0)
        self.chk_gpu = QCheckBox()
        self.chk_gpu.setAccessibleName("Usar la tarjeta de video")
        self.chk_gpu.setChecked(True)
        self.chk_gpu.hide()
        fila.addWidget(self.chk_gpu)
        self.btn_gpu = boton("Activar", "zap", "secundario",
                             tip="Descarga las librerías oficiales de NVIDIA (cuBLAS y cuDNN)\n"
                                 "para que Whisper use tu tarjeta. Solo se hace una vez.")
        self.btn_gpu.clicked.connect(self._activar_gpu)
        self.btn_gpu.hide()
        fila.addWidget(self.btn_gpu)
        self.lbl_gpu = etiqueta("Revisando tarjeta de video...", "muy_tenue")
        v.addWidget(subseccion("Inteligencia artificial"))
        v.addWidget(grupo(
            fila_ajuste("Modelo", self.modelo, "modelo", self.desc_modelo),
            fila_ajuste("Idioma", self.idioma, "idioma"),
            fila_ajuste("Usar tarjeta de video", gpu_w, "gpu", self.lbl_gpu),
            fila_ajuste("Subtítulos precisos", self.subs_precisos, "subs_precisos",
                        "Vuelve a escuchar cada clip con un modelo mejor"),
            fila_ajuste("Palabras clave", self.btn_palabras, "palabras_clave",
                        "Lo que dices cuando pasa algo bueno")))
        self._texto_palabras()

        # --- filtros ---
        self.filtrar = QCheckBox()
        self.filtrar.setAccessibleName("Ignorar audio del juego y ruido")
        self.musica = QCheckBox()
        self.musica.setAccessibleName("Ignorar música")
        self.saltar_inicio = QSpinBox(minimum=0, maximum=120, suffix=" min")
        self.saltar_final = QSpinBox(minimum=0, maximum=120, suffix=" min")
        for s in (self.saltar_inicio, self.saltar_final):
            s.setFixedWidth(118)
        v.addSpacing(5)
        v.addWidget(subseccion("Qué ignorar"))
        v.addWidget(grupo(
            fila_ajuste("Audio del juego y ruido", self.filtrar, "filtrar"),
            fila_ajuste("Música", self.musica, "musica"),
            fila_ajuste("Primeros minutos", self.saltar_inicio, "saltar"),
            fila_ajuste("Últimos minutos", self.saltar_final)))

        # --- salida ---
        self.lbl_salida = etiqueta("", "muy_tenue")
        b = boton("Cambiar")
        b.clicked.connect(self._elegir_salida)
        v.addSpacing(5)
        v.addWidget(subseccion("Dónde se guardan"))
        v.addWidget(grupo(fila_ajuste("Carpeta de clips", b, "salida", self.lbl_salida)))
        return w

    def _panel_progreso(self):
        """Barra de abajo: solo aparece mientras trabaja o cuando hay algo que decirte."""
        self.progreso = panel()
        v = QVBoxLayout(self.progreso)
        v.setContentsMargins(14, 10, 10, 10)
        v.setSpacing(8)
        self.pasos = ayuda_ui.IndicadorPasos()
        self.pasos.hide()
        v.addWidget(self.pasos)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setTextVisible(False)
        self.barra.hide()
        v.addWidget(self.barra)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        self.estado = etiqueta("", "tenue")
        self.estado.setWordWrap(True)
        fila.addWidget(self.estado, 1)
        self.btn_detalles = boton("Detalles", nombre="plano", tip="Ver cada paso del proceso")
        self.btn_detalles.setCheckable(True)
        self.btn_detalles.toggled.connect(lambda si: self.registro.setVisible(si))
        self.btn_detalles.hide()
        fila.addWidget(self.btn_detalles)
        self.btn_cancelar = boton("Cancelar", nombre="peligro")
        self.btn_cancelar.clicked.connect(self.cancelar)
        self.btn_cancelar.hide()
        fila.addWidget(self.btn_cancelar)
        v.addLayout(fila)
        self.registro = QPlainTextEdit(readOnly=True)
        self.registro.setObjectName("registro")
        self.registro.setMaximumBlockCount(500)
        self.registro.setFixedHeight(110)
        self.registro.hide()
        v.addWidget(self.registro)
        self.progreso.hide()
        self._ocultar_estado = QTimer(self, singleShot=True, interval=7000)
        QTimer.singleShot(0, self.entrada.setFocus)
        self._ocultar_estado.timeout.connect(
            lambda: self.hilo is None and not self.btn_detalles.isChecked() and self.progreso.hide())
        return self.progreso

    # -----------------------------------------------------------------------
    # Pantalla 2: mis clips (lista)
    # -----------------------------------------------------------------------
    def _panel_galeria(self):
        p = panel()
        p.setMinimumWidth(270)
        v = QVBoxLayout(p)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(6)
        fila = QHBoxLayout()
        fila.setSpacing(6)
        self.historial = QComboBox()
        self.historial.setToolTip("Tus directos ya procesados")
        self.historial.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.historial.setMinimumContentsLength(10)
        self.historial.currentIndexChanged.connect(self._cambiar_proyecto)
        fila.addWidget(self.historial, 1)
        b = boton("", "ellipsis", "icono", tip="Opciones de este directo")
        menu = QMenu(self)
        self.btn_otra_vez = menu.addAction(ic("shuffle", "texto2", 16), "Cambiar por otros clips...",
                                           lambda: self._generar_mas(reemplazar=True))
        menu.addAction(ic("download", "texto2", 16), "Exportar todos...", self._exportar_todos)
        menu.addAction(ic("folder-open", "texto2", 16), "Abrir carpeta",
                       lambda: self.proyecto_actual and abrir_en_explorador(self.proyecto_actual))
        menu.addAction(ic("refresh-cw", "texto2", 16), "Recargar", lambda: self._refrescar_historial())
        menu.addSeparator()
        menu.addAction(ic("trash-2", "peligro", 16), "Eliminar este directo...", self._eliminar_proyecto)
        b.setMenu(menu)
        fila.addWidget(b)
        v.addLayout(fila)
        self.lbl_proyecto = etiqueta("", "muy_tenue")
        self.lbl_proyecto.setContentsMargins(6, 0, 0, 0)
        v.addWidget(self.lbl_proyecto)

        self.pila_galeria = QStackedWidget()
        vacio = QWidget()
        vv = QVBoxLayout(vacio)
        vv.addStretch()
        vv.addWidget(IconoLabel("film", "tenue", 40), 0, Qt.AlignHCenter)
        t = etiqueta("Aún no tienes clips", "seccion")
        vv.addWidget(t, 0, Qt.AlignHCenter)
        t = etiqueta("Pega el link de un directo\ny aquí aparecerán.", "tenue")
        t.setAlignment(Qt.AlignCenter)
        vv.addWidget(t)
        b = boton("Crear mis primeros clips", "sparkles", "principal")
        b.clicked.connect(lambda: (self._ir_a(0), self.entrada.setFocus()))
        vv.addSpacing(6)
        vv.addWidget(b, 0, Qt.AlignHCenter)
        vv.addStretch()
        self.pila_galeria.addWidget(vacio)

        self.lista = QListWidget()
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tarjeta = TarjetaClip(self.lista)
        self.tarjeta.marcar.connect(self._alternar_marca)
        self.lista.setItemDelegate(self.tarjeta)
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(self._menu_clip)
        self.lista.setMouseTracking(True)
        self.lista.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lista.currentRowChanged.connect(self._seleccionar_clip)
        self.pila_galeria.addWidget(self.lista)
        v.addWidget(self.pila_galeria, 1)

        self.btn_mas = boton("Sacar más clips", "plus", "secundario",
                             tip="Agrega clips nuevos de este directo, sin repetir momentos")
        self.btn_mas.clicked.connect(lambda: self._generar_mas(reemplazar=False))
        v.addWidget(self.btn_mas)
        return p

    # -----------------------------------------------------------------------
    # Pantalla 2: reproductor
    # Columna 3: reproductor
    # -----------------------------------------------------------------------
    def _panel_reproductor(self):
        p = panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(14, 10, 14, 12)
        v.setSpacing(8)
        fila = QHBoxLayout()
        fila.setSpacing(6)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.lbl_clip = etiqueta("Selecciona un clip", "seccion")
        col.addWidget(self.lbl_clip)
        self.detalle = etiqueta("", "muy_tenue")
        col.addWidget(self.detalle)
        fila.addLayout(col, 1)
        self.btn_marcar = boton("", "bookmark", "icono")
        self.btn_marcar.clicked.connect(lambda: self._alternar_marca())
        fila.addWidget(self.btn_marcar)
        self.btn_opciones = boton("", "ellipsis", "icono", tip="Más opciones de este clip")
        menu = QMenu(self)
        self.btn_guardar = menu.addAction(ic("download", "texto2", 16), "Guardar como...",
                                          self._guardar_clip)
        self.btn_ver = menu.addAction(ic("folder-open", "texto2", 16), "Mostrar en carpeta",
                                      lambda: self._clip_actual() and
                                      abrir_en_explorador(self._clip_actual()))
        self.btn_copiar = menu.addAction(
            ic("copy", "texto2", 16), "Copiar lo que dices",
            lambda: QApplication.clipboard().setText(self.texto_clip.toPlainText()))
        menu.addSeparator()
        self.btn_borrar = menu.addAction(ic("trash-2", "peligro", 16), "Eliminar clip",
                                         self._eliminar_clip)
        self.btn_opciones.setMenu(menu)
        fila.addWidget(self.btn_opciones)
        self.btn_editar = boton("Editar", "pencil", tip=ayuda.OPCIONES["editar"]["corto"])
        self.btn_editar.clicked.connect(self._editar_clip)
        fila.addWidget(self.btn_editar)
        self.btn_publicar = boton("Publicar", "send", "principal",
                                  tip=ayuda.OPCIONES["publicar"]["corto"])
        self.btn_publicar.clicked.connect(self._publicar)
        fila.addWidget(self.btn_publicar)
        v.addLayout(fila)

        marco = QFrame()
        marco.setStyleSheet("background: #000; border-radius: 12px;")
        mv = QVBoxLayout(marco)
        mv.setContentsMargins(0, 0, 0, 0)
        self.video = QVideoWidget()
        self.video.setMinimumHeight(220)
        mv.addWidget(self.video)
        v.addWidget(marco, 1)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.positionChanged.connect(self._pos_cambio)
        self.player.durationChanged.connect(lambda d: self.posicion.setRange(0, d))
        self.player.playbackStateChanged.connect(self._estado_player)

        fila = QHBoxLayout()
        fila.setSpacing(10)
        self.btn_play = boton("", "play", "plano", tip="Reproducir / pausar (espacio)")
        self.btn_play.clicked.connect(self._play_pausa)
        fila.addWidget(self.btn_play)
        self.posicion = QSlider(Qt.Horizontal)
        self.posicion.sliderMoved.connect(self.player.setPosition)
        fila.addWidget(self.posicion, 1)
        self.lbl_tiempo = etiqueta("0:00 / 0:00", "muy_tenue")
        fila.addWidget(self.lbl_tiempo)
        fila.addWidget(IconoLabel("volume-2", "tenue", 16))
        self.volumen = QSlider(Qt.Horizontal)
        self.volumen.setRange(0, 100)
        self.volumen.setValue(int(self.ajustes.value("volumen", 60)))
        self.volumen.setFixedWidth(80)
        self.volumen.setToolTip("Volumen de la vista previa (se recuerda)")
        self.volumen.valueChanged.connect(self._aplicar_volumen)
        # algunos sistemas reinician el volumen al cambiar de video: lo volvemos a poner cada vez
        self.player.sourceChanged.connect(self._aplicar_volumen)
        self.player.mediaStatusChanged.connect(self._aplicar_volumen)
        self._aplicar_volumen()
        fila.addWidget(self.volumen)
        v.addLayout(fila)

        self.texto_clip = QPlainTextEdit(readOnly=True)
        self.texto_clip.setObjectName("cita")
        self.texto_clip.setPlaceholderText("Aquí verás lo que dices en el clip.")
        self.texto_clip.setFixedHeight(52)
        v.addWidget(self.texto_clip)
        self._habilitar_clip(False)
        QShortcut(QKeySequence(Qt.Key_Space), self, self._play_pausa_si_no_escribe)
        QShortcut(QKeySequence(Qt.Key_M), self, self._marcar_si_no_escribe)
        return p

    def _aplicar_volumen(self, *_):
        """El oido no es lineal: con la escala logaritmica, la mitad del control SE OYE a la mitad."""
        lineal = QtAudio.convertVolume(self.volumen.value() / 100, QtAudio.LogarithmicVolumeScale,
                                       QtAudio.LinearVolumeScale)
        # Qt ignora setVolume si el valor es igual al que "cree" tener; con un empujoncito
        # obligamos a que el sistema de audio lo vuelva a aplicar de verdad
        self.audio.setVolume(min(lineal + 0.001, 1.0) if lineal < 1 else 0.999)
        self.audio.setVolume(lineal)
        self.ajustes.setValue("volumen", self.volumen.value())

    def _palabras(self):
        if palabras_ui.DialogoPalabras(self.ajustes, self).exec():
            self._texto_palabras()
            self._estado("Palabras clave guardadas. Se usan en la próxima generación.", "ok")

    def _texto_palabras(self):
        n = len(palabras_ui.leer(self.ajustes)["extra"])
        self.btn_palabras.setText(f"{n} tuyas" if n else "Elegir")

    def _limpiar_carga(self):
        """Borra el registro, la barra y los pasos de la ultima generacion (ya no aplican)."""
        if self.hilo:
            return                       # si se esta generando, eso si importa
        self.registro.clear()
        self.barra.setValue(0)
        self.btn_detalles.setChecked(False)
        self.progreso.hide()

    def _marcar_si_no_escribe(self):
        if not isinstance(QApplication.focusWidget(), (QLineEdit, QPlainTextEdit, QSpinBox)):
            self._alternar_marca()

    def _play_pausa_si_no_escribe(self):
        if not isinstance(QApplication.focusWidget(), (QLineEdit, QPlainTextEdit, QSpinBox)):
            self._play_pausa()

    # -----------------------------------------------------------------------
    # Ajustes (se recuerdan entre sesiones)
    # -----------------------------------------------------------------------
    def _carpeta_salida(self) -> Path:
        return Path(self.ajustes.value("salida", str(motor.carpeta_salida_default())))

    def _estilo_default(self) -> dict:
        try:
            return {**render.ESTILO_DEFAULT, **json.loads(self.ajustes.value("estilo", "{}"))}
        except (TypeError, ValueError):
            return dict(render.ESTILO_DEFAULT)

    def _cargar_ajustes(self):
        a = self.ajustes
        self.n_clips.setValue(int(a.value("clips", 5)))
        self.duracion.setValue(int(a.value("duracion", 45)))
        self.modelo.setCurrentText(a.value("modelo", "small"))
        self.idioma.setCurrentIndex(max(self.idioma.findData(a.value("idioma", "es")), 0))
        self.formato.setCurrentIndex(max(self.formato.findData(a.value("formato", "camara")), 0))
        self.chk_gpu.setChecked(a.value("usar_gpu", "true") in ("true", True))
        self.filtrar.setChecked(a.value("filtrar", "true") in ("true", True))
        self.subs_precisos.setChecked(a.value("subs_precisos", "true") in ("true", True))
        self.musica.setChecked(a.value("musica", "true") in ("true", True))
        self.saltar_inicio.setValue(int(a.value("saltar_inicio", 0)))
        self.saltar_final.setValue(int(a.value("saltar_final", 0)))
        self.subtitulos.setChecked(a.value("subtitulos", "true") in ("true", True))
        self.lbl_salida.setText(str(self._carpeta_salida()))

    def _guardar_ajustes(self):
        a = self.ajustes
        a.setValue("clips", self.n_clips.value())
        a.setValue("duracion", self.duracion.value())
        a.setValue("modelo", self.modelo.currentText())
        a.setValue("idioma", self.idioma.currentData())
        a.setValue("formato", self.formato.currentData())
        a.setValue("usar_gpu", "true" if self.chk_gpu.isChecked() else "false")
        a.setValue("filtrar", "true" if self.filtrar.isChecked() else "false")
        a.setValue("subs_precisos", "true" if self.subs_precisos.isChecked() else "false")
        a.setValue("musica", "true" if self.musica.isChecked() else "false")
        a.setValue("saltar_inicio", self.saltar_inicio.value())
        a.setValue("saltar_final", self.saltar_final.value())
        if not self.pista.isHidden():
            a.setValue("pista_voz", self.pista.currentData())
        a.setValue("subtitulos", "true" if self.subtitulos.isChecked() else "false")

    def _elegir_archivo(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige tu video", str(Path.home() / "Videos"),
            "Videos (*.mp4 *.mkv *.mov *.flv *.webm *.ts);;Todos (*.*)")
        if ruta:
            self.entrada.setText(ruta)

    def _revisar_pistas(self):
        """Si el archivo tiene varias pistas de audio (OBS), deja elegir la de tu voz."""
        ruta = Path(self.entrada.text().strip().strip('"'))
        pistas = motor.pistas_audio(ruta) if ruta.is_file() else []
        visible = len(pistas) > 1
        self.lbl_pista.setVisible(visible)
        self.lbl_pista.raya.setVisible(visible)
        self.pista.setVisible(visible)
        if not visible:
            return
        self.pista.clear()
        for p in pistas:
            nombre = f"Pista {p['indice'] + 1}"
            if p["titulo"]:
                nombre += f" – {p['titulo']}"
            self.pista.addItem(nombre, p["indice"])
        # por defecto: la ultima que usaste, o la pista 2 (lo comun en OBS: micro en la 2)
        guardada = int(self.ajustes.value("pista_voz", 1))
        self.pista.setCurrentIndex(min(guardada, len(pistas) - 1))
        self.registro.appendPlainText(
            f"Este video tiene {len(pistas)} pistas de audio. Elige en 'Pista de tu voz' la que "
            "tiene SOLO tu micrófono; el clip conservará el audio completo.")

    def _elegir_salida(self):
        d = QFileDialog.getExistingDirectory(self, "Carpeta para guardar clips",
                                             str(self._carpeta_salida()))
        if d:
            self.ajustes.setValue("salida", d)
            self.lbl_salida.setText(d)
            self._refrescar_historial()

    # -----------------------------------------------------------------------
    # Generar
    # -----------------------------------------------------------------------
    def generar(self):
        fuente = self.entrada.text().strip().strip('"')
        if not fuente:
            QMessageBox.information(self, APP_NOMBRE, "Pega un link o abre un archivo de video.")
            return
        if self.hilo:
            return
        self._guardar_ajustes()
        self._lanzar(self._opciones_panel(fuente))

    def _opciones_panel(self, fuente, **extra) -> Opciones:
        """Las opciones tal como estan en el panel izquierdo (+ cambios en 'extra')."""
        datos = dict(
            fuente=fuente, clips=self.n_clips.value(), duracion=self.duracion.value(),
            modelo=self.modelo.currentText(), idioma=self.idioma.currentData(),
            formato=self.formato.currentData(), subtitulos=self.subtitulos.isChecked(),
            estilo=self._estilo_default(), carpeta_salida=self._carpeta_salida(),
            usar_gpu=self.chk_gpu.isChecked(), filtrar_ruido=self.filtrar.isChecked(),
            pista_voz=self.pista.currentData() if not self.pista.isHidden() else 0,
            subs_precisos=self.subs_precisos.isChecked(),
            ignorar_musica=self.musica.isChecked(), saltar_inicio_min=self.saltar_inicio.value(),
            saltar_final_min=self.saltar_final.value())
        pal = palabras_ui.leer(self.ajustes)
        datos.update(palabras_extra=pal["extra"], contar_groserias=pal["groserias"])
        datos.update(extra)
        return Opciones(**datos)

    def _lanzar(self, opciones: Opciones):
        if self.hilo:
            return
        self._preguntar_notificaciones()
        self.registro.clear()
        self._trabajando(True)
        self.hilo = QThread(self)
        self.trabajador = Trabajador(opciones)
        self.trabajador.moveToThread(self.hilo)
        self.hilo.started.connect(self.trabajador.correr)
        self.trabajador.progreso.connect(self._progreso)
        self.trabajador.terminado.connect(self._terminado)
        self.trabajador.fallo.connect(self._fallo)
        self.trabajador.cancelado.connect(self._cancelado)
        for s in (self.trabajador.terminado, self.trabajador.fallo, self.trabajador.cancelado):
            s.connect(self._limpiar_hilo)
        self.hilo.start()

    def _generar_mas(self, reemplazar: bool):
        datos, carpeta = self.datos_proyecto, self.proyecto_actual
        if not carpeta or self.hilo:
            return
        if datos.get("version", 1) < 2 or not datos.get("fuente"):
            QMessageBox.information(self, APP_NOMBRE, "Este proyecto se creó con una versión "
                                    "anterior. Genera uno nuevo desde Crear.")
            return
        clips = datos.get("clips", [])
        marcados = [c for c in clips if c.get("marcado")]
        borrar = [c for c in clips if not c.get("marcado")]
        if reemplazar and not borrar:
            QMessageBox.information(self, "Cambiar por otros clips", "Todos los clips están marcados, así "
                                    "que no hay nada que reemplazar.\nUsa 'Sacar más clips' para "
                                    "agregar clips nuevos.")
            return
        if reemplazar and QMessageBox.question(
                self, "Cambiar por otros clips",
                f"Se borrarán {len(borrar)} clip{'' if len(borrar) == 1 else 's'} y se buscarán "
                f"{self.n_clips.value()} momentos DISTINTOS."
                + (f"\n\nSe conservan tus {len(marcados)} clip{'' if len(marcados) == 1 else 's'} "
                   "marcado" + ("" if len(marcados) == 1 else "s") + "." if marcados else "")
                + "\n\n¿Continuar?") != QMessageBox.Yes:
            return
        usados = motor.tramos_usados(datos)
        if reemplazar:
            self.player.stop()
            self.player.setSource(QUrl())
            QApplication.processEvents()          # Windows: soltar el video antes de borrarlo
            for c in borrar:
                (carpeta / c["archivo"]).unlink(missing_ok=True)
                (carpeta / c["archivo"]).with_suffix(".jpg").unlink(missing_ok=True)
                (carpeta / c["archivo"].replace(".mp4", "_sin_musica.mp4")).unlink(missing_ok=True)
            datos["usados"], datos["clips"] = usados, marcados
            motor.guardar_proyecto(carpeta, datos)
            self._cambiar_proyecto(self.historial.currentIndex())
        self._seleccionar_despues = len(datos.get("clips", []))   # el primer clip nuevo
        # mismo modelo, idioma, pista y carpeta que el proyecto original: asi se REUTILIZAN
        # la descarga y la transcripcion (si cambiara el modelo, habria que transcribir todo)
        self._lanzar(self._opciones_panel(
            datos["fuente"], proyecto=carpeta, excluir=usados, carpeta_salida=carpeta.parent,
            pista_voz=datos.get("pista_voz", 0),
            modelo=datos.get("modelo", self.modelo.currentText()),
            idioma=datos.get("idioma", self.idioma.currentData())))

    def cancelar(self):
        if self.trabajador:
            self._estado("Cancelando... (termina el paso actual)")
            self.btn_cancelar.setEnabled(False)
            self.trabajador.cancelar()

    def _trabajando(self, si: bool):
        self.btn_generar.setEnabled(not si)
        self.btn_mas.setEnabled(not si and self.proyecto_actual is not None)
        self.btn_otra_vez.setEnabled(not si and self.proyecto_actual is not None)
        self.btn_cancelar.setVisible(si)
        self.btn_cancelar.setEnabled(True)
        self.entrada.setEnabled(not si)
        if si:
            self.barra.setValue(0)
            self.pasos.poner(0)
            self.progreso.show()
            self._estado("Preparando...")
        else:
            self._ocultar_estado.start()
        for w in (self.pasos, self.barra):
            w.setVisible(si)
        self.btn_detalles.setVisible(si or bool(self.registro.toPlainText()))

    def _progreso(self, pct: float, msg: str):
        self.barra.setValue(int(pct * 10))
        self.pasos.poner(pct)
        self._estado(msg)
        ultimo = self.registro.toPlainText().rsplit("\n", 1)[-1]
        # las lineas de "Transcribiendo 41%" se reemplazan para no llenar el registro
        if ultimo.split(" ")[0:1] == msg.split(" ")[0:1] and "%" in msg:
            cursor = self.registro.textCursor()
            cursor.movePosition(cursor.MoveOperation.End)
            cursor.select(cursor.SelectionType.LineUnderCursor)
            cursor.insertText(msg)
        else:
            self.registro.appendPlainText(msg)

    def _terminado(self, carpeta: str):
        self.pasos.poner(100)
        self._estado("¡Clips listos!", "ok")
        self._ir_a(1)
        self._refrescar_historial(seleccionar=Path(carpeta))
        nuevo = getattr(self, "_seleccionar_despues", 0)
        if 0 <= nuevo < self.lista.count():
            self.lista.setCurrentRow(nuevo)
            self.lista.scrollToItem(self.lista.item(nuevo))
        self._seleccionar_despues = 0
        QApplication.alert(self)
        n = len(self.datos_proyecto.get("clips", [])) - nuevo
        self.notificar("Tus clips están listos",
                       f"{n} clip{'' if n == 1 else 's'} nuevo{'' if n == 1 else 's'} de "
                       f"«{self.datos_proyecto.get('titulo', '')}». Haz clic para verlos.")

    def _fallo(self, msg: str):
        self.pasos.hide()
        self._estado("Hubo un problema.", "error")
        self.notificar("No se pudieron generar los clips", msg.splitlines()[0][:150], error=True)
        self.registro.appendPlainText("\n" + msg)
        QMessageBox.warning(self, APP_NOMBRE, msg)

    def _cancelado(self):
        self._estado("Cancelado.")
        self.barra.setValue(0)
        self.pasos.hide()

    def _limpiar_hilo(self, *_):
        self._trabajando(False)
        self.hilo.quit()
        self.hilo.wait()
        self.hilo = None
        self.trabajador = None

    # -----------------------------------------------------------------------
    # Galeria
    # -----------------------------------------------------------------------
    def _refrescar_historial(self, seleccionar: Path | None = None):
        actual = seleccionar or self.proyecto_actual
        self.historial.blockSignals(True)
        self.historial.clear()
        proyectos = motor.listar_proyectos(self._carpeta_salida())
        for p in proyectos:
            self.historial.addItem(nombre_proyecto(p), str(p))
        idx = next((i for i, p in enumerate(proyectos) if actual and p == actual), 0)
        self.historial.blockSignals(False)
        if proyectos:
            self.historial.setCurrentIndex(idx)
            self._cambiar_proyecto(idx)
        else:
            self.historial.addItem("Sin directos todavía")
            self.proyecto_actual = None
            self.lista.clear()
            self.pila_galeria.setCurrentIndex(0)
            self.btn_mas.setEnabled(False)
            self.btn_otra_vez.setEnabled(False)
            self.lbl_proyecto.setText("")

    def _cambiar_proyecto(self, idx: int):
        ruta = self.historial.itemData(idx)
        if not ruta:
            return
        self.player.stop()
        self.player.setSource(QUrl())
        self.proyecto_actual = Path(ruta)
        self.datos_proyecto = motor.leer_proyecto(self.proyecto_actual)
        clips = self.datos_proyecto.get("clips", [])
        for b in (self.btn_mas, self.btn_otra_vez):
            b.setEnabled(self.hilo is None)
        self._texto_proyecto()
        self.lista.clear()
        for i, c in enumerate(clips, 1):
            mini = self.proyecto_actual / Path(c["archivo"]).with_suffix(".jpg").name
            item = QListWidgetItem()
            item.setData(Qt.UserRole, {
                "titulo": f"Clip {i}",
                "frase": c.get("lo_que_dices", ""),
                "sub": f"{c['duracion_s']:.0f} s",
                "puntaje": c["puntaje"],
                "pixmap": QPixmap(str(mini)) if mini.exists() else None,
                "marcado": bool(c.get("marcado")),
            })
            item.setToolTip(c.get("lo_que_dices", "")[:200])
            self.lista.addItem(item)
        self.pila_galeria.setCurrentIndex(1 if clips else 0)
        if clips:
            self.lista.setCurrentRow(0)
        else:
            self._habilitar_clip(False)

    def _texto_proyecto(self):
        clips = self.datos_proyecto.get("clips", [])
        marcados = sum(1 for c in clips if c.get("marcado"))
        self.lbl_proyecto.setText(f"{len(clips)} clip{'' if len(clips) == 1 else 's'}"
                                  + (f"  ·  {marcados} marcado{'' if marcados == 1 else 's'}"
                                     if marcados else ""))
        self.lbl_proyecto.setToolTip(f"{self.datos_proyecto.get('titulo', '')}\n"
                                     f"{self.datos_proyecto.get('creado', '')}")

    # --- clips marcados ("los buenos") ---
    def _alternar_marca(self, fila: int | None = None):
        fila = self.lista.currentRow() if fila is None else fila
        clips = self.datos_proyecto.get("clips", [])
        if not (0 <= fila < len(clips)):
            return
        self._poner_marca([fila], not clips[fila].get("marcado"))

    def _poner_marca(self, filas, si: bool, guardar=True):
        clips = self.datos_proyecto["clips"]
        for f in filas:
            if si:
                clips[f]["marcado"] = True
            else:
                clips[f].pop("marcado", None)
            item = self.lista.item(f)
            if item:
                d = dict(item.data(Qt.UserRole))
                d["marcado"] = si
                item.setData(Qt.UserRole, d)
        if guardar:
            motor.guardar_proyecto(self.proyecto_actual, self.datos_proyecto)
        self._texto_proyecto()
        self._estado_marcar()

    def _estado_marcar(self):
        clips = self.datos_proyecto.get("clips", []) if self.datos_proyecto else []
        fila = self.lista.currentRow()
        si = 0 <= fila < len(clips) and bool(clips[fila].get("marcado"))
        con_icono(self.btn_marcar, "bookmark-lleno" if si else "bookmark", "acento" if si else "texto2")
        self.btn_marcar.setToolTip("Quitar de los marcados (M)" if si else
                                   "Marcar como bueno (M): luego puedes aplicarle cambios\n"
                                   "solo a los marcados, exportarlos y conservarlos al volver a generar")

    def _menu_clip(self, pos):
        item = self.lista.itemAt(pos)
        if not item:
            return
        fila = self.lista.row(item)
        self.lista.setCurrentRow(fila)
        marcado = self.datos_proyecto["clips"][fila].get("marcado")
        menu = QMenu(self)
        menu.addAction(ic("bookmark", "texto2", 16), "Quitar marca" if marcado else "Marcar como bueno",
                       lambda: self._alternar_marca(fila))
        menu.addAction(ic("pencil", "texto2", 16), "Editar", self._editar_clip)
        menu.addAction(ic("send", "texto2", 16), "Publicar", self._publicar)
        menu.addSeparator()
        menu.addAction("Marcar todos", lambda: self._poner_marca(range(self.lista.count()), True))
        menu.addAction("Quitar todas las marcas",
                       lambda: self._poner_marca(range(self.lista.count()), False))
        menu.addSeparator()
        menu.addAction(ic("trash-2", "peligro", 16), "Eliminar clip", self._eliminar_clip)
        menu.exec(self.lista.viewport().mapToGlobal(pos))

    def _clip_actual(self) -> Path | None:
        fila = self.lista.currentRow()
        clips = self.datos_proyecto.get("clips", [])
        if self.proyecto_actual and 0 <= fila < len(clips):
            return self.proyecto_actual / clips[fila]["archivo"]
        return None

    def _seleccionar_clip(self, fila: int):
        clips = self.datos_proyecto.get("clips", [])
        if not (0 <= fila < len(clips)):
            self._habilitar_clip(False)
            return
        c = clips[fila]
        self._estado_marcar()
        self.lbl_clip.setText(f"Clip {fila + 1}")
        self.detalle.setText(f"Desde {c['inicio']}  ·  {c['duracion_s']:.0f} s")
        self.detalle.setToolTip(c["archivo"])
        self.texto_clip.setPlainText(c.get("lo_que_dices", ""))
        self.player.setSource(QUrl.fromLocalFile(str(self._clip_actual())))
        self.player.play()
        self._habilitar_clip(True)

    def _habilitar_clip(self, si: bool):
        for b in (self.btn_guardar, self.btn_ver, self.btn_copiar, self.btn_borrar, self.btn_play,
                  self.btn_editar, self.btn_publicar, self.btn_marcar, self.btn_opciones):
            b.setEnabled(si)
        if not si:
            self.lbl_clip.setText("Selecciona un clip")
            self.detalle.setText("")
            self.texto_clip.clear()

    # -- reproductor --------------------------------------------------------
    def _play_pausa(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _estado_player(self, estado):
        nombre = "pause" if estado == QMediaPlayer.PlayingState else "play"
        # actualizar el registro del icono para que tambien cambie de color con el tema
        _ICONOS[:] = [x for x in _ICONOS if x[0] is not self.btn_play]
        con_icono(self.btn_play, nombre)

    def _pos_cambio(self, pos):
        if not self.posicion.isSliderDown():
            self.posicion.setValue(pos)
        f = lambda ms: f"{ms // 60000}:{ms // 1000 % 60:02}"
        self.lbl_tiempo.setText(f"{f(pos)} / {f(self.player.duration())}")

    # -- publicar -----------------------------------------------------------
    def _publicar(self):
        if not self.proyecto_actual or not self.datos_proyecto.get("clips"):
            return
        self.player.pause()
        fila = max(self.lista.currentRow(), 0)
        publicar_ui.DialogoPublicar(self.proyecto_actual, self.datos_proyecto, fila,
                                    self.ajustes, self).exec()
        self._cambiar_proyecto(self.historial.currentIndex())
        self.lista.setCurrentRow(fila)

    # -- editor -----------------------------------------------------------
    def _editar_clip(self):
        fila = self.lista.currentRow()
        datos = self.datos_proyecto
        if fila < 0 or not self.proyecto_actual:
            return
        if datos.get("version", 1) < 2:
            QMessageBox.information(self, APP_NOMBRE,
                                    "Este proyecto se creó con una versión anterior de Clipeador "
                                    "y no se puede editar. Genera el proyecto de nuevo.")
            return
        if not Path(datos.get("video", "")).exists():
            QMessageBox.warning(self, APP_NOMBRE, f"No encuentro el video original:\n"
                                f"{datos.get('video')}\n\nSin él no se puede volver a renderizar.")
            return
        self.player.pause()
        dlg = editor.EditorClip(self.proyecto_actual, datos, fila, self)
        dlg.btn_default.clicked.connect(lambda: (
            self.ajustes.setValue("estilo", json.dumps(dlg.leer_estilo())),
            QMessageBox.information(dlg, APP_NOMBRE, "Listo: los próximos proyectos usarán este estilo.")))
        if dlg.exec() != editor.QDialog.Accepted or not dlg.resultado:
            return

        r = dlg.resultado
        clips = datos["clips"]
        clip = clips[fila]
        subs = r["subtitulos"]
        # --- recorte (los subtitulos ya vienen ajustados al nuevo rango desde el editor) ---
        if (r["inicio_s"], r["fin_s"]) != (clip["inicio_s"], clip["fin_s"]):
            ini, fin = r["inicio_s"], r["fin_s"]
            clip.update({"inicio_s": ini, "fin_s": fin, "duracion_s": round(fin - ini, 1),
                         "inicio": f"{int(ini // 3600)}:{int(ini % 3600 // 60):02}:{int(ini % 60):02}"})
            datos["usados"] = motor.tramos_usados(datos) + [[ini, fin]]   # no repetirlo despues
        clip["subtitulos"] = subs
        clip["lo_que_dices"] = " ".join(x["t"] for x in subs)
        # --- musica (por clip) ---
        if r["musica"]:
            clip["musica"] = r["musica"]
        else:
            clip.pop("musica", None)
        # --- a que clips se copia el estilo/camara/marca ---
        # Subtitulos, recorte y musica son SIEMPRE solo de este clip (cada clip dice cosas distintas).
        clip["marcado"] = True        # si lo editaste, es de los buenos: queda marcado
        if r["aplicar"] == "todos":
            datos["estilo"], datos["diseno"] = r["estilo"], r["diseno"]
            for c in clips:
                c.pop("estilo", None)
                c.pop("diseno", None)
            indices = list(range(len(clips)))
        else:
            indices = [i for i, c in enumerate(clips)
                       if i == fila or (r["aplicar"] == "marcados" and c.get("marcado"))]
            for i in indices:        # copia propia: los demas clips no cambian
                clips[i]["estilo"], clips[i]["diseno"] = dict(r["estilo"]), json.loads(json.dumps(r["diseno"]))
        motor.guardar_proyecto(self.proyecto_actual, datos)
        self._rerenderizar(indices, seleccionar=fila)

    def _rerenderizar(self, indices, seleccionar=0):
        # Windows bloquea un video mientras se reproduce: hay que soltarlo antes de reescribirlo
        self.player.stop()
        self.player.setSource(QUrl())
        QApplication.processEvents()
        carpeta, datos = self.proyecto_actual, self.datos_proyecto

        dlg = QProgressDialog("Renderizando...", None, 0, len(indices), self)
        dlg.setWindowTitle(APP_NOMBRE)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setValue(0)

        self._ren_dialogo, self._ren_fila = dlg, seleccionar
        self._ren_hilo = QThread(self)
        self._ren_tarea = TareaFondo(lambda avisar: render.rerenderizar(carpeta, datos, indices, avisar))
        self._ren_tarea.moveToThread(self._ren_hilo)
        self._ren_hilo.started.connect(self._ren_tarea.correr)
        # IMPORTANTE: conectar a METODOS de la ventana (no a lambdas). Asi Qt los ejecuta
        # en el hilo de la ventana. Una lambda se ejecutaria en el hilo de trabajo, y desde
        # ahi no se puede tocar la interfaz ni esperar al propio hilo (se congela).
        self._ren_tarea.progreso.connect(self._ren_progreso)
        self._ren_tarea.terminado.connect(self._ren_fin)
        self._ren_tarea.fallo.connect(self._ren_fin)
        self._ren_hilo.start()

    def _ren_progreso(self, n, total, msg):
        self._ren_dialogo.setValue(n)
        self._ren_dialogo.setLabelText(msg)

    def _ren_fin(self, error: str = ""):
        self._ren_hilo.quit()
        self._ren_hilo.wait()
        self._ren_dialogo.close()
        self._ren_hilo = self._ren_tarea = None
        if error:
            QMessageBox.warning(self, APP_NOMBRE, error)
        self._cambiar_proyecto(self.historial.currentIndex())
        self.lista.setCurrentRow(self._ren_fila)
        if error:
            self._estado("Error al renderizar.", "error")
        else:
            self._estado("Clip actualizado.", "ok")

    # -- acciones sobre clips ----------------------------------------------
    def _guardar_clip(self):
        clip = self._clip_actual()
        if not clip:
            return
        destino, _ = QFileDialog.getSaveFileName(
            self, "Guardar clip", str(Path.home() / "Downloads" / clip.name), "Video MP4 (*.mp4)")
        if destino:
            shutil.copy2(clip, destino)
            self._estado(f"Guardado: {destino}", "ok")

    def _exportar_todos(self):
        if not self.proyecto_actual:
            return
        clips = self.datos_proyecto.get("clips", [])
        marcados = [c for c in clips if c.get("marcado")]
        if marcados and len(marcados) < len(clips):
            caja = QMessageBox(QMessageBox.Question, "Exportar", "¿Qué clips quieres exportar?",
                               parent=self)
            b_marc = caja.addButton(f"Solo los marcados ({len(marcados)})", QMessageBox.AcceptRole)
            caja.addButton(f"Todos ({len(clips)})", QMessageBox.AcceptRole)
            caja.addButton("Cancelar", QMessageBox.RejectRole)
            caja.exec()
            if caja.buttonRole(caja.clickedButton()) == QMessageBox.RejectRole:
                return
            if caja.clickedButton() is not b_marc:
                marcados = clips
        else:
            marcados = clips
        d = QFileDialog.getExistingDirectory(self, "Exportar clips a...",
                                             str(Path.home() / "Downloads"))
        if not d:
            return
        n = 0
        for c in marcados:
            shutil.copy2(self.proyecto_actual / c["archivo"], Path(d) / c["archivo"])
            n += 1
        self._estado(f"{n} clips exportados a {d}", "ok")
        abrir_en_explorador(Path(d))

    def _eliminar_clip(self):
        clip = self._clip_actual()
        if not clip or QMessageBox.question(
                self, APP_NOMBRE, f"¿Eliminar {clip.name}?") != QMessageBox.Yes:
            return
        self.player.stop()
        self.player.setSource(QUrl())
        QApplication.processEvents()  # Windows: soltar el archivo antes de borrarlo
        clip.unlink(missing_ok=True)
        clip.with_suffix(".jpg").unlink(missing_ok=True)
        clip.with_name(clip.stem + "_sin_musica.mp4").unlink(missing_ok=True)
        self._limpiar_carga()
        self._cambiar_proyecto(self.historial.currentIndex())

    def _eliminar_proyecto(self):
        if not self.proyecto_actual or QMessageBox.question(
                self, APP_NOMBRE, f"¿Eliminar el proyecto completo?\n\n{self.proyecto_actual.name}"
        ) != QMessageBox.Yes:
            return
        self.player.stop()
        self.player.setSource(QUrl())
        QApplication.processEvents()
        shutil.rmtree(self.proyecto_actual, ignore_errors=True)
        self.proyecto_actual = None
        self._limpiar_carga()
        self._refrescar_historial()

    def closeEvent(self, e):
        if self.hilo and QMessageBox.question(
                self, APP_NOMBRE, "Se estan generando clips. ¿Cerrar de todas formas?"
        ) != QMessageBox.Yes:
            e.ignore()
            return
        if self.trabajador:
            self.trabajador.cancelar()
        self._guardar_ajustes()
        if getattr(self, "bandeja", None):
            self.bandeja.hide()
        e.accept()


def _probar_detector():
    import cv2
    d = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    if d.empty():
        raise RuntimeError("no se cargo el detector de caras")
    return cv2.__version__


def _probar_fuentes():
    fuentes = render.fuentes_incluidas()
    if not fuentes:
        raise RuntimeError("no se encontraron las fuentes incluidas")
    return ", ".join(fuentes)


def _probar_https():
    from PySide6.QtNetwork import QSslSocket
    if not QSslSocket.supportsSsl():
        raise RuntimeError("Qt no tiene soporte TLS: el actualizador no podria conectarse")
    return QSslSocket.activeBackend()


def _probar_svg():
    from PySide6.QtGui import QGuiApplication, QImage
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    pix = tema.icono("sparkles", "#FFFFFF", 24).pixmap(24, 24)
    if pix.isNull():
        raise RuntimeError("los iconos SVG no se pueden dibujar (falta QtSvg)")
    # la palomita de las casillas la carga el CSS como imagen: necesita el plugin de SVG
    if QImage(str(tema.carpeta_iconos() / "check-blanco.svg")).isNull():
        raise RuntimeError("falta el plugin de imagenes SVG (qsvg)")
    return f"{len(list(tema.carpeta_iconos().glob('*.svg')))} iconos"


def autoprueba() -> int:
    """Verifica que el .exe trae todo lo necesario (lo usa GitHub Actions).
    Escribe el resultado en autoprueba.txt junto al ejecutable."""
    lineas, ok = [], True
    pruebas = {
        "ffmpeg": lambda: motor.ruta_ffmpeg(),
        "Capa de codigo": _probar_capa_codigo,
        "yt_dlp (en la capa de codigo)": _probar_yt_dlp_en_codigo,
        "ctranslate2": lambda: __import__("ctranslate2").__version__,
        "faster_whisper + VAD": lambda: __import__("faster_whisper.vad", fromlist=["x"])
            .get_speech_timestamps(__import__("numpy").zeros(16000 * 2, dtype="float32")) or "ok",
        "PySide6 multimedia": lambda: QMediaPlayer.__name__,
        "OpenCV detector de caras": _probar_detector,
        "fuentes incluidas": _probar_fuentes,
        "HTTPS (actualizaciones)": _probar_https,
        "Iconos SVG": _probar_svg,
        "GPU NVIDIA (informativo)": lambda: gpu.info_gpu() or "sin tarjeta NVIDIA (normal en CI)",
    }
    for nombre, f in pruebas.items():
        try:
            lineas.append(f"OK    {nombre}: {f()}")
        except Exception as e:
            ok = False
            lineas.append(f"FALLO {nombre}: {type(e).__name__}: {e}")
    lineas.append("RESULTADO: " + ("OK" if ok else "FALLO"))
    (motor.carpeta_app() / "autoprueba.txt").write_text("\n".join(lineas), encoding="utf-8")
    print("\n".join(lineas))
    return 0 if ok else 1


def iniciar_tema(app: QApplication):
    """Estilo Fusion + nuestro tema. Tambien lo usan las pruebas automaticas."""
    global TEMA
    app.setStyle("Fusion")
    modo = QSettings(APP_AUTOR, APP_NOMBRE).value("tema", "sistema")
    if "--tema" in sys.argv:                       # para pruebas: --tema claro|oscuro
        modo = sys.argv[sys.argv.index("--tema") + 1]
    TEMA = tema.GestorTema(app, modo)
    editor.TEMA = TEMA
    TEMA.aplicar()
    for archivo in render.fuentes_incluidas().values():  # para verlas en el editor
        QFontDatabase.addApplicationFont(str(archivo))
    return TEMA


def confirmar_arranque():
    """La ventana ya se ve: esta version del codigo funciona. El lanzador marco la carpeta
    con '.probando'; si no la borramos, la proxima vez la considerara rota."""
    carpeta = os.environ.get("CLIPEADOR_CODIGO")
    if carpeta:
        try:
            (Path(carpeta) / ".probando").unlink(missing_ok=True)
        except OSError:
            pass


def _probar_capa_codigo():
    carpeta = os.environ.get("CLIPEADOR_CODIGO")
    if not getattr(sys, "frozen", False):
        return "modo desarrollo (python app.py)"
    if not carpeta:
        raise RuntimeError("la app no se abrio con el lanzador")
    huella = (motor.carpeta_app() / "runtime.txt").read_text(encoding="utf-8").strip()
    return f"v{os.environ.get('CLIPEADOR_VERSION_CODIGO')} desde {carpeta} | motor {huella}"


def _probar_yt_dlp_en_codigo():
    import yt_dlp
    origen = Path(yt_dlp.__file__).resolve()
    if getattr(sys, "frozen", False) and "codigo" not in origen.parts:
        raise RuntimeError(f"yt_dlp se cargo desde el motor ({origen}), no desde el codigo")
    return f"{yt_dlp.version.__version__} ({origen.parent.parent.name})"


def main():
    if "--autoprueba" in sys.argv:
        resultado = autoprueba()
        if resultado == 0:
            confirmar_arranque()      # todo bien: esta version de codigo no esta rota
        sys.exit(resultado)
    if os.name == "nt":  # icono correcto en la barra de tareas de Windows
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("QuttaDev.Clipeador")
        except Exception:
            pass
    # si el lanzador ya intento abrir otra version, la QApplication puede existir
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_NOMBRE)
    app.setOrganizationName(APP_AUTOR)
    iniciar_tema(app)
    w = Ventana()
    w.show()
    confirmar_arranque()
    if "--captura" in sys.argv:  # usado solo para pruebas automaticas
        QTimer.singleShot(1500, lambda: (w.grab().save(sys.argv[-1]), app.quit()))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
