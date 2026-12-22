"""
EDITOR DE CLIP - by QuttaDev

Ventana para ajustar un clip ya creado:
    - Subtitulos: editar texto y tiempos mientras escuchas el clip (ver editor_video.py)
    - Estilo: fuente, tamano, colores, borde, sombra, mayusculas, altura
    - Camara: formato y recuadro de la webcam (dibujandolo con el mouse)

No renderiza nada por si mismo: devuelve los cambios y la ventana principal
renderiza en segundo plano (para no congelar la app).
"""

import copy
import json
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QFont, QFontDatabase, QKeySequence,
                           QPainter, QPen, QPixmap, QShortcut)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog,
                               QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QSlider, QSpinBox,
                               QStackedWidget, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

import ayuda_ui
import marca as MC
import motor
import musica as M
import render
from editor_video import ReproductorSubtitulos

TEMA = None   # lo asigna app.iniciar_tema() (gestor de tema claro/oscuro)


def _ic(nombre, rol="texto2", tam=16):
    from PySide6.QtGui import QIcon
    return TEMA.icono(nombre, rol, tam) if TEMA else QIcon()


def _c(rol, defecto):
    return TEMA.colores.get(rol, defecto) if TEMA else defecto


def _boton(texto, icono=None, nombre=None, rol=None):
    b = QPushButton(texto)
    if nombre:
        b.setObjectName(nombre)
    if icono:
        b.setIcon(_ic(icono, rol or ("#FFFFFF" if nombre == "principal" else "texto2")))
    b.setCursor(Qt.PointingHandCursor)
    return b


