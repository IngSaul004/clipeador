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

from PySide6.QtCore import QObject, QSettings, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QFontDatabase, QIcon, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QTextBrowser, QDialog, QMessageBox, QPlainTextEdit,
                               QProgressBar, QProgressDialog, QPushButton, QSlider, QSpinBox, QSplitter,
                               QVBoxLayout, QWidget)

import actualizador
import editor
import gpu
import motor
import render
from motor import (APP_AUTOR, APP_NOMBRE, APP_VERSION, MODELOS_WHISPER, Cancelado,
                   ErrorClipeador, Motor, Opciones)


def recurso(nombre: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", motor.carpeta_app()))
    return str(base / "recursos" / nombre)


def abrir_en_explorador(ruta: Path):
    """Abre la carpeta y, en Windows, deja seleccionado el archivo."""
    if os.name == "nt" and ruta.is_file():
        subprocess.Popen(["explorer", "/select,", str(ruta)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(ruta if ruta.is_dir() else ruta.parent)))


# ---------------------------------------------------------------------------
# Estilo visual QuttaDev (tema oscuro)
# ---------------------------------------------------------------------------
VIOLETA = "#8B5CF6"
CIAN = "#22D3EE"
ESTILO = f"""
* {{ font-family: 'Segoe UI', 'Inter', sans-serif; font-size: 13px; color: #E5E7EB; }}
QMainWindow, QWidget#raiz, QDialog {{ background: #0F1117; }}
QTabWidget::pane {{ background: #171A23; border: 1px solid #262A36; border-radius: 10px; top: -1px; }}
QTabWidget > QWidget > QWidget {{ background: #171A23; }}
QTabBar::tab {{ background: #0F1117; color: #9CA3AF; padding: 9px 18px; margin-right: 4px;
    border: 1px solid #262A36; border-bottom: none; border-top-left-radius: 8px;
    border-top-right-radius: 8px; }}
QTabBar::tab:selected {{ background: #171A23; color: white; border-color: {VIOLETA}; }}
QTableWidget {{ background: #0F1117; alternate-background-color: #141720; gridline-color: #262A36;
    border: 1px solid #2D3240; border-radius: 8px; selection-background-color: #2A2250; }}
QHeaderView::section {{ background: #171A23; color: #9CA3AF; border: none; padding: 6px; }}
QProgressDialog QLabel, QMessageBox QLabel {{ color: #E5E7EB; }}
QFrame#panel {{ background: #171A23; border: 1px solid #262A36; border-radius: 12px; }}
QLabel#titulo {{ font-size: 22px; font-weight: 700; color: white; }}
QLabel#marca {{ color: {CIAN}; font-weight: 600; }}
QLabel#version {{ color: #6B7280; }}
QLabel#seccion {{ font-size: 15px; font-weight: 700; color: white; }}
QLabel#tenue {{ color: #9CA3AF; }}
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {{
    background: #0F1117; border: 1px solid #2D3240; border-radius: 8px; padding: 7px; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {VIOLETA}; }}
QComboBox QAbstractItemView {{ background: #171A23; selection-background-color: {VIOLETA}; }}
QPushButton {{ background: #232736; border: 1px solid #2D3240; border-radius: 8px;
    padding: 8px 14px; }}
QPushButton:hover {{ background: #2C3142; border-color: {VIOLETA}; }}
QPushButton:disabled {{ color: #4B5563; background: #1A1D27; }}
QPushButton#principal {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 {VIOLETA}, stop:1 {CIAN}); border: none; color: white; font-weight: 700;
    font-size: 15px; padding: 12px; }}
QPushButton#principal:disabled {{ background: #2C3142; color: #6B7280; }}
QPushButton#peligro:hover {{ border-color: #EF4444; color: #FCA5A5; }}
QProgressBar {{ background: #0F1117; border: 1px solid #2D3240; border-radius: 8px;
    text-align: center; height: 22px; }}
QProgressBar::chunk {{ border-radius: 7px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 {VIOLETA}, stop:1 {CIAN}); }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ background: #1D2130; border-radius: 10px; margin: 4px; padding: 6px; }}
QListWidget::item:selected {{ background: #2A2250; border: 1px solid {VIOLETA}; }}
QListWidget::item:hover {{ background: #252A3A; }}
QCheckBox::indicator {{ width: 18px; height: 18px; }}
QSlider::groove:horizontal {{ height: 6px; background: #2D3240; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {VIOLETA}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: white; width: 14px; margin: -5px 0; border-radius: 7px; }}
QSplitter::handle {{ background: #0F1117; width: 8px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #2D3240; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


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


# ---------------------------------------------------------------------------
# Aviso de actualizacion
# ---------------------------------------------------------------------------
class DialogoActualizacion(QDialog):
    def __init__(self, act: "actualizador.Actualizador", info: dict, parent):
        super().__init__(parent)
        self.act, self.info, self.ventana = act, info, parent
        self.setWindowTitle("Actualización disponible")
        self.resize(560, 460)
        v = QVBoxLayout(self)
        v.setSpacing(12)
        v.addWidget(etiqueta(f"🎉 Nueva versión {info['version']} disponible", "titulo"))
        v.addWidget(etiqueta(f"Tienes la versión {APP_VERSION}. Novedades:", "tenue"))
        notas = QTextBrowser()
        notas.setOpenExternalLinks(True)
        notas.setMarkdown(info["notas"] or "_Sin notas._")
        notas.setStyleSheet("background:#171A23; border:1px solid #262A36; border-radius:8px; padding:8px;")
        v.addWidget(notas, 1)
        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.hide()
        v.addWidget(self.barra)
        self.lbl = etiqueta("", "tenue")
        v.addWidget(self.lbl)

        fila = QHBoxLayout()
        self.btn_omitir = QPushButton("Omitir esta versión")
        self.btn_omitir.clicked.connect(self._omitir)
        fila.addWidget(self.btn_omitir)
        fila.addStretch()
        self.btn_luego = QPushButton("Más tarde")
        self.btn_luego.clicked.connect(self._cerrar)
        fila.addWidget(self.btn_luego)
        self.btn_ok = QPushButton("⬇ Actualizar ahora")
        self.btn_ok.setObjectName("principal")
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
        self.lbl.setText("Instalando... la app se cerrará y volverá a abrir sola.")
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
        self.resize(1320, 820)
        self.ajustes = QSettings(APP_AUTOR, APP_NOMBRE)
        self.hilo = None
        self.trabajador = None
        self.proyecto_actual: Path | None = None
        self.datos_proyecto: dict = {}

        raiz = QWidget()
        raiz.setObjectName("raiz")
        self.setCentralWidget(raiz)
        v = QVBoxLayout(raiz)
        v.setContentsMargins(16, 12, 16, 16)
        v.setSpacing(12)
        v.addLayout(self._encabezado())

        div = QSplitter(Qt.Horizontal)
        div.addWidget(self._panel_generar())
        div.addWidget(self._panel_galeria())
        div.addWidget(self._panel_reproductor())
        div.setSizes([360, 420, 540])
        div.setChildrenCollapsible(False)
        v.addWidget(div, 1)

        self._cargar_ajustes()
        self._refrescar_historial()

        self.actualizador = actualizador.Actualizador(self)
        self.actualizador.hay_actualizacion.connect(self._hay_actualizacion)
        self.actualizador.al_dia.connect(lambda: QMessageBox.information(
            self, APP_NOMBRE, f"Ya tienes la última versión ({APP_VERSION})."))
        self.actualizador.error.connect(self._error_actualizacion)
        if "--sin-actualizar" not in sys.argv:
            QTimer.singleShot(2500, self.actualizador.buscar)
        self._para_actualizar = False
        QTimer.singleShot(0, self._revisar_gpu)

    # -----------------------------------------------------------------------
    # GPU NVIDIA
    # -----------------------------------------------------------------------
    def _revisar_gpu(self):
        self.info_gpu = gpu.info_gpu()
        if not self.info_gpu:
            self.lbl_gpu.setText("Aceleración: CPU (no se detectó tarjeta NVIDIA)")
            return
        nombre = self.info_gpu["nombre"].replace("NVIDIA GeForce ", "")
        if gpu.instalada():
            self.lbl_gpu.setText(f"⚡ GPU lista: {nombre}")
            self.lbl_gpu.setStyleSheet(f"color: {CIAN};")
            self.chk_gpu.show()
            self.btn_gpu.hide()
        else:
            self.lbl_gpu.setText(f"⚡ {nombre} detectada, falta activarla")
            self.btn_gpu.show()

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
            self.estado.setText("Activación de GPU cancelada (lo descargado se reutiliza si reintentas).")
        elif error:
            QMessageBox.warning(self, APP_NOMBRE, f"No se pudo activar la GPU:\n{error}")
        else:
            msg = "¡GPU activada! Ahora Whisper usará tu tarjeta NVIDIA."
            if self.modelo.currentText() in ("tiny", "base", "small"):
                if QMessageBox.question(
                        self, APP_NOMBRE, msg + "\n\nCon GPU puedes usar el modelo "
                        "'large-v3-turbo', mucho más preciso y aun así rápido. ¿Cambiar a ese?"
                ) == QMessageBox.Yes:
                    self.modelo.setCurrentText("large-v3-turbo")
            else:
                QMessageBox.information(self, APP_NOMBRE, msg)

    def _hay_actualizacion(self, info):
        manual = self.actualizador._manual
        if not manual and self.ajustes.value("omitir_version") == info["version"]:
            return
        self.btn_update.setText(f"⬆ Actualizar a v{info['version']}")
        self.btn_update.setStyleSheet(f"border-color: {CIAN}; color: {CIAN};")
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

    # -- encabezado ---------------------------------------------------------
    def _encabezado(self):
        h = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(QPixmap(recurso("logo_128.png")).scaled(
            40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        h.addWidget(logo)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(etiqueta(APP_NOMBRE, "titulo"))
        fila = QHBoxLayout()
        fila.setSpacing(10)
        fila.addWidget(etiqueta(f"by {APP_AUTOR}", "marca"))
        fila.addWidget(etiqueta(f"v{APP_VERSION}", "version"))
        fila.addStretch()
        col.addLayout(fila)
        h.addLayout(col)
        h.addStretch()
        self.btn_update = QPushButton("🔄 Buscar actualizaciones")
        self.btn_update.clicked.connect(lambda: self.actualizador.buscar(manual=True))
        h.addWidget(self.btn_update)
        b = QPushButton("📂  Carpeta de clips")
        b.clicked.connect(lambda: abrir_en_explorador(self._carpeta_salida()))
        h.addWidget(b)
        return h

    # -- columna 1: generar -------------------------------------------------
    def _panel_generar(self):
        p = panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(16, 16, 16, 16)
        v.setSpacing(10)
        v.addWidget(etiqueta("Nuevo proyecto", "seccion"))
        v.addWidget(etiqueta("Pega el link de tu directo (YouTube, Twitch, Kick) "
                             "o abre tu grabacion de OBS.", "tenue"))
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("https://...  o  C:\\Videos\\directo.mp4")
        self.entrada.returnPressed.connect(self.generar)
        v.addWidget(self.entrada)
        b = QPushButton("🎞  Abrir archivo de video...")
        b.clicked.connect(self._elegir_archivo)
        v.addWidget(b)

        g = QGridLayout()
        g.setVerticalSpacing(8)
        self.n_clips = QSpinBox(minimum=1, maximum=30, value=5)
        self.duracion = QSpinBox(minimum=10, maximum=180, value=45, suffix=" s")
        self.modelo = QComboBox()
        self.modelo.addItems(MODELOS_WHISPER)
        self.modelo.setToolTip("tiny/base: rapido, menos preciso\n"
                               "small: equilibrado (recomendado)\n"
                               "medium/large-v3: mas preciso, necesita buena PC o GPU")
        self.idioma = QComboBox()
        self.idioma.addItems(["es", "en", "pt"])
        self.formato = QComboBox()
        for clave, texto in render.FORMATOS.items():
            self.formato.addItem(texto, clave)
        self.formato.setToolTip("Cámara arriba: busca tu webcam y la pone arriba del juego.\n"
                                "Si no la encuentra, usa el juego completo.")
        self.subtitulos = QCheckBox("Subtitulos automaticos")
        for i, (txt, w) in enumerate([("Clips", self.n_clips), ("Duracion", self.duracion),
                                      ("Modelo IA", self.modelo), ("Idioma", self.idioma)]):
            g.addWidget(etiqueta(txt, "tenue"), i, 0)
            g.addWidget(w, i, 1)
        g.addWidget(etiqueta("Formato", "tenue"), 4, 0)
        g.addWidget(self.formato, 4, 1)
        g.addWidget(self.subtitulos, 5, 0, 1, 2)
        self.filtrar = QCheckBox("Ignorar audio del juego / ruido")
        self.filtrar.setToolTip("Descarta frases que Whisper no está seguro de que dijiste tú:\n"
                                "música, efectos, voces del juego, alucinaciones.")
        g.addWidget(self.filtrar, 6, 0, 1, 2)
        self.lbl_pista = etiqueta("Pista de tu voz", "tenue")
        self.pista = QComboBox()
        self.pista.setToolTip("Si grabaste con OBS usando pistas separadas, elige la pista donde\n"
                              "SOLO está tu micrófono. El clip final usa la pista 1 (mezcla completa).")
        g.addWidget(self.lbl_pista, 7, 0)
        g.addWidget(self.pista, 7, 1)
        self.lbl_pista.hide()
        self.pista.hide()
        v.addLayout(g)
        self._timer_pistas = QTimer(self, singleShot=True, interval=400)
        self._timer_pistas.timeout.connect(self._revisar_pistas)
        self.entrada.textChanged.connect(lambda *_: self._timer_pistas.start())

        # --- aceleracion por GPU ---
        fila = QHBoxLayout()
        self.lbl_gpu = etiqueta("Revisando tarjeta de video...", "tenue")
        self.lbl_gpu.setWordWrap(True)
        fila.addWidget(self.lbl_gpu, 1)
        self.chk_gpu = QCheckBox("Usar GPU")
        self.chk_gpu.setChecked(True)
        self.chk_gpu.hide()
        fila.addWidget(self.chk_gpu)
        self.btn_gpu = QPushButton("⚡ Activar GPU")
        self.btn_gpu.setToolTip("Descarga las librerías oficiales de NVIDIA (cuBLAS y cuDNN)\n"
                                "para que Whisper use tu tarjeta. Solo se hace una vez.")
        self.btn_gpu.clicked.connect(self._activar_gpu)
        self.btn_gpu.hide()
        fila.addWidget(self.btn_gpu)
        v.addLayout(fila)

        fila = QHBoxLayout()
        self.lbl_salida = etiqueta("", "tenue")
        self.lbl_salida.setWordWrap(True)
        fila.addWidget(self.lbl_salida, 1)
        b = QPushButton("Cambiar")
        b.clicked.connect(self._elegir_salida)
        fila.addWidget(b)
        v.addLayout(fila)

        self.btn_generar = QPushButton("✨  Generar clips")
        self.btn_generar.setObjectName("principal")
        self.btn_generar.clicked.connect(self.generar)
        v.addWidget(self.btn_generar)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setObjectName("peligro")
        self.btn_cancelar.clicked.connect(self.cancelar)
        self.btn_cancelar.hide()
        v.addWidget(self.btn_cancelar)

        self.barra = QProgressBar()
        self.barra.setRange(0, 1000)
        self.barra.setFormat("")
        v.addWidget(self.barra)
        self.estado = etiqueta("Listo para trabajar.", "tenue")
        self.estado.setWordWrap(True)
        v.addWidget(self.estado)
        self.registro = QPlainTextEdit(readOnly=True)
        self.registro.setMaximumBlockCount(500)
        self.registro.setFont(QFont("Consolas", 9))
        v.addWidget(self.registro, 1)
        return p

    # -- columna 2: galeria -------------------------------------------------
    def _panel_galeria(self):
        p = panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(16, 16, 16, 16)
        v.addWidget(etiqueta("Mis clips", "seccion"))
        fila = QHBoxLayout()
        self.historial = QComboBox()
        self.historial.currentIndexChanged.connect(self._cambiar_proyecto)
        fila.addWidget(self.historial, 1)
        b = QPushButton("⟳")
        b.setToolTip("Recargar")
        b.setFixedWidth(40)
        b.clicked.connect(self._refrescar_historial)
        fila.addWidget(b)
        v.addLayout(fila)
        self.lbl_proyecto = etiqueta("", "tenue")
        self.lbl_proyecto.setWordWrap(True)
        v.addWidget(self.lbl_proyecto)

        self.lista = QListWidget()
        self.lista.setIconSize(QSize(68, 120))
        self.lista.setSpacing(2)
        self.lista.currentRowChanged.connect(self._seleccionar_clip)
        v.addWidget(self.lista, 1)

        fila = QHBoxLayout()
        b = QPushButton("📂 Abrir carpeta")
        b.clicked.connect(lambda: self.proyecto_actual and abrir_en_explorador(self.proyecto_actual))
        fila.addWidget(b)
        b = QPushButton("💾 Exportar todos...")
        b.clicked.connect(self._exportar_todos)
        fila.addWidget(b)
        v.addLayout(fila)
        b = QPushButton("🗑 Eliminar proyecto")
        b.setObjectName("peligro")
        b.clicked.connect(self._eliminar_proyecto)
        v.addWidget(b)
        return p

    # -- columna 3: reproductor --------------------------------------------
    def _panel_reproductor(self):
        p = panel()
        v = QVBoxLayout(p)
        v.setContentsMargins(16, 16, 16, 16)
        self.lbl_clip = etiqueta("Selecciona un clip", "seccion")
        v.addWidget(self.lbl_clip)

        self.video = QVideoWidget()
        self.video.setStyleSheet("background: black; border-radius: 10px;")
        self.video.setMinimumHeight(300)
        v.addWidget(self.video, 1)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video)
        self.player.positionChanged.connect(self._pos_cambio)
        self.player.durationChanged.connect(lambda d: self.posicion.setRange(0, d))
        self.player.playbackStateChanged.connect(self._estado_player)

        fila = QHBoxLayout()
        self.btn_play = QPushButton("▶")
        self.btn_play.setFixedWidth(48)
        self.btn_play.clicked.connect(self._play_pausa)
        fila.addWidget(self.btn_play)
        self.posicion = QSlider(Qt.Horizontal)
        self.posicion.sliderMoved.connect(self.player.setPosition)
        fila.addWidget(self.posicion, 1)
        self.lbl_tiempo = etiqueta("0:00 / 0:00", "tenue")
        fila.addWidget(self.lbl_tiempo)
        self.volumen = QSlider(Qt.Horizontal)
        self.volumen.setRange(0, 100)
        self.volumen.setValue(80)
        self.volumen.setFixedWidth(80)
        self.volumen.valueChanged.connect(lambda x: self.audio.setVolume(x / 100))
        self.audio.setVolume(0.8)
        fila.addWidget(etiqueta("🔊"))
        fila.addWidget(self.volumen)
        v.addLayout(fila)

        self.detalle = etiqueta("", "tenue")
        self.detalle.setWordWrap(True)
        v.addWidget(self.detalle)
        self.texto_clip = QPlainTextEdit(readOnly=True)
        self.texto_clip.setPlaceholderText("Aqui aparece lo que dices en el clip "
                                           "(util para el titulo y la descripcion).")
        self.texto_clip.setMaximumHeight(110)
        v.addWidget(self.texto_clip)

        fila = QHBoxLayout()
        self.btn_editar = QPushButton("✏️ Editar clip")
        self.btn_editar.setObjectName("principal")
        self.btn_editar.setToolTip("Editar subtítulos, fuente, colores y recuadro de la cámara")
        self.btn_editar.clicked.connect(self._editar_clip)
        v.addWidget(self.btn_editar)
        self.btn_guardar = QPushButton("💾 Guardar como...")
        self.btn_guardar.clicked.connect(self._guardar_clip)
        self.btn_ver = QPushButton("📂 Mostrar en carpeta")
        self.btn_ver.clicked.connect(lambda: self._clip_actual() and
                                     abrir_en_explorador(self._clip_actual()))
        self.btn_copiar = QPushButton("📋 Copiar texto")
        self.btn_copiar.clicked.connect(
            lambda: QApplication.clipboard().setText(self.texto_clip.toPlainText()))
        self.btn_borrar = QPushButton("🗑")
        self.btn_borrar.setObjectName("peligro")
        self.btn_borrar.setFixedWidth(44)
        self.btn_borrar.setToolTip("Eliminar este clip")
        self.btn_borrar.clicked.connect(self._eliminar_clip)
        for b in (self.btn_guardar, self.btn_ver, self.btn_copiar, self.btn_borrar):
            fila.addWidget(b)
        v.addLayout(fila)
        self._habilitar_clip(False)
        return p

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
        self.subtitulos.setChecked(a.value("subtitulos", "true") in ("true", True))
        self.lbl_salida.setText(f"Guardar en: {self._carpeta_salida()}")

    def _guardar_ajustes(self):
        a = self.ajustes
        a.setValue("clips", self.n_clips.value())
        a.setValue("duracion", self.duracion.value())
        a.setValue("modelo", self.modelo.currentText())
        a.setValue("idioma", self.idioma.currentText())
        a.setValue("formato", self.formato.currentData())
        a.setValue("usar_gpu", "true" if self.chk_gpu.isChecked() else "false")
        a.setValue("filtrar", "true" if self.filtrar.isChecked() else "false")
        if self.pista.isVisible():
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
            self.lbl_salida.setText(f"Guardar en: {d}")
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
        opciones = Opciones(
            fuente=fuente, clips=self.n_clips.value(), duracion=self.duracion.value(),
            modelo=self.modelo.currentText(), idioma=self.idioma.currentText(),
            formato=self.formato.currentData(), subtitulos=self.subtitulos.isChecked(),
            estilo=self._estilo_default(), carpeta_salida=self._carpeta_salida(),
            usar_gpu=self.chk_gpu.isChecked(), filtrar_ruido=self.filtrar.isChecked(),
            pista_voz=self.pista.currentData() if self.pista.isVisible() else 0)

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

    def cancelar(self):
        if self.trabajador:
            self.estado.setText("Cancelando... (termina el paso actual)")
            self.btn_cancelar.setEnabled(False)
            self.trabajador.cancelar()

    def _trabajando(self, si: bool):
        self.btn_generar.setEnabled(not si)
        self.btn_cancelar.setVisible(si)
        self.btn_cancelar.setEnabled(True)
        self.entrada.setEnabled(not si)
        if si:
            self.barra.setValue(0)
            self.barra.setFormat("%p%")

    def _progreso(self, pct: float, msg: str):
        self.barra.setValue(int(pct * 10))
        self.estado.setText(msg)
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
        self.estado.setText("✅ ¡Clips listos!")
        self._refrescar_historial(seleccionar=Path(carpeta))
        QApplication.alert(self)

    def _fallo(self, msg: str):
        self.estado.setText("❌ Hubo un problema.")
        self.registro.appendPlainText("\n" + msg)
        QMessageBox.warning(self, APP_NOMBRE, msg)

    def _cancelado(self):
        self.estado.setText("Cancelado.")
        self.barra.setValue(0)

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
            self.historial.addItem("Aun no tienes proyectos")
            self.proyecto_actual = None
            self.lista.clear()
            self.lbl_proyecto.setText("Genera tu primer proyecto en el panel de la izquierda.")

    def _cambiar_proyecto(self, idx: int):
        ruta = self.historial.itemData(idx)
        if not ruta:
            return
        self.player.stop()
        self.player.setSource(QUrl())
        self.proyecto_actual = Path(ruta)
        self.datos_proyecto = motor.leer_proyecto(self.proyecto_actual)
        clips = self.datos_proyecto.get("clips", [])
        self.lbl_proyecto.setText(f"{self.datos_proyecto.get('titulo', '')}\n"
                                  f"{len(clips)} clips · {self.datos_proyecto.get('creado', '')}")
        self.lista.clear()
        for i, c in enumerate(clips, 1):
            mini = self.proyecto_actual / Path(c["archivo"]).with_suffix(".jpg").name
            item = QListWidgetItem(
                f"Clip {i}\n⏱ {c['inicio']}  ·  {c['duracion_s']:.0f} s\n⭐ puntaje {c['puntaje']}")
            if mini.exists():
                item.setIcon(QIcon(str(mini)))
            self.lista.addItem(item)
        if clips:
            self.lista.setCurrentRow(0)
        else:
            self._habilitar_clip(False)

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
        self.lbl_clip.setText(f"Clip {fila + 1}")
        self.detalle.setText(f"Empieza en {c['inicio']} del directo · {c['duracion_s']:.0f} s · "
                             f"puntaje {c['puntaje']}\n{c['archivo']}")
        self.texto_clip.setPlainText(c.get("lo_que_dices", ""))
        self.player.setSource(QUrl.fromLocalFile(str(self._clip_actual())))
        self.player.play()
        self._habilitar_clip(True)

    def _habilitar_clip(self, si: bool):
        for b in (self.btn_guardar, self.btn_ver, self.btn_copiar, self.btn_borrar, self.btn_play,
                  self.btn_editar):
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
        self.btn_play.setText("⏸" if estado == QMediaPlayer.PlayingState else "▶")

    def _pos_cambio(self, pos):
        if not self.posicion.isSliderDown():
            self.posicion.setValue(pos)
        f = lambda ms: f"{ms // 60000}:{ms // 1000 % 60:02}"
        self.lbl_tiempo.setText(f"{f(pos)} / {f(self.player.duration())}")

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
        clips[fila]["subtitulos"] = r["subtitulos"]
        clips[fila]["lo_que_dices"] = " ".join(x["t"] for x in r["subtitulos"])
        if r["todos"]:
            datos["estilo"], datos["diseno"] = r["estilo"], r["diseno"]
            for c in clips:
                c.pop("estilo", None)
                c.pop("diseno", None)
            indices = list(range(len(clips)))
        else:
            clips[fila]["estilo"], clips[fila]["diseno"] = r["estilo"], r["diseno"]
            indices = [fila]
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
        self.estado.setText("❌ Error al renderizar." if error else "✅ Clip actualizado.")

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
        d = QFileDialog.getExistingDirectory(self, "Exportar todos los clips a...",
                                             str(Path.home() / "Downloads"))
        if not d:
            return
        n = 0
        for c in self.datos_proyecto.get("clips", []):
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


def autoprueba() -> int:
    """Verifica que el .exe trae todo lo necesario (lo usa GitHub Actions).
    Escribe el resultado en autoprueba.txt junto al ejecutable."""
    lineas, ok = [], True
    pruebas = {
        "ffmpeg": lambda: motor.ruta_ffmpeg(),
        "yt_dlp": lambda: __import__("yt_dlp").version.__version__,
        "ctranslate2": lambda: __import__("ctranslate2").__version__,
        "faster_whisper + VAD": lambda: __import__("faster_whisper.vad", fromlist=["x"])
            .get_speech_timestamps(__import__("numpy").zeros(16000 * 2, dtype="float32")) or "ok",
        "PySide6 multimedia": lambda: QMediaPlayer.__name__,
        "OpenCV detector de caras": _probar_detector,
        "fuentes incluidas": _probar_fuentes,
        "HTTPS (actualizaciones)": _probar_https,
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


def main():
    if "--autoprueba" in sys.argv:
        sys.exit(autoprueba())
    if os.name == "nt":  # icono correcto en la barra de tareas de Windows
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("QuttaDev.Clipeador")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NOMBRE)
    app.setOrganizationName(APP_AUTOR)
    app.setStyle("Fusion")
    app.setStyleSheet(ESTILO)
    for archivo in render.fuentes_incluidas().values():  # para verlas en el editor
        QFontDatabase.addApplicationFont(str(archivo))
    w = Ventana()
    w.show()
    if "--captura" in sys.argv:  # usado solo para pruebas automaticas
        QTimer.singleShot(1500, lambda: (w.grab().save(sys.argv[-1]), app.quit()))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
