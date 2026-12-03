"""
EDITOR DE CLIP - by QuttaDev

Ventana para ajustar un clip ya creado:
    - Subtitulos: editar texto y tiempos, agregar, quitar, unir, volver a dividir
    - Estilo: fuente, tamano, colores, borde, sombra, mayusculas, altura
    - Camara: formato y recuadro de la webcam (dibujandolo con el mouse)

No renderiza nada por si mismo: devuelve los cambios y la ventana principal
renderiza en segundo plano (para no congelar la app).
"""

import copy
import json
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QFontDatabase, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog,
                               QComboBox, QDialog, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QMessageBox, QPushButton, QSlider, QSpinBox,
                               QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

import ayuda_ui
import render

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
        izq = QVBoxLayout()
        self.preview = QLabel("Vista previa")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(360, 640)
        self.preview.setStyleSheet("background:#000; border-radius:12px; color:#888;")
        izq.addWidget(self.preview)
        b = _boton("Actualizar vista previa", "refresh-cw")
        b.clicked.connect(self.actualizar_preview)
        izq.addWidget(b)
        izq.addStretch()
        raiz.addLayout(izq)

        # --- pestanas ---
        der = QVBoxLayout()
        self.tabs = QTabWidget()
        self.tabs.addTab(self._tab_subtitulos(), _ic("captions"), "Subtítulos")
        self.tabs.addTab(self._tab_estilo(), _ic("palette"), "Estilo")
        self.tabs.addTab(self._tab_camara(), _ic("camera"), "Cámara")
        self.tabs.currentChanged.connect(self._cambio_tab)
        der.addWidget(self.tabs, 1)

        fila = QHBoxLayout()
        self.chk_todos = QCheckBox("Aplicar estilo y cámara a TODOS los clips del proyecto")
        self.chk_todos.setChecked(True)
        fila.addWidget(self.chk_todos)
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

    # -----------------------------------------------------------------------
    # Pestana Subtitulos
    # -----------------------------------------------------------------------
    def _tab_subtitulos(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._intro("Doble clic para editar. Selecciona una fila para verla en la "
                                "vista previa.", "ed_subtitulos"))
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
        self.tabla.currentCellChanged.connect(lambda *_: self._timer.start())
        self.tabla.itemChanged.connect(lambda *_: self._timer.start())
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

        for señal in (self.fuente.currentIndexChanged, self.tamano.valueChanged,
                      self.borde.valueChanged, self.sombra.valueChanged, self.negrita.toggled,
                      self.mayus.toggled, self.censurar.toggled, self.altura.valueChanged, self.color.cambio,
                      self.borde_color.cambio):
            señal.connect(lambda *_: self._timer.start())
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
    # Vista previa y guardar
    # -----------------------------------------------------------------------
    def actualizar_preview(self):
        subs = self._leer_subtitulos(validar=False)
        fila = self.tabla.currentRow()
        sub = subs[fila] if 0 <= fila < len(subs) else (subs[0] if subs else None)
        t = self.clip["inicio_s"] + ((sub["i"] + sub["f"]) / 2 if sub else 1)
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
        self.resultado = {"subtitulos": subs, "estilo": self.leer_estilo(), "diseno": diseno,
                          "todos": self.chk_todos.isChecked()}
        self.accept()

    def done(self, r):
        for f in ("_preview.jpg", "_fotograma.jpg"):
            (self.carpeta / f).unlink(missing_ok=True)
        super().done(r)
