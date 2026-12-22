"""
CLIPEADOR - App de escritorio - by QuttaDev

    python app.py

La ventana NO hace el trabajo pesado: se lo pide al Motor (motor.py) en un
hilo aparte. Si lo hiciera en el hilo principal, la ventana se congelaria
("No responde") mientras Whisper transcribe.
"""

import json
import os
import shutil
import threading
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QRectF, QSettings, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QKeySequence,
                           QPainter, QPainterPath, QPen, QPixmap, QShortcut)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QtAudio
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
                               QProgressBar, QProgressDialog, QPushButton, QScrollArea, QSlider,
                               QSpinBox, QSplitter, QStackedWidget, QStyle, QStyledItemDelegate,
                               QSystemTrayIcon, QTextBrowser, QVBoxLayout, QWidget)

import actualizador
import ayuda
import ayuda_ui
import palabras_ui
import publicar_ui
from ayuda_ui import BotonAyuda, con_ayuda, descripcion, titulo_opcion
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
    b = QPushButton(texto)
    if nombre:
        b.setObjectName(nombre)
    if icono:
        if rol is None:
            rol = "#FFFFFF" if nombre == "principal" else "acento" if nombre == "secundario" else "texto2"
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
    return etiqueta(texto.upper(), "subseccion")


# ---------------------------------------------------------------------------
# Tarjeta de clip en la galeria (se dibuja a mano: miniatura, titulo, datos, puntaje)
# ---------------------------------------------------------------------------
class TarjetaClip(QStyledItemDelegate):
    """Tarjeta de cada clip. El marcador (arriba a la derecha) se puede tocar directo."""
    ALTO = 112
    marcar = Signal(int)

    @staticmethod
    def zona_marca(rect) -> QRectF:
        r = rect.adjusted(4, 4, -4, -4)
        return QRectF(r.right() - 38, r.y() + 6, 32, 32)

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

        # fondo de la tarjeta
        fondo = c["seleccion"] if seleccionado else c["elevado"] if encima else c["superficie2"]
        p.setPen(QPen(QColor(c["acento"] if seleccionado else c["borde"]), 1.2))
        p.setBrush(QColor(fondo))
        p.drawRoundedRect(QRectF(r), 12, 12)

        # miniatura vertical con esquinas redondeadas
        mini = QRectF(r.x() + 8, r.y() + 8, 54, r.height() - 16)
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

        x = int(mini.right()) + 14
        # titulo
        # el tema define la letra en PIXELES (13px), asi que aqui tambien usamos pixeles;
        # pointSizeF() devolveria -1 y la letra saldria diminuta
        f = QFont(opcion.font)
        f.setPixelSize(15)
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.setPen(QColor(c["texto"]))
        p.drawText(x, r.y() + 30, d.get("titulo", ""))

        # datos: reloj + inicio + duracion
        f.setPixelSize(12)
        f.setWeight(QFont.Normal)
        p.setFont(f)
        p.drawPixmap(x, r.y() + 42, pixmap_icono("clock", "tenue", 14))
        p.setPen(QColor(c["texto2"]))
        p.drawText(x + 20, r.y() + 54, d.get("sub", ""))

        # puntaje en una "pastilla"
        texto = f"{d.get('puntaje', 0):.0f}"
        ancho = p.fontMetrics().horizontalAdvance(texto) + 34
        pastilla = QRectF(x, r.y() + 66, ancho, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["acento_suave"]))
        p.drawRoundedRect(pastilla, 12, 12)
        p.drawPixmap(int(pastilla.x() + 8), int(pastilla.y() + 5), pixmap_icono("star", "acento", 14))
        p.setPen(QColor(c["acento"]))
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.drawText(pastilla.adjusted(26, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, texto)

        # marcador: lleno si es un clip "bueno"; contorno solo al pasar el mouse
        zona = self.zona_marca(opcion.rect)
        if d.get("marcado"):
            p.drawPixmap(int(zona.x() + 6), int(zona.y() + 6), pixmap_icono("bookmark-lleno", "acento", 20))
        elif encima or seleccionado:
            p.drawPixmap(int(zona.x() + 6), int(zona.y() + 6), pixmap_icono("bookmark", "tenue", 20))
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
        self.resize(1360, 860)
        self.setMinimumSize(1100, 700)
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
        v.setContentsMargins(18, 14, 18, 18)
        v.setSpacing(14)
        v.addLayout(self._encabezado())

        div = QSplitter(Qt.Horizontal)
        div.addWidget(self._panel_generar())
        div.addWidget(self._panel_galeria())
        div.addWidget(self._panel_reproductor())
        div.setSizes([390, 400, 550])
        div.setChildrenCollapsible(False)
        v.addWidget(div, 1)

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
                                "Puedes cambiarlo cuando quieras con la campana de arriba.")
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
        self.btn_notif.setIcon(ic("bell" if activas else "bell-off", "texto2"))
        self.btn_notif.setIconSize(QSize(18, 18))
        self.btn_notif.setToolTip(
            ("Notificaciones activadas" if activas else "Notificaciones desactivadas")
            + "\nClic para " + ("desactivarlas" if activas else "activarlas"))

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

    # -----------------------------------------------------------------------
    # GPU NVIDIA
    # -----------------------------------------------------------------------
    def _revisar_gpu(self):
        self.info_gpu = gpu.info_gpu()
        if not self.info_gpu:
            self.ico_gpu.poner("cpu", "tenue")
            self.lbl_gpu.setText("CPU · no se detectó tarjeta NVIDIA")
            return
        nombre = self.info_gpu["nombre"].replace("NVIDIA GeForce ", "")
        if gpu.instalada():
            self.ico_gpu.poner("zap", "acento2")
            self.lbl_gpu.setText(f"GPU lista · {nombre}")
            self.lbl_gpu.setObjectName("acento")
            self.chk_gpu.show()
            self.btn_gpu.hide()
        else:
            self.ico_gpu.poner("zap", "tenue")
            self.lbl_gpu.setText(f"{nombre} detectada")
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
        self.btn_update.setText(f"Actualizar a v{info['version']}")
        self.btn_update.setObjectName("secundario")
        _ICONOS.append((self.btn_update, "circle-arrow-up", "acento", 18))
        self.btn_update.setIcon(ic("circle-arrow-up", "acento"))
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
        h = QHBoxLayout()
        h.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(QPixmap(recurso("logo_128.png")).scaled(
            38, 38, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        h.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(etiqueta(APP_NOMBRE, "titulo"))
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(etiqueta(f"by {APP_AUTOR}", "marca"))
        fila.addWidget(etiqueta(f"v{APP_VERSION}", "version"))
        fila.addStretch()
        col.addLayout(fila)
        h.addLayout(col)
        h.addStretch()

        self.btn_tema = boton("", nombre="plano", tip="Tema de la app")
        menu = QMenu(self)
        for modo, texto, icono_m in (("sistema", "Igual que Windows", "monitor"),
                                      ("claro", "Claro", "sun"), ("oscuro", "Oscuro", "moon")):
            accion = menu.addAction(texto)
            accion.setData((modo, icono_m))
            accion.triggered.connect(lambda _=False, m=modo: self._poner_tema(m))
        self.menu_tema = menu
        self.btn_tema.setMenu(menu)
        self.btn_tema.setStyleSheet("QPushButton::menu-indicator { width: 0; }")
        h.addWidget(self.btn_tema)
        self._icono_tema()

        self.btn_notif = boton("", nombre="plano")
        self.btn_notif.clicked.connect(self._alternar_notificaciones)
        h.addWidget(self.btn_notif)
        self.btn_ayuda = boton("Ayuda", "book-open", "plano")
        menu = QMenu(self)
        menu.addAction(ic("sparkles", "texto2", 16), "Primeros pasos", self._bienvenida)
        menu.addAction(ic("book-open", "texto2", 16), "Guía completa", lambda: self._guia(0))
        menu.addSeparator()
        for i, (icono_g, titulo_g, _) in enumerate(ayuda.GUIA[1:], 1):
            menu.addAction(ic(icono_g, "texto2", 16), titulo_g, lambda _=False, k=i: self._guia(k))
        self.btn_ayuda.setMenu(menu)
        self.btn_ayuda.setStyleSheet("QPushButton::menu-indicator { width: 0; }")
        h.addWidget(self.btn_ayuda)
        self.btn_update = boton("Buscar actualizaciones", "refresh-cw", "plano")
        self.btn_update.clicked.connect(lambda: self.actualizador.buscar(manual=True))
        h.addWidget(self.btn_update)
        b = boton("Carpeta de clips", "folder-open")
        b.clicked.connect(lambda: abrir_en_explorador(self._carpeta_salida()))
        h.addWidget(b)
        return h

    def _poner_tema(self, modo):
        self.ajustes.setValue("tema", modo)
        if TEMA:
            TEMA.poner_modo(modo)

    def _icono_tema(self):
        if not TEMA:
            return
        nombre = {"sistema": "monitor", "claro": "sun", "oscuro": "moon"}[TEMA.modo]
        self.btn_tema.setIcon(ic(nombre, "texto2"))
        self.btn_tema.setIconSize(QSize(18, 18))
        for a in self.menu_tema.actions():
            modo, icono_m = a.data()
            a.setIcon(ic(icono_m, "acento" if modo == TEMA.modo else "texto2", 16))

    # -----------------------------------------------------------------------
    # Columna 1: nuevo proyecto
    # -----------------------------------------------------------------------
    def _panel_generar(self):
        p = panel()
        exterior = QVBoxLayout(p)
        exterior.setContentsMargins(0, 0, 0, 0)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # OJO: siempre con selector (#nombre). Un "background: transparent" sin selector
        # se hereda a TODOS los hijos y borra el fondo de botones y campos.
        area.setObjectName("area_generar")
        area.setStyleSheet("#area_generar { background: transparent; }")
        area.viewport().setAutoFillBackground(False)
        contenido = QWidget()
        contenido.setObjectName("contenido_generar")
        contenido.setStyleSheet("#contenido_generar { background: transparent; }")
        area.setWidget(contenido)
        exterior.addWidget(area, 1)

        # pie fijo: el boton principal y el progreso SIEMPRE visibles (no se van con el scroll)
        pie = QWidget()
        pie.setObjectName("pie_generar")
        pie.setStyleSheet("#pie_generar { background: transparent; }")
        pv = QVBoxLayout(pie)
        pv.setContentsMargins(18, 4, 18, 18)
        pv.setSpacing(8)
        exterior.addWidget(pie)

        v = QVBoxLayout(contenido)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(10)
        v.addWidget(titulo_opcion("Nuevo proyecto", "entrada", "seccion"))
        d = etiqueta("Pega el link de tu directo (YouTube, Twitch, Kick) o abre tu grabación de OBS.",
                     "tenue")
        d.setWordWrap(True)
        v.addWidget(d)

        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("https://...   o   C:\\Videos\\directo.mp4")
        self._accion_link = self.entrada.addAction(ic("link", "tenue", 16), QLineEdit.LeadingPosition)
        _ICONOS.append((self._accion_link, "link", "tenue", 16))
        self.entrada.returnPressed.connect(self.generar)
        v.addWidget(self.entrada)
        b = boton("Abrir archivo de video", "folder-open")
        b.clicked.connect(self._elegir_archivo)
        v.addWidget(b)

        # --- clips ---
        v.addSpacing(6)
        v.addWidget(subseccion("Clips"))
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        self.n_clips = QSpinBox(minimum=1, maximum=30, value=5)
        self.duracion = QSpinBox(minimum=10, maximum=180, value=45, suffix=" s")
        g.addWidget(titulo_opcion("Cantidad", "cantidad"), 0, 0)
        g.addWidget(titulo_opcion("Duración", "duracion"), 0, 1)
        g.addWidget(self.n_clips, 1, 0)
        g.addWidget(self.duracion, 1, 1)
        self.formato = QComboBox()
        for clave, texto in render.FORMATOS.items():
            self.formato.addItem(texto, clave)
        self.formato.setToolTip("Cámara arriba: busca tu webcam y la pone arriba del juego.\n"
                                "Si no la encuentra, usa el juego completo.")
        self.formato.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.formato.setMinimumContentsLength(12)
        g.addWidget(titulo_opcion("Formato", "formato"), 2, 0, 1, 2)
        g.addWidget(self.formato, 3, 0, 1, 2)
        v.addLayout(g)
        self.desc_formato = descripcion()
        v.addWidget(self.desc_formato)
        self.formato.currentIndexChanged.connect(lambda *_: self.desc_formato.setText(
            ayuda.FORMATOS.get(self.formato.currentData(), "")))
        self.subtitulos = QCheckBox("Subtítulos automáticos")
        v.addWidget(con_ayuda(self.subtitulos, "subtitulos"))

        # --- IA ---
        v.addSpacing(6)
        v.addWidget(subseccion("Inteligencia artificial"))
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        self.modelo = QComboBox()
        self.modelo.addItems(MODELOS_WHISPER)
        self.modelo.setToolTip("tiny/base: rápido, menos preciso\n"
                               "small: equilibrado (recomendado sin GPU)\n"
                               "large-v3-turbo: el mejor con GPU NVIDIA\n"
                               "large-v3: el más preciso, el más lento")
        self.idioma = QComboBox()
        self.idioma.addItems(["es", "en", "pt"])
        g.addWidget(titulo_opcion("Modelo", "modelo"), 0, 0)
        g.addWidget(titulo_opcion("Idioma", "idioma"), 0, 1)
        g.addWidget(self.modelo, 1, 0)
        g.addWidget(self.idioma, 1, 1)
        g.setColumnStretch(0, 2)
        g.setColumnStretch(1, 1)
        v.addLayout(g)
        self.desc_modelo = descripcion()
        v.addWidget(self.desc_modelo)
        self.modelo.currentTextChanged.connect(
            lambda m: self.desc_modelo.setText(ayuda.MODELOS.get(m, "")))

        chip = QFrame()
        chip.setObjectName("chip")
        fila = QHBoxLayout(chip)
        fila.setContentsMargins(10, 8, 8, 8)
        fila.setSpacing(8)
        self.ico_gpu = IconoLabel("cpu", "tenue", 16)
        fila.addWidget(self.ico_gpu)
        self.lbl_gpu = etiqueta("Revisando tarjeta de video...", "tenue")
        self.lbl_gpu.setWordWrap(True)
        fila.addWidget(self.lbl_gpu, 1)
        self.chk_gpu = QCheckBox("Usar")
        self.chk_gpu.setChecked(True)
        self.chk_gpu.hide()
        fila.addWidget(self.chk_gpu)
        self.btn_gpu = boton("Activar GPU", "zap", "secundario",
                             tip="Descarga las librerías oficiales de NVIDIA (cuBLAS y cuDNN)\n"
                                 "para que Whisper use tu tarjeta. Solo se hace una vez.")
        self.btn_gpu.clicked.connect(self._activar_gpu)
        self.btn_gpu.hide()
        fila.addWidget(self.btn_gpu)
        fila.addWidget(BotonAyuda("gpu"))
        v.addWidget(chip)

        # --- palabras clave propias ---
        fila = QHBoxLayout()
        self.btn_palabras = boton("Palabras clave", "hash", tip=ayuda.OPCIONES["palabras_clave"]["corto"])
        self.btn_palabras.clicked.connect(self._palabras)
        fila.addWidget(self.btn_palabras, 1)
        fila.addWidget(BotonAyuda("palabras_clave"))
        v.addLayout(fila)
        self._texto_palabras()

        # --- segunda pasada para los subtitulos ---
        self.subs_precisos = QCheckBox("Subtítulos precisos")
        self.subs_precisos.setToolTip(ayuda.OPCIONES["subs_precisos"]["corto"])
        v.addWidget(con_ayuda(self.subs_precisos, "subs_precisos"))

        # --- filtros ---
        v.addSpacing(6)
        v.addWidget(subseccion("Qué ignorar"))
        self.filtrar = QCheckBox("Audio del juego y ruido")
        self.filtrar.setToolTip("Descarta frases que Whisper no está seguro de que dijiste tú:\n"
                                "música, efectos, voces del juego, alucinaciones.")
        v.addWidget(con_ayuda(self.filtrar, "filtrar"))
        self.musica = QCheckBox("Música (intros, canciones)")
        self.musica.setToolTip("Detecta los tramos donde suena una canción y no hace clips ahí.")
        v.addWidget(con_ayuda(self.musica, "musica"))
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(8)
        self.saltar_inicio = QSpinBox(minimum=0, maximum=120, suffix=" min")
        self.saltar_inicio.setToolTip("Ignora el inicio del directo (pantalla de 'empezamos pronto').")
        self.saltar_final = QSpinBox(minimum=0, maximum=120, suffix=" min")
        self.saltar_final.setToolTip("Ignora el final del directo (despedida, canción de salida).")
        g.addWidget(titulo_opcion("Primeros minutos", "saltar"), 0, 0)
        g.addWidget(etiqueta("Últimos minutos", "muy_tenue"), 0, 1)
        g.addWidget(self.saltar_inicio, 1, 0)
        g.addWidget(self.saltar_final, 1, 1)
        v.addLayout(g)

        self.lbl_pista = titulo_opcion("Pista de tu voz", "pista")
        self.pista = QComboBox()
        self.pista.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.pista.setToolTip("Si grabaste con OBS usando pistas separadas, elige la pista donde\n"
                              "SOLO está tu micrófono. El clip final usa la pista 1 (mezcla completa).")
        v.addWidget(self.lbl_pista)
        v.addWidget(self.pista)
        self.lbl_pista.hide()
        self.pista.hide()
        self._timer_pistas = QTimer(self, singleShot=True, interval=400)
        self._timer_pistas.timeout.connect(self._revisar_pistas)
        self.entrada.textChanged.connect(lambda *_: self._timer_pistas.start())

        # --- salida ---
        v.addSpacing(6)
        v.addWidget(separador())
        fila = QHBoxLayout()
        fila.setSpacing(8)
        fila.addWidget(IconoLabel("folder", "tenue", 16))
        self.lbl_salida = etiqueta("", "muy_tenue")
        self.lbl_salida.setWordWrap(True)
        fila.addWidget(self.lbl_salida, 1)
        b = boton("Cambiar", nombre="plano")
        b.clicked.connect(self._elegir_salida)
        fila.addWidget(b)
        fila.addWidget(BotonAyuda("salida"))
        v.addLayout(fila)

        v.addStretch()

        pv.addWidget(separador())
        self.btn_generar = boton("Generar clips", "sparkles", "principal")
        self.btn_generar.clicked.connect(self.generar)
        pv.addWidget(self.btn_generar)
        self.btn_cancelar = boton("Cancelar", "x", "peligro")
        self.btn_cancelar.clicked.connect(self.cancelar)
        self.btn_cancelar.hide()
        pv.addWidget(self.btn_cancelar)
        self.pasos = ayuda_ui.IndicadorPasos()
        self.pasos.hide()
        pv.addWidget(self.pasos)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setTextVisible(False)
        pv.addWidget(self.barra)
        self.estado = etiqueta("Listo para trabajar.", "tenue")
        self.estado.setWordWrap(True)
        pv.addWidget(self.estado)
        self.registro = QPlainTextEdit(readOnly=True)
        self.registro.setObjectName("registro")
        self.registro.setMaximumBlockCount(500)
        self.registro.setFixedHeight(96)
        self.registro.setPlaceholderText("Aquí verás cada paso del proceso.")
        pv.addWidget(self.registro)
        return p

    # -----------------------------------------------------------------------
    # Columna 2: galeria
    # -----------------------------------------------------------------------
    def _panel_galeria(self):
        p = panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(10)
        v.addWidget(titulo_opcion("Mis clips", "puntaje", "seccion"))
        fila = QHBoxLayout()
        self.historial = QComboBox()
        self.historial.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.historial.setMinimumContentsLength(10)
        self.historial.currentIndexChanged.connect(self._cambiar_proyecto)
        fila.addWidget(self.historial, 1)
        b = boton("", "refresh-cw", "icono", tip="Recargar")
        b.clicked.connect(self._refrescar_historial)
        fila.addWidget(b)
        v.addLayout(fila)
        self.lbl_proyecto = etiqueta("", "muy_tenue")
        self.lbl_proyecto.setWordWrap(True)
        v.addWidget(self.lbl_proyecto)

        self.pila_galeria = QStackedWidget()
        vacio = QWidget()
        vv = QVBoxLayout(vacio)
        vv.addStretch()
        ico = IconoLabel("film", "tenue", 44)
        vv.addWidget(ico, 0, Qt.AlignHCenter)
        t = etiqueta("Aún no tienes clips", "seccion")
        t.setAlignment(Qt.AlignCenter)
        vv.addWidget(t)
        t = etiqueta("1. Pega el link de tu directo a la izquierda.<br>"
                     "2. Presiona <b>Generar clips</b>.<br>"
                     "3. Aquí aparecerán tus clips para revisarlos.", "tenue")
        t.setAlignment(Qt.AlignCenter)
        vv.addWidget(t)
        b = boton("Ver la guía rápida", "book-open", "secundario")
        b.clicked.connect(self._bienvenida)
        vv.addSpacing(6)
        vv.addWidget(b, 0, Qt.AlignHCenter)
        vv.addStretch()
        self.pila_galeria.addWidget(vacio)

        self.lista = QListWidget()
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

        fila = QHBoxLayout()
        fila.setSpacing(8)
        self.btn_mas = boton("Generar más", "list-plus", "secundario",
                             tip="Agrega clips nuevos sin repetir momentos")
        self.btn_mas.clicked.connect(lambda: self._generar_mas(reemplazar=False))
        fila.addWidget(self.btn_mas, 1)
        self.btn_otra_vez = boton("Volver a generar", "shuffle",
                                  tip="Borra estos clips y saca otros distintos")
        self.btn_otra_vez.clicked.connect(lambda: self._generar_mas(reemplazar=True))
        fila.addWidget(self.btn_otra_vez, 1)
        fila.addWidget(BotonAyuda("generar_mas"))
        v.addLayout(fila)

        fila = QHBoxLayout()
        b = boton("Abrir carpeta", "folder-open")
        b.clicked.connect(lambda: self.proyecto_actual and abrir_en_explorador(self.proyecto_actual))
        fila.addWidget(b)
        b = boton("Exportar", "download", tip="Copiar los clips a otra carpeta")
        b.clicked.connect(self._exportar_todos)
        fila.addWidget(b)
        b = boton("", "trash-2", "peligro", tip="Eliminar proyecto completo")
        b.clicked.connect(self._eliminar_proyecto)
        fila.addWidget(b)
        v.addLayout(fila)
        return p

    # -----------------------------------------------------------------------
    # Columna 3: reproductor
    # -----------------------------------------------------------------------
    def _panel_reproductor(self):
        p = panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(10)
        fila = QHBoxLayout()
        self.lbl_clip = etiqueta("Selecciona un clip", "seccion")
        fila.addWidget(self.lbl_clip, 1)
        self.detalle = etiqueta("", "muy_tenue")
        self.detalle.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.detalle.setMinimumWidth(150)
        fila.addWidget(self.detalle)
        v.addLayout(fila)

        marco = QFrame()
        marco.setStyleSheet("background: #000; border-radius: 12px;")
        mv = QVBoxLayout(marco)
        mv.setContentsMargins(0, 0, 0, 0)
        self.video = QVideoWidget()
        self.video.setMinimumHeight(300)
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
        self.btn_play = boton("", "play", "icono", tip="Reproducir / pausar (espacio)")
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

        v.addWidget(subseccion("Lo que dices en el clip"))
        self.texto_clip = QPlainTextEdit(readOnly=True)
        self.texto_clip.setPlaceholderText("Útil para el título y la descripción del Short.")
        self.texto_clip.setMaximumHeight(96)
        v.addWidget(self.texto_clip)

        fila = QHBoxLayout()
        fila.setSpacing(8)
        self.btn_editar = boton("Editar clip", "pencil", "principal",
                                tip=ayuda.OPCIONES["editar"]["corto"])
        self.btn_editar.clicked.connect(self._editar_clip)
        fila.addWidget(self.btn_editar, 1)
        self.btn_publicar = boton("Publicar", "send", "secundario",
                                  tip=ayuda.OPCIONES["publicar"]["corto"])
        self.btn_publicar.clicked.connect(self._publicar)
        fila.addWidget(self.btn_publicar)
        self.btn_marcar = boton("", "bookmark", "icono")
        self.btn_marcar.clicked.connect(lambda: self._alternar_marca())
        fila.addWidget(self.btn_marcar)
        self.btn_guardar = boton("", "download", "icono", tip="Guardar como...")
        self.btn_guardar.clicked.connect(self._guardar_clip)
        self.btn_ver = boton("", "folder-open", "icono", tip="Mostrar en carpeta")
        self.btn_ver.clicked.connect(lambda: self._clip_actual() and
                                     abrir_en_explorador(self._clip_actual()))
        self.btn_copiar = boton("", "copy", "icono", tip="Copiar texto")
        self.btn_copiar.clicked.connect(
            lambda: QApplication.clipboard().setText(self.texto_clip.toPlainText()))
        self.btn_borrar = boton("", "trash-2", "peligro", tip="Eliminar este clip")
        self.btn_borrar.clicked.connect(self._eliminar_clip)
        for b in (self.btn_guardar, self.btn_ver, self.btn_copiar, self.btn_borrar):
            fila.addWidget(b)
        v.addLayout(fila)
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
        self.btn_palabras.setText(f"Palabras clave ({n} tuyas)" if n else "Palabras clave")

    def _limpiar_carga(self):
        """Borra el registro, la barra y los pasos de la ultima generacion (ya no aplican)."""
        if self.hilo:
            return                       # si se esta generando, eso si importa
        self.registro.clear()
        self.barra.setValue(0)
        self.pasos.hide()
        self._estado("Listo para trabajar.")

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
        self.idioma.setCurrentText(a.value("idioma", "es"))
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
        a.setValue("idioma", self.idioma.currentText())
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
            modelo=self.modelo.currentText(), idioma=self.idioma.currentText(),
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
                                    "anterior. Genera uno nuevo desde el panel izquierdo.")
            return
        clips = datos.get("clips", [])
        marcados = [c for c in clips if c.get("marcado")]
        borrar = [c for c in clips if not c.get("marcado")]
        if reemplazar and not borrar:
            QMessageBox.information(self, "Volver a generar", "Todos los clips están marcados, así "
                                    "que no hay nada que reemplazar.\nUsa 'Generar más' para "
                                    "agregar clips nuevos.")
            return
        if reemplazar and QMessageBox.question(
                self, "Volver a generar",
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
            idioma=datos.get("idioma", self.idioma.currentText())))

    def cancelar(self):
        if self.trabajador:
            self.estado.setText("Cancelando... (termina el paso actual)")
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
            self.pasos.show()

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
            self.historial.addItem(p.name, str(p))
        idx = next((i for i, p in enumerate(proyectos) if actual and p == actual), 0)
        self.historial.blockSignals(False)
        if proyectos:
            self.historial.setCurrentIndex(idx)
            self._cambiar_proyecto(idx)
        else:
            self.historial.addItem("Aún no tienes proyectos")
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
                "sub": f"Desde {c['inicio']}  ·  {c['duracion_s']:.0f} s",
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
        self.lbl_proyecto.setText(f"{self.datos_proyecto.get('titulo', '')}  ·  "
                                  f"{len(clips)} clip{'' if len(clips) == 1 else 's'}"
                                  + (f" ({marcados} marcado{'' if marcados == 1 else 's'})"
                                     if marcados else "")
                                  + f" · {self.datos_proyecto.get('creado', '')}")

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
        menu.addAction(ic("pencil", "texto2", 16), "Editar clip", self._editar_clip)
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
                  self.btn_editar, self.btn_publicar, self.btn_marcar):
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
        # --- recorte: mover inicio/fin y ajustar los subtitulos al nuevo rango ---
        if (r["inicio_s"], r["fin_s"]) != (clip["inicio_s"], clip["fin_s"]):
            trans = None
            ruta_t = Path(datos.get("transcripcion", ""))
            if ruta_t.is_file():
                trans = json.loads(ruta_t.read_text(encoding="utf-8"))
            subs = render.ajustar_subtitulos(subs, clip["inicio_s"], clip["fin_s"], r["inicio_s"],
                                             r["fin_s"], trans, r["estilo"].get("palabras", 3))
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
            self.estado.setText(f"Guardado: {destino}")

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
        self.estado.setText(f"{n} clips exportados a {d}")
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