# ---------------------------------------------------------------------------
# Selector del recuadro de la camara
# ---------------------------------------------------------------------------
class SelectorCamara(QWidget):
    """Muestra un fotograma y deja dibujar / mover / redimensionar un rectangulo.
    El rectangulo se guarda en PIXELES DEL VIDEO ORIGINAL, no de la pantalla."""
    cambio = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(480, 270)
        self.setMouseTracking(True)
        self.imagen = QPixmap()
        self.rect_video: list | None = None   # [x, y, w, h] en pixeles del video
        self._accion = None
        self._origen = QPoint()
        self._rect_inicio = None

    def poner_imagen(self, ruta: str):
        self.imagen = QPixmap(ruta)
        self.update()

    # conversion pantalla <-> video
    def _area(self) -> QRect:
        if self.imagen.isNull():
            return QRect()
        tam = self.imagen.size().scaled(self.size(), Qt.KeepAspectRatio)
        return QRect((self.width() - tam.width()) // 2, (self.height() - tam.height()) // 2,
                     tam.width(), tam.height())

    def _escala(self):
        a = self._area()
        return (self.imagen.width() / a.width()) if a.width() else 1.0

    def _a_pantalla(self, r) -> QRect:
        a, e = self._area(), self._escala()
        return QRect(int(a.x() + r[0] / e), int(a.y() + r[1] / e), int(r[2] / e), int(r[3] / e))

    def _a_video(self, p: QPoint):
        a, e = self._area(), self._escala()
        x = min(max((p.x() - a.x()) * e, 0), self.imagen.width())
        y = min(max((p.y() - a.y()) * e, 0), self.imagen.height())
        return x, y

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(_c("superficie2", "#0F1117")))
        if self.imagen.isNull():
            p.setPen(QColor(_c("tenue", "#9CA3AF")))
            p.drawText(self.rect(), Qt.AlignCenter, "Cargando fotograma...")
            return
        p.drawPixmap(self._area(), self.imagen)
        if self.rect_video:
            r = self._a_pantalla(self.rect_video)
            p.fillRect(self._area(), QColor(0, 0, 0, 110))          # oscurece todo...
            p.drawPixmap(r, self.imagen, QRect(*map(int, self.rect_video)))  # ...menos la camara
            color = QColor(_c("acento2", "#22D3EE"))
            p.setPen(QPen(color, 2))
            p.drawRect(r)
            p.fillRect(QRect(r.bottomRight() - QPoint(9, 9), r.bottomRight()), color)
            p.drawText(r.topLeft() + QPoint(6, 16), "CÁMARA")

    def _zona(self, pos):
        if not self.rect_video:
            return None
        r = self._a_pantalla(self.rect_video)
        if (pos - r.bottomRight()).manhattanLength() < 16:
            return "redimensionar"
        if r.contains(pos):
            return "mover"
        return None

    def mousePressEvent(self, e):
        if self.imagen.isNull():
            return
        self._origen = e.position().toPoint()
        self._accion = self._zona(self._origen) or "dibujar"
        self._rect_inicio = list(self.rect_video) if self.rect_video else None

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if not self._accion:
            z = self._zona(pos)
            self.setCursor({"redimensionar": Qt.SizeFDiagCursor, "mover": Qt.SizeAllCursor}
                           .get(z, Qt.CrossCursor))
            return
        x0, y0 = self._a_video(self._origen)
        x1, y1 = self._a_video(pos)
        W, H = self.imagen.width(), self.imagen.height()
        if self._accion == "dibujar":
            r = [min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)]
        elif self._accion == "mover":
            x, y, w, h = self._rect_inicio
            r = [min(max(x + x1 - x0, 0), W - w), min(max(y + y1 - y0, 0), H - h), w, h]
        else:
            x, y, w, h = self._rect_inicio
            r = [x, y, min(max(w + x1 - x0, 20), W - x), min(max(h + y1 - y0, 20), H - y)]
        self.rect_video = r
        self.update()

    def mouseReleaseEvent(self, _):
        if self._accion and self.rect_video:
            x, y, w, h = self.rect_video
            if w < 30 or h < 30:            # un clic suelto no borra el recuadro anterior
                self.rect_video = self._rect_inicio
            else:
                self.rect_video = [int(x) // 2 * 2, int(y) // 2 * 2, int(w) // 2 * 2, int(h) // 2 * 2]
            self.cambio.emit()
        self._accion = None
        self.update()


# ---------------------------------------------------------------------------
# Boton de color
# ---------------------------------------------------------------------------
class BotonColor(QPushButton):
    cambio = Signal()

    def __init__(self, color="#FFFFFF"):
        super().__init__()
        self.setFixedWidth(90)
        self.poner(color)
        self.clicked.connect(self._elegir)

    def poner(self, color):
        self.color = color.upper()
        texto = "#000" if QColor(color).lightness() > 140 else "#FFF"
        self.setText(self.color)
        self.setStyleSheet(f"background:{color}; color:{texto}; border-radius:6px;")

    def _elegir(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Elige un color")
        if c.isValid():
            self.poner(c.name())
            self.cambio.emit()


class DelegadoSubtitulos(QStyledItemDelegate):
    """Avisa cuando empiezas y terminas de editar una celda (para repetir esa frase)."""
    empieza = Signal(int)
    termina = Signal()

    def createEditor(self, padre, opcion, indice):
        self.empieza.emit(indice.row())
        return super().createEditor(padre, opcion, indice)

    def destroyEditor(self, editor, indice):
        self.termina.emit()
        super().destroyEditor(editor, indice)


# ---------------------------------------------------------------------------
# El editor
# ---------------------------------------------------------------------------
class EditorClip(QDialog):
    def __init__(self, carpeta: Path, datos: dict, indice: int, parent=None):
        super().__init__(parent)
        self.carpeta, self.datos, self.indice = carpeta, datos, indice
        self.clip = datos["clips"][indice]
        self.video = Path(datos["video"])
        self.dims = (datos["ancho"], datos["alto"])
        estilo, diseno = render.config_clip(datos, self.clip)
        self.estilo, self.diseno = dict(estilo), copy.deepcopy(diseno)
        self.resultado = None

        self.setWindowTitle(f"Editar clip {indice + 1}")
        self.resize(1180, 760)
        raiz = QHBoxLayout(self)

        # --- vista previa ---
        # Dos vistas: el reproductor (pestana Subtitulos) y la imagen fija (las demas pestanas)
        volumen = int(QSettings(motor.APP_AUTOR, motor.APP_NOMBRE).value("volumen", 60))
        self.repro = ReproductorSubtitulos(self._filas_subtitulos, _ic, volumen)
        self.repro.fila_activa.connect(self._seguir_fila)
        self.repro.fallo.connect(self._repro_fallo)
        self._repro_roto = False
        self._diseno_repro = None        # diseno con el que se creo la copia para editar
        for viejo in carpeta.glob("_editar_*.mp4"):      # por si la app se cerro de golpe
            try:
                viejo.unlink()
            except OSError:
                pass
        self.vistas = QStackedWidget()
        self.vistas.setFixedWidth(360)
        raiz.addWidget(self.vistas)
        fija = QWidget()
        izq = QVBoxLayout(fija)
        izq.setContentsMargins(0, 0, 0, 0)
        self.preview = QLabel("Vista previa")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(360, 640)
        self.preview.setStyleSheet("background:#000; border-radius:12px; color:#888;")
        izq.addWidget(self.preview)
        b = _boton("Actualizar vista previa", "refresh-cw")
        b.clicked.connect(self.actualizar_preview)
        izq.addWidget(b)
        izq.addStretch()
        self.vistas.addWidget(fija)
        self.vistas.addWidget(self.repro)

        # --- pestanas ---
        der = QVBoxLayout()
        self.tabs = QTabWidget()
        self.tabs.addTab(self._tab_subtitulos(), _ic("captions"), "Subtítulos")
        self.tabs.addTab(self._tab_estilo(), _ic("palette"), "Estilo")
        self.tabs.addTab(self._tab_camara(), _ic("camera"), "Cámara")
        self.tabs.addTab(self._tab_recorte(), _ic("scissors"), "Recorte")
        self.tabs.addTab(self._tab_musica(), _ic("musica"), "Música")
        self.tabs.addTab(self._tab_marca(), _ic("radio"), "Marca")
        self.tabs.currentChanged.connect(self._cambio_tab)
        self.repro.rep.mediaStatusChanged.connect(self._elegir_vista)
        der.addWidget(self.tabs, 1)

        fila = QHBoxLayout()
        fila.addWidget(QLabel("Aplicar estilo, cámara y marca a:"))
        self.aplicar = QComboBox()
        clips = datos["clips"]
        otros = sum(1 for i, c in enumerate(clips) if c.get("marcado") and i != indice)
        self.aplicar.addItem("Solo este clip", "este")
        self.aplicar.addItem(f"Este y los marcados ({otros + 1})", "marcados")
        self.aplicar.addItem(f"Todos los clips ({len(clips)})", "todos")
        if not otros:
            self.aplicar.model().item(1).setEnabled(False)
            self.aplicar.setItemData(1, "Marca clips con el marcador de la lista para usar esta opción",
                                     Qt.ToolTipRole)
        self.aplicar.setCurrentIndex(1 if otros else 0)
        self.aplicar.setToolTip("Subtítulos, recorte y música son siempre SOLO de este clip.\n"
                                "Esto decide a qué clips se copian el estilo de letra, la cámara\n"
                                "y la marca del canal.")
        fila.addWidget(self.aplicar)
        fila.addWidget(ayuda_ui.BotonAyuda("ed_aplicar"))
        fila.addStretch()
        b = QPushButton("Cancelar")
        b.clicked.connect(self.reject)
        fila.addWidget(b)
        b = _boton("Guardar y renderizar", "save", "principal")
        b.clicked.connect(self._guardar)
        fila.addWidget(b)
        der.addLayout(fila)
        raiz.addLayout(der, 1)

        # la vista previa se actualiza sola 0.5 s despues del ultimo cambio
        self._timer = QTimer(self, singleShot=True, interval=500)
        self._timer.timeout.connect(self.actualizar_preview)
        QTimer.singleShot(100, self.actualizar_preview)
        QTimer.singleShot(150, self._preparar_repro)
        for tecla, fn in (("Ctrl+Space", self.repro.play_pausa), ("Ctrl+R", self._oir_fila)):
            QShortcut(QKeySequence(tecla), self, activated=fn)

    # -----------------------------------------------------------------------
    # Pestana Subtitulos
    # -----------------------------------------------------------------------
    def _tab_subtitulos(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._intro("Selecciona una fila para escucharla. Doble clic para "
                                "editarla: la frase se repite mientras escribes.", "ed_subtitulos"))
        self.tabla = QTableWidget(0, 3)
        self.tabla.setHorizontalHeaderLabels(["Inicio", "Fin", "Texto"])
        self.tabla.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tabla.setColumnWidth(0, 80)
        self.tabla.setColumnWidth(1, 80)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setAlternatingRowColors(True)
        for s in self.clip.get("subtitulos", []):
            self._agregar_fila(s["i"], s["f"], s["t"])
        self._delegado = DelegadoSubtitulos(self.tabla)
        self._delegado.empieza.connect(lambda fila: self._oir_fila(fila, repetir=True))
        self._delegado.termina.connect(self.repro.dejar_de_repetir)
        self.tabla.setItemDelegate(self._delegado)
        self.tabla.currentCellChanged.connect(self._fila_elegida)
        self.tabla.cellClicked.connect(self._fila_clic)
        self.tabla.itemChanged.connect(self._celda_cambio)
        v.addWidget(self.tabla, 1)

        fila = QHBoxLayout()
        for texto, icono, fn in (("Agregar", "plus", self._nueva_fila),
                                 ("Quitar", "minus", self._quitar_fila),
                                 ("Unir con la siguiente", "merge", self._unir_filas)):
            b = _boton(texto, icono)
            b.clicked.connect(fn)
            fila.addWidget(b)
        fila.addStretch()
        v.addLayout(fila)

        fila = QHBoxLayout()
        b = _boton("Escuchar frase", "headphones")
        b.setToolTip("Vuelve a reproducir la fila seleccionada (Ctrl+R)")
        b.clicked.connect(lambda: self._oir_fila())
        fila.addWidget(b)
        for texto, paso, tip in (("−0.1 s", -0.1, "El subtítulo aparece ANTES (si sale atrasado)"),
                                 ("+0.1 s", 0.1, "El subtítulo aparece DESPUÉS (si sale adelantado)")):
            b = _boton(texto)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, x=paso: self._mover_fila(x))
            fila.addWidget(b)
        fila.addStretch()
        v.addLayout(fila)

        fila = QHBoxLayout()
        fila.addWidget(QLabel("Palabras por subtítulo:"))
        self.palabras = QSpinBox(minimum=1, maximum=10, value=int(self.estilo.get("palabras", 3)))
        fila.addWidget(self.palabras)
        self.btn_redividir = _boton("Volver a dividir desde la transcripción", "rotate-ccw")
        self.btn_redividir.clicked.connect(self._redividir)
        self.btn_redividir.setEnabled(Path(self.datos.get("transcripcion", "")).is_file())
        self.btn_redividir.setToolTip("Rehace los subtítulos de este clip con N palabras cada uno.\n"
                                      "Se pierden las ediciones de texto que hayas hecho.")
        fila.addWidget(self.btn_redividir)
        fila.addStretch()
        v.addLayout(fila)
        return w

    # -- reproductor de la pestana Subtitulos --
    def _tiempos(self, r):
        """(inicio, fin, texto) de una fila, o None si los numeros estan mal escritos."""
        try:
            return (float(self.tabla.item(r, 0).text().replace(",", ".")),
                    float(self.tabla.item(r, 1).text().replace(",", ".")),
                    self.tabla.item(r, 2).text())
        except (ValueError, AttributeError):
            return None

    def _filas_subtitulos(self):
        return [(r, *t) for r in range(self.tabla.rowCount()) if (t := self._tiempos(r))]

    def _preparar_repro(self):
        """Crea la copia sin subtitulos (o la rehace si cambiaste la camara o el formato)."""
        diseno = self.leer_diseno()
        if self._repro_roto or diseno == self._diseno_repro:
            return
        self._diseno_repro = copy.deepcopy(diseno)
        self.repro.preparar(self.video, self.clip["inicio_s"], self.clip["fin_s"], self.carpeta,
                            diseno, self.dims, self.datos.get("pista_clip", 0))

    def _repro_fallo(self, texto):
        """Sin reproductor se puede seguir editando con la imagen fija, como antes."""
        self._repro_roto = True
        self.preview.setToolTip(f"No se pudo preparar el reproductor:\n{texto}")
        self._elegir_vista()
        self._timer.start()

    def _elegir_vista(self, *_):
        con_video = self.tabs.currentIndex() == 0 and self.repro.listo and not self._repro_roto
        self.vistas.setCurrentIndex(1 if con_video else 0)
        if con_video:
            self.repro.refrescar(self.leer_estilo())

    def _oir_fila(self, fila=None, repetir=False):
        t = self._tiempos(self.tabla.currentRow() if fila is None else fila)
        if t and self.tabs.currentIndex() == 0:
            self.repro.frase(t[0], t[1], repetir)

    def _fila_elegida(self, fila, _col, anterior, _col2):
        self._timer.start()
        if fila != anterior:
            self._oir_fila(fila)

    def _fila_clic(self, fila, _col):
        """Clic en la fila que YA estaba seleccionada: tambien se escucha."""
        if self.repro.rep.playbackState() != QMediaPlayer.PlayingState:
            self._oir_fila(fila)

    def _seguir_fila(self, fila):
        """Al reproducir todo el clip, la tabla va marcando la frase que suena."""
        if fila == self.tabla.currentRow() or self.tabla.state() == QAbstractItemView.EditingState:
            return
        self.tabla.blockSignals(True)            # solo marcarla: que no vuelva a reproducirla
        self.tabla.setCurrentCell(fila, 2)
        self.tabla.blockSignals(False)

    def _celda_cambio(self, item):
        self._timer.start()
        t = self._tiempos(item.row())
        if t and item.column() < 2 and item.row() == self.tabla.currentRow():
            self._oir_fila(item.row())           # cambiaste un tiempo: oir como queda

    def _mover_fila(self, paso):
        r = self.tabla.currentRow()
        t = self._tiempos(r)
        if not t:
            return
        paso = max(paso, -t[0])                  # no puede empezar antes del segundo 0
        self.tabla.blockSignals(True)
        self.tabla.item(r, 0).setText(f"{t[0] + paso:.2f}")
        self.tabla.item(r, 1).setText(f"{t[1] + paso:.2f}")
        self.tabla.blockSignals(False)
        self._timer.start()
        self._oir_fila(r)

    @staticmethod
    def _intro(texto, clave):
        """Texto corto al inicio de cada pestana + (?) con la explicacion completa."""
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 4)
        h.setSpacing(6)
        l = QLabel(texto)
        l.setObjectName("tenue")
        l.setWordWrap(True)
        h.addWidget(l, 1)
        h.addWidget(ayuda_ui.BotonAyuda(clave), 0, Qt.AlignTop)
        return w

    def _agregar_fila(self, i, f, t, fila=None):
        fila = self.tabla.rowCount() if fila is None else fila
        self.tabla.blockSignals(True)
        self.tabla.insertRow(fila)
        for col, val in enumerate((f"{i:.2f}", f"{f:.2f}", t)):
            self.tabla.setItem(fila, col, QTableWidgetItem(val))
        self.tabla.blockSignals(False)

    def _nueva_fila(self):
        fila = self.tabla.currentRow()
        subs = self._leer_subtitulos(validar=False)
        i = subs[fila]["f"] if 0 <= fila < len(subs) else 0.0
        self._agregar_fila(i, i + 1.5, "Nuevo texto", fila + 1 if fila >= 0 else None)
        self.tabla.setCurrentCell(fila + 1 if fila >= 0 else self.tabla.rowCount() - 1, 2)
        self.tabla.editItem(self.tabla.currentItem())

    def _quitar_fila(self):
        if self.tabla.currentRow() >= 0:
            self.tabla.removeRow(self.tabla.currentRow())
            self._timer.start()

    def _unir_filas(self):
        r = self.tabla.currentRow()
        if r < 0 or r + 1 >= self.tabla.rowCount():
            return
        texto = f"{self.tabla.item(r, 2).text()} {self.tabla.item(r + 1, 2).text()}"
        self.tabla.item(r, 1).setText(self.tabla.item(r + 1, 1).text())
        self.tabla.item(r, 2).setText(texto)
        self.tabla.removeRow(r + 1)

    def _redividir(self):
        if QMessageBox.question(self, "Volver a dividir",
                                "Se reemplazarán los subtítulos de este clip.\n¿Continuar?") \
                != QMessageBox.Yes:
            return
        trans = json.loads(Path(self.datos["transcripcion"]).read_text(encoding="utf-8"))
        subs = render.dividir_subtitulos(trans, self.clip["inicio_s"], self.clip["fin_s"],
                                         self.palabras.value())
        self.tabla.setRowCount(0)
        for s in subs:
            self._agregar_fila(s["i"], s["f"], s["t"])
        self._timer.start()

    def _leer_subtitulos(self, validar=True):
        subs, duracion = [], self.clip["fin_s"] - self.clip["inicio_s"]
        for r in range(self.tabla.rowCount()):
            try:
                i = float(self.tabla.item(r, 0).text().replace(",", "."))
                f = float(self.tabla.item(r, 1).text().replace(",", "."))
            except (ValueError, AttributeError):
                if validar:
                    raise ValueError(f"Fila {r + 1}: el inicio y el fin deben ser números (ej. 2.5)")
                continue
            texto = self.tabla.item(r, 2).text().strip() if self.tabla.item(r, 2) else ""
            if validar and f <= i:
                raise ValueError(f"Fila {r + 1}: el fin ({f}) debe ser mayor que el inicio ({i}).")
            if validar and i > duracion:
                raise ValueError(f"Fila {r + 1}: empieza después de que termina el clip "
                                 f"({duracion:.1f} s).")
            if texto:
                subs.append({"i": round(max(i, 0), 2), "f": round(min(f, duracion), 2), "t": texto})
        return sorted(subs, key=lambda s: s["i"])

    # -----------------------------------------------------------------------
    # Pestana Estilo
    # -----------------------------------------------------------------------
    def _tab_estilo(self):
        w = QWidget()
        form = QFormLayout(w)
        form.setVerticalSpacing(12)
        form.addRow(self._intro("Cómo se ven tus subtítulos. Los cambios se ven a la izquierda.",
                                "ed_estilo"))
        e = self.estilo

        self.fuente = QComboBox()
        self.fuente.setMaxVisibleItems(18)
        incluidas = list(render.fuentes_incluidas())
        for fam in incluidas:
            self.fuente.addItem(_ic("star", "acento", 14), fam, fam)
            self.fuente.setItemData(self.fuente.count() - 1, QFont(fam, 13), Qt.FontRole)
        self.fuente.insertSeparator(self.fuente.count())
        for fam in QFontDatabase.families():
            if fam not in incluidas and not fam.startswith("@"):
                self.fuente.addItem(fam, fam)
                self.fuente.setItemData(self.fuente.count() - 1, QFont(fam, 13), Qt.FontRole)
        idx = self.fuente.findData(e["fuente"])
        self.fuente.setCurrentIndex(max(idx, 0))
        form.addRow("Fuente", self.fuente)

        self.tamano = QSpinBox(minimum=20, maximum=220, value=int(e["tamano"]), suffix=" px")
        form.addRow("Tamaño", self.tamano)
        self.color = BotonColor(e["color"])
        form.addRow("Color del texto", self.color)
        self.borde_color = BotonColor(e["borde_color"])
        form.addRow("Color del borde", self.borde_color)
        self.borde = QSpinBox(minimum=0, maximum=20, value=int(e["borde"]), suffix=" px")
        form.addRow("Grosor del borde", self.borde)
        self.sombra = QSpinBox(minimum=0, maximum=15, value=int(e["sombra"]), suffix=" px")
        form.addRow("Sombra", self.sombra)
        self.negrita = QCheckBox("Negrita")
        self.negrita.setChecked(bool(e["negrita"]))
        self.mayus = QCheckBox("TODO EN MAYÚSCULAS")
        self.mayus.setChecked(bool(e["mayusculas"]))
        self.censurar = QCheckBox("Censurar groserías en el texto (p**a). El audio no cambia.")
        self.censurar.setChecked(bool(e.get("censurar", False)))
        fila = QHBoxLayout()
        fila.setSpacing(24)
        fila.addWidget(self.negrita)
        fila.addWidget(self.mayus)
        fila.addStretch()
        form.addRow("", fila)
        form.addRow("", self.censurar)
        self.altura = QSlider(Qt.Horizontal, minimum=10, maximum=97, value=int(e["altura"] * 100))
        fila = QHBoxLayout()
        fila.addWidget(QLabel("arriba"))
        fila.addWidget(self.altura, 1)
        fila.addWidget(QLabel("abajo"))
        form.addRow("Posición vertical", fila)

        fila = QHBoxLayout()
        for nombre, preset in (("Clásico", {"fuente": "Poppins", "color": "#FFFFFF",
                                             "borde_color": "#000000", "borde": 6, "sombra": 0}),
                               ("Gamer amarillo", {"fuente": "Luckiest Guy", "color": "#FFE600",
                                                   "borde_color": "#000000", "borde": 8, "sombra": 3}),
                               ("Impacto", {"fuente": "Anton", "color": "#FFFFFF",
                                            "borde_color": "#8B5CF6", "borde": 7, "sombra": 0}),
                               ("Cómic", {"fuente": "Bangers", "color": "#22D3EE",
                                          "borde_color": "#000000", "borde": 7, "sombra": 4})):
            b = _boton(nombre)
            b.clicked.connect(lambda _=False, p=preset: self._aplicar_preset(p))
            fila.addWidget(b)
        fila.addStretch()
        form.addRow("Estilos rápidos", fila)

        self.btn_default = _boton("Usar este estilo para los próximos proyectos", "star", "secundario",
                                  "acento")
        form.addRow("", self.btn_default)

        for senal in (self.fuente.currentIndexChanged, self.tamano.valueChanged,
                      self.borde.valueChanged, self.sombra.valueChanged, self.negrita.toggled,
                      self.mayus.toggled, self.censurar.toggled, self.altura.valueChanged, self.color.cambio,
                      self.borde_color.cambio):
            senal.connect(lambda *_: hasattr(self, "_timer") and self._timer.start())
        return w

    def _aplicar_preset(self, p):
        self.fuente.setCurrentIndex(max(self.fuente.findData(p["fuente"]), 0))
        self.color.poner(p["color"])
        self.borde_color.poner(p["borde_color"])
        self.borde.setValue(p["borde"])
        self.sombra.setValue(p["sombra"])
        self._timer.start()

    def leer_estilo(self) -> dict:
        return {
            "fuente": self.fuente.currentData() or "Poppins",
            "tamano": self.tamano.value(), "color": self.color.color,
            "borde_color": self.borde_color.color, "borde": self.borde.value(),
            "sombra": self.sombra.value(), "negrita": self.negrita.isChecked(),
            "mayusculas": self.mayus.isChecked(), "altura": self.altura.value() / 100,
            "palabras": self.palabras.value(), "censurar": self.censurar.isChecked(),
            "marca": self.marca_on.isChecked(), "marca_pos": self.marca_pos.currentData(),
        }

    # -----------------------------------------------------------------------
    # Pestana Camara
    # -----------------------------------------------------------------------
    def _tab_camara(self):
        w = QWidget()
        v = QVBoxLayout(w)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Formato:"))
        self.formato = QComboBox()
        for clave, texto in render.FORMATOS.items():
            self.formato.addItem(texto, clave)
        self.formato.setCurrentIndex(max(self.formato.findData(self.diseno.get("modo")), 0))
        self.formato.currentIndexChanged.connect(lambda *_: self._timer.start())
        fila.addWidget(self.formato, 1)
        v.addLayout(fila)
        v.addWidget(self._intro("Arrastra sobre la imagen para marcar tu webcam.", "ed_camara"))
        self.selector = SelectorCamara()
        self.selector.rect_video = self.diseno.get("camara")
        self.selector.cambio.connect(self._camara_cambio)
        v.addWidget(self.selector, 1)
        fila = QHBoxLayout()
        b = _boton("Detectar automáticamente", "scan-face")
        b.clicked.connect(self._detectar)
        fila.addWidget(b)
        self.lbl_cam = QLabel()
        fila.addWidget(self.lbl_cam, 1)
        v.addLayout(fila)
        self._camara_cambio(sin_preview=True)
        return w

    def _cambio_tab(self, idx):
        self.repro.detener()
        if idx == 0:
            self.player.stop()                   # la prueba de musica
            self._preparar_repro()
        self._elegir_vista()
        self._timer.start()
        if idx == 2 and self.selector.imagen.isNull():
            ruta = self.carpeta / "_fotograma.jpg"
            try:
                render.fotograma(self.video, self.clip["inicio_s"] + 1, ruta)
                self.selector.poner_imagen(str(ruta))
            except render.ErrorRender as e:
                QMessageBox.warning(self, "Cámara", str(e))

    def _camara_cambio(self, sin_preview=False):
        r = self.selector.rect_video
        self.lbl_cam.setText(f"Recuadro: x={r[0]}, y={r[1]}, {r[2]}×{r[3]} px" if r
                             else "Sin recuadro de cámara")
        if r and self.formato.currentData() != "camara":
            self.formato.setCurrentIndex(self.formato.findData("camara"))
        if not sin_preview:
            self._timer.start()

    def _detectar(self):
        QApplication.setOverrideCursor(QCursor(Qt.WaitCursor))
        try:
            dur = self.datos["clips"][-1]["fin_s"] + 60
            r = render.detectar_camara(self.video, dur)
        finally:
            QApplication.restoreOverrideCursor()
        if r:
            self.selector.rect_video = r
            self.selector.update()
            self._camara_cambio()
        else:
            QMessageBox.information(self, "Cámara", "No encontré una cara fija en el video. "
                                                    "Marca el recuadro a mano.")

    def leer_diseno(self) -> dict:
        return {"modo": self.formato.currentData(), "camara": self.selector.rect_video}

    # -----------------------------------------------------------------------
    # Pestana Recorte
    # -----------------------------------------------------------------------
    def _tab_recorte(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._intro("Mueve el inicio y el final del clip: puedes acortarlo o "
                                "alargarlo. Los subtítulos se ajustan solos.", "ed_recorte"))
        self.dur_video = render.duracion_video(self.video) or (self.clip["fin_s"] + 600)
        self._borde = "inicio"
        grid = QFormLayout()
        grid.setVerticalSpacing(14)
        self.sp_ini, fila_ini = self._control_tiempo(self.clip["inicio_s"], "inicio")
        self.sp_fin, fila_fin = self._control_tiempo(self.clip["fin_s"], "fin")
        grid.addRow("Empieza en", fila_ini)
        grid.addRow("Termina en", fila_fin)
        v.addLayout(grid)
        self.lbl_dur = QLabel()
        self.lbl_dur.setObjectName("tenue")
        self.lbl_dur.setWordWrap(True)
        v.addWidget(self.lbl_dur)
        b = _boton("Volver al recorte original", "rotate-ccw")
        b.clicked.connect(lambda: (self.sp_ini.setValue(self.clip["inicio_s"]),
                                   self.sp_fin.setValue(self.clip["fin_s"])))
        v.addWidget(b, 0, Qt.AlignLeft)
        v.addStretch()
        self._rango_cambio()
        return w

    def _control_tiempo(self, valor, borde):
        sp = QDoubleSpinBox(minimum=0, maximum=self.dur_video, decimals=1, singleStep=0.5,
                            value=valor, suffix=" s")
        sp.setKeyboardTracking(False)
        lbl = QLabel(M.mmss(valor))
        lbl.setObjectName("muy_tenue")
        lbl.setMinimumWidth(48)
        fila = QHBoxLayout()
        fila.addWidget(sp)
        fila.addSpacing(6)
        fila.addWidget(lbl)
        for paso in (-5, -1, 1, 5):
            b = _boton(f"{paso:+d} s")
            b.setFixedWidth(52)
            b.clicked.connect(lambda _=False, x=paso, c=sp: c.setValue(c.value() + x))
            fila.addWidget(b)
        fila.addStretch()
        sp.valueChanged.connect(lambda val, l=lbl, b=borde: (l.setText(M.mmss(val)),
                                                              setattr(self, "_borde", b),
                                                              self._rango_cambio()))
        return sp, fila

    def leer_rango(self):
        if not hasattr(self, "sp_ini"):
            return self.clip["inicio_s"], self.clip["fin_s"]
        return round(self.sp_ini.value(), 2), round(self.sp_fin.value(), 2)

    def _rango_cambio(self):
        ini, fin = self.leer_rango()
        dur = fin - ini
        avisos = []
        if dur < 3:
            avisos.append("Muy corto: mínimo 3 segundos.")
        elif dur > 180:
            avisos.append("Más de 3 minutos: YouTube ya no lo cuenta como Short.")
        elif dur > 60:
            avisos.append("Más de 60 s: funciona, pero los clips cortos (20-35 s) se ven completos "
                          "más seguido.")
        self.lbl_dur.setText(f"Duración: {dur:.1f} s" + ("\n" + " ".join(avisos) if avisos else ""))
        if hasattr(self, "_timer"):
            self._timer.start()

    # -----------------------------------------------------------------------
    # Pestana Musica
    # -----------------------------------------------------------------------
    # -----------------------------------------------------------------------
    # Pestana Marca (logo + nombre del canal arriba del clip)
    # -----------------------------------------------------------------------
    def _tab_marca(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._intro("Tu canal arriba del clip, para que quien lo vea sepa dónde "
                                "encontrarte en vivo. Es opcional.", "ed_marca"))
        self.ajustes_marca = QSettings(motor.APP_AUTOR, motor.APP_NOMBRE)
        self.cfg_marca = MC.leer(self.ajustes_marca)
        self.marca_on = QCheckBox("Mostrar mi canal en el clip")
        self.marca_on.setChecked(bool(self.estilo.get("marca")))
        v.addWidget(self.marca_on)

        form = QFormLayout()
        form.setVerticalSpacing(10)
        self.marca_plat = QComboBox()
        for clave, d in MC.PLATAFORMAS.items():
            self.marca_plat.addItem(d["nombre"], clave)
        self.marca_plat.setCurrentIndex(max(self.marca_plat.findData(self.cfg_marca["plataforma"]), 0))
        form.addRow("Plataforma", self.marca_plat)
        self.marca_nombre = QLineEdit(self.cfg_marca["nombre"])
        self.marca_nombre.setPlaceholderText("tu nombre de canal, ej. saulplay112")
        form.addRow("Tu canal", self.marca_nombre)
        self.marca_dir = QCheckBox("Escribir la dirección completa (kick.com/tu_canal)")
        self.marca_dir.setChecked(bool(self.cfg_marca["direccion"]))
        form.addRow("", self.marca_dir)
        self.marca_pos = QComboBox()
        self.marca_pos.addItem("Arriba", "arriba")
        self.marca_pos.addItem("Entre la cámara y el juego", "medio")
        self.marca_pos.setCurrentIndex(max(self.marca_pos.findData(self.estilo.get("marca_pos")), 0))
        form.addRow("Posición", self.marca_pos)
        self.marca_tam = QSlider(Qt.Horizontal, minimum=60, maximum=150,
                                 value=int(self.cfg_marca["tamano"]))
        form.addRow("Tamaño", self.marca_tam)
        v.addLayout(form)

        fila = QHBoxLayout()
        b = _boton("Elegir logo (PNG o SVG)...", "image")
        b.clicked.connect(self._marca_logo)
        fila.addWidget(b)
        self.btn_quitar_logo = _boton("Quitar logo", "x")
        self.btn_quitar_logo.clicked.connect(lambda: self._marca_logo(quitar=True))
        fila.addWidget(self.btn_quitar_logo)
        self.btn_logo_oficial = _boton("Logo oficial", "external-link")
        self.btn_logo_oficial.setToolTip("Abre la página de marca de la plataforma, donde está su "
                                         "logo oficial\ny las reglas para usarlo.")
        self.btn_logo_oficial.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl(MC.PLATAFORMAS[self.marca_plat.currentData()]["marca_url"])))
        fila.addWidget(self.btn_logo_oficial)
        fila.addStretch()
        v.addLayout(fila)
        self.lbl_logo = QLabel()
        self.lbl_logo.setObjectName("tenue")
        self.lbl_logo.setWordWrap(True)
        v.addWidget(self.lbl_logo)

        v.addWidget(QLabel("Así se verá:"))
        self.marca_muestra = QLabel()
        self.marca_muestra.setAlignment(Qt.AlignCenter)
        self.marca_muestra.setMinimumHeight(90)
        self.marca_muestra.setStyleSheet("background:#3a3f4b; border-radius:10px;")
        v.addWidget(self.marca_muestra)
        v.addStretch()

        for senal in (self.marca_plat.currentIndexChanged, self.marca_nombre.textChanged,
                      self.marca_dir.toggled, self.marca_tam.valueChanged):
            senal.connect(self._marca_cambio)
        for senal in (self.marca_on.toggled, self.marca_pos.currentIndexChanged):
            senal.connect(lambda *_: hasattr(self, "_timer") and self._timer.start())
        self.marca_on.toggled.connect(self._marca_cambio)
        self._marca_cambio()
        return w

    def leer_marca(self) -> dict:
        return {"plataforma": self.marca_plat.currentData(), "nombre": self.marca_nombre.text().strip(),
                "direccion": self.marca_dir.isChecked(), "logo": self.cfg_marca.get("logo", ""),
                "tamano": self.marca_tam.value()}

    def _marca_cambio(self, *_):
        self.cfg_marca = self.leer_marca()
        plat = MC.PLATAFORMAS[self.cfg_marca["plataforma"]]
        self.marca_dir.setText(f"Escribir la dirección completa ({plat['prefijo']}tu_canal)"
                               if plat["prefijo"] else "Escribir la dirección completa")
        self.btn_logo_oficial.setVisible(bool(plat["marca_url"]))
        logo = self.cfg_marca.get("logo")
        self.btn_quitar_logo.setVisible(bool(logo))
        self.lbl_logo.setText(f"Logo: {Path(logo).name}" if logo else
                              "Sin logo: se usa un ícono genérico de “en vivo” con el color de "
                              "la plataforma.")
        img = MC.dibujar(self.cfg_marca)
        pix = QPixmap.fromImage(img)
        if pix.width() > 420:
            pix = pix.scaledToWidth(420, Qt.SmoothTransformation)
        self.marca_muestra.setPixmap(pix)
        # se guarda al momento: la marca es TUYA (la misma para todos los clips)
        MC.guardar(self.ajustes_marca, self.cfg_marca)
        MC.generar(self.cfg_marca)
        if hasattr(self, "_timer"):          # (al abrir el editor todavia no existe)
            self._timer.start()

    def _marca_logo(self, quitar=False):
        if quitar:
            self.cfg_marca["logo"] = ""
        else:
            ruta, _ = QFileDialog.getOpenFileName(self, "Elige tu logo", str(Path.home()),
                                                  "Imágenes (*.png *.svg *.jpg *.jpeg *.webp)")
            if not ruta:
                return
            self.cfg_marca["logo"] = MC.copiar_logo(Path(ruta))
        MC.guardar(self.ajustes_marca, self.cfg_marca)
        self._marca_cambio()

    def _tab_musica(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._intro("Música de fondo para este clip. Baja sola cuando hablas.",
                                "ed_musica"))
        self.musica = copy.deepcopy(self.clip.get("musica"))
        tarjeta = QFrame()
        tarjeta.setObjectName("chip")
        th = QHBoxLayout(tarjeta)
        th.setContentsMargins(12, 10, 12, 10)
        ico = QLabel()
        ico.setPixmap(_ic("musica", "acento", 22).pixmap(22, 22))
        th.addWidget(ico)
        self.lbl_musica = QLabel()
        self.lbl_musica.setWordWrap(True)
        self.lbl_musica.setTextFormat(Qt.RichText)
        th.addWidget(self.lbl_musica, 1)
        v.addWidget(tarjeta)

        fila = QHBoxLayout()
        b = _boton("Buscar música libre", "search", "secundario", "acento")
        b.clicked.connect(self._buscar_musica)
        fila.addWidget(b)
        b = _boton("Desde mi PC...", "folder-open")
        b.clicked.connect(self._musica_pc)
        fila.addWidget(b)
        b = _boton("Biblioteca de YouTube", "external-link")
        b.setToolTip("Abre la Biblioteca de audio de YouTube (en YouTube Studio).\n"
                     "Descarga la canción y luego usa 'Desde mi PC'.")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(M.URL_BIBLIOTECA_YOUTUBE)))
        fila.addWidget(b)
        self.btn_quitar_musica = _boton("Quitar", "volume-x")
        self.btn_quitar_musica.setObjectName("peligro")
        self.btn_quitar_musica.clicked.connect(lambda: self._poner_musica(None))
        fila.addWidget(self.btn_quitar_musica)
        fila.addStretch()
        v.addLayout(fila)

        form = QFormLayout()
        form.setVerticalSpacing(12)
        m = self.musica or {}
        self.vol_musica = QSlider(Qt.Horizontal, minimum=0, maximum=60,
                                  value=int(float(m.get("volumen", 0.18)) * 100))
        self.lbl_vol = QLabel()
        fila = QHBoxLayout()
        fila.addWidget(self.vol_musica, 1)
        fila.addWidget(self.lbl_vol)
        self.vol_musica.valueChanged.connect(lambda x: self.lbl_vol.setText(f"{x}%"))
        self.lbl_vol.setText(f"{self.vol_musica.value()}%")
        form.addRow("Volumen", fila)
        self.ducking = QCheckBox("Bajar la música cuando hablo")
        self.ducking.setChecked(bool(m.get("ducking", True)))
        form.addRow("", self.ducking)
        self.inicio_musica = QSpinBox(minimum=0, maximum=1200, value=int(m.get("inicio", 0)),
                                      suffix=" s")
        self.inicio_musica.setToolTip("Para saltarte la intro lenta de la canción.")
        self.inicio_musica.setFixedWidth(110)
        form.addRow("Empezar la canción en", self.inicio_musica)
        v.addLayout(form)

        fila = QHBoxLayout()
        self.btn_oir = _boton("Escuchar cómo queda (10 s)", "headphones")
        self.btn_oir.clicked.connect(self._escuchar_prueba)
        fila.addWidget(self.btn_oir)
        fila.addStretch()
        v.addLayout(fila)
        v.addStretch()
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self._poner_musica(self.musica, conservar_controles=True)
        return w

    def _poner_musica(self, m, conservar_controles=False):
        self.musica = m
        if not m:
            self.lbl_musica.setText("<b>Sin música</b><br><span>Solo el audio de tu directo.</span>")
        else:
            extra = ""
            if M.solo_youtube(m):
                extra = ("<br><b>Solo para YouTube</b> (Biblioteca de audio de YouTube). Para "
                         "TikTok se usará la versión sin música.")
            elif M.requiere_atribucion(m):
                extra = "<br>El crédito se agrega solo a la descripción al publicar."
            licencia = M.texto_licencia(m) if m.get("fuente") == "openverse" else \
                ("Biblioteca de audio de YouTube" if M.solo_youtube(m) else "Tuya / con permiso")
            autor = f" — {m['autor']}" if m.get("autor") else ""
            self.lbl_musica.setText(f"<b>{m['titulo']}</b>{autor}<br>{licencia}{extra}")
        self.btn_quitar_musica.setEnabled(bool(m))
        self.btn_oir.setEnabled(bool(m))

    def _buscar_musica(self):
        from musica_ui import BuscarMusica
        dlg = BuscarMusica(self)
        if dlg.exec() == QDialog.Accepted and dlg.elegida:
            rel = M.copiar_a_proyecto(dlg.archivo, self.carpeta)
            self._poner_musica({**dlg.elegida, "archivo": rel})

    def _musica_pc(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige la canción", str(Path.home() / "Music"),
            "Audio (*.mp3 *.wav *.m4a *.aac *.ogg *.flac *.opus);;Todos (*.*)")
        if not ruta:
            return
        caja = QMessageBox(self)
        caja.setWindowTitle("¿De dónde es esta canción?")
        caja.setText("<b>¿De dónde sacaste esta canción?</b>")
        caja.setInformativeText("La música de la Biblioteca de audio de YouTube solo se puede usar "
                                "en YouTube: para TikTok la app usará el clip sin música.")
        yt = caja.addButton("Biblioteca de audio de YouTube", QMessageBox.AcceptRole)
        caja.addButton("Es mía o tengo permiso", QMessageBox.AcceptRole)
        caja.addButton("Cancelar", QMessageBox.RejectRole)
        caja.exec()
        if caja.buttonRole(caja.clickedButton()) == QMessageBox.RejectRole:
            return
        rel = M.copiar_a_proyecto(Path(ruta), self.carpeta)
        self._poner_musica({"titulo": Path(ruta).stem, "autor": "", "archivo": rel,
                            "fuente": "youtube" if caja.clickedButton() is yt else "propia"})

    def leer_musica(self):
        if not self.musica:
            return None
        return {**self.musica, "volumen": self.vol_musica.value() / 100,
                "ducking": self.ducking.isChecked(), "inicio": self.inicio_musica.value()}

    def _escuchar_prueba(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.stop()
            return
        ini, fin = self.leer_rango()
        salida = self.carpeta / "_prueba_audio.m4a"
        self.player.setSource(QUrl())
        QApplication.setOverrideCursor(QCursor(Qt.WaitCursor))
        try:
            render.prueba_audio(self.video, ini, min(10, fin - ini), salida,
                                self.datos.get("pista_clip", 0), self.leer_musica())
        except render.ErrorRender as e:
            QMessageBox.warning(self, "Música", str(e))
            return
        finally:
            QApplication.restoreOverrideCursor()
        self.player.setSource(QUrl.fromLocalFile(str(salida)))
        self.player.play()

    # -----------------------------------------------------------------------
    # Vista previa y guardar
    # -----------------------------------------------------------------------
    def actualizar_preview(self):
        if self.vistas.currentIndex() == 1:      # el reproductor dibuja el texto al instante
            self.repro.refrescar(self.leer_estilo())
            return
        subs = self._leer_subtitulos(validar=False)
        fila = self.tabla.currentRow()
        sub = subs[fila] if 0 <= fila < len(subs) else (subs[0] if subs else None)
        t = self.clip["inicio_s"] + ((sub["i"] + sub["f"]) / 2 if sub else 1)
        if self.tabs.currentIndex() == 3:          # Recorte: mostrar el borde que estas moviendo
            ini, fin = self.leer_rango()
            t, sub = (ini + 0.1, None) if self._borde == "inicio" else (max(fin - 0.2, ini), None)
        ruta = self.carpeta / "_preview.jpg"
        QApplication.setOverrideCursor(QCursor(Qt.WaitCursor))
        try:
            render.vista_previa(self.video, t, ruta, self.leer_diseno(),
                                sub["t"] if sub else "", self.leer_estilo(), self.dims)
            pix = QPixmap(str(ruta))
            self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.KeepAspectRatio,
                                              Qt.SmoothTransformation))
        except render.ErrorRender as e:
            self.preview.setText(f"No se pudo generar la vista previa:\n{e}")
        finally:
            QApplication.restoreOverrideCursor()

    def _guardar(self):
        try:
            subs = self._leer_subtitulos()
        except ValueError as e:
            QMessageBox.warning(self, "Subtítulos", str(e))
            self.tabs.setCurrentIndex(0)
            return
        diseno = self.leer_diseno()
        if diseno["modo"] == "camara" and not diseno["camara"]:
            QMessageBox.warning(self, "Cámara", "Elegiste 'cámara arriba' pero no hay recuadro. "
                                                "Márcalo en la pestaña Cámara.")
            self.tabs.setCurrentIndex(2)
            return
        ini, fin = self.leer_rango()
        if self.marca_on.isChecked() and not self.marca_nombre.text().strip():
            QMessageBox.warning(self, "Marca", "Escribe el nombre de tu canal o desactiva la marca.")
            self.tabs.setCurrentIndex(5)
            return
        if fin - ini < 3:
            QMessageBox.warning(self, "Recorte", "El clip debe durar al menos 3 segundos.")
            self.tabs.setCurrentIndex(3)
            return
        self.resultado = {"subtitulos": subs, "estilo": self.leer_estilo(), "diseno": diseno,
                          "inicio_s": ini, "fin_s": fin, "musica": self.leer_musica(),
                          "aplicar": self.aplicar.currentData()}
        self.accept()

    def done(self, r):
        self._timer.stop()
        self.repro.cerrar()
        if hasattr(self, "player"):
            self.player.stop()
            self.player.setSource(QUrl())
        for f in ("_preview.jpg", "_fotograma.jpg", "_prueba_audio.m4a"):
            (self.carpeta / f).unlink(missing_ok=True)
        super().done(r)
