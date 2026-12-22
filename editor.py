"""
EDITOR DE CLIP - by QuttaDev

Ventana para ajustar un clip ya creado, con la forma de un editor de video:
herramientas a la izquierda, video en grande a la derecha y linea de tiempo abajo.
    - Subtitulos: editar texto y tiempos mientras escuchas el clip (ver editor_video.py)
    - Estilo: fuente, tamano, colores, borde, sombra, mayusculas, altura
    - Camara: formato y recuadro de la webcam (dibujandolo con el mouse)

No renderiza nada por si mismo: devuelve los cambios y la ventana principal
renderiza en segundo plano (para no congelar la app).
"""

import copy
import json
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSettings, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QFont, QFontDatabase, QKeySequence,
                           QPainter, QPen, QPixmap, QShortcut)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog,
                               QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSlider, QSpinBox,
                               QSplitter, QStackedWidget, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QTabWidget, QToolButton, QToolTip, QVBoxLayout, QWidget)

import ayuda_ui
import marca as MC
import motor
import musica as M
import render
from editor_video import ReproductorSubtitulos
from linea_tiempo import AreaTiempo, LineaTiempo

MARGEN_COPIA = 15    # segundos de mas a cada lado del clip, para poder alargarlo con el mouse

TEMA = None   # lo asigna app.iniciar_tema() (gestor de tema claro/oscuro)


def _ic(nombre, rol="texto2", tam=16):
    from PySide6.QtGui import QIcon
    return TEMA.icono(nombre, rol, tam) if TEMA else QIcon()


def _c(rol, defecto):
    return TEMA.colores.get(rol, defecto) if TEMA else defecto


def _boton(texto, icono=None, nombre=None, rol=None):
    b = QPushButton(f" {texto}" if texto and icono else texto)   # aire entre icono y texto
    if nombre:
        b.setObjectName(nombre)
    if icono:
        b.setIcon(_ic(icono, rol or ("#FFFFFF" if nombre == "principal" else "acento_texto" if nombre == "secundario" else "texto2")))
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

        # Los tiempos de la tabla y de la linea de tiempo son relativos a este segundo del video.
        self.base = self.clip["inicio_s"]
        self._historial, self._paso = [], -1          # para Deshacer / Rehacer
        # hasta donde ya hay subtitulos: si alargas el clip, lo nuevo sale de la transcripcion
        self._cubierto = [0.0, self.clip["fin_s"] - self.base]

        self.setWindowTitle(f"Editar clip {indice + 1}")
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        pantalla = (parent.screen() if parent else QApplication.primaryScreen()).availableGeometry()
        self.resize(min(1360, pantalla.width() - 40), min(900, pantalla.height() - 60))
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(14, 10, 14, 12)
        raiz.setSpacing(8)

        # --- vista previa ---
        # Dos vistas: el reproductor y la imagen fija (mientras carga, o si el reproductor falla)
        volumen = int(QSettings(motor.APP_AUTOR, motor.APP_NOMBRE).value("volumen", 60))
        self.repro = ReproductorSubtitulos(self._filas_subtitulos, _ic, volumen)
        self.repro.fila_activa.connect(self._seguir_fila)
        self.repro.fallo.connect(self._repro_fallo)
        self._repro_roto = False
        self._diseno_repro = None        # diseno con el que se creo la copia para editar
        self._tramo_repro = (0, 0)       # trozo del video que trae la copia
        for viejo in carpeta.glob("_editar_*.mp4"):      # por si la app se cerro de golpe
            try:
                viejo.unlink()
            except OSError:
                pass
        self.preview = QLabel("Preparando tu clip...")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumSize(220, 260)
        self.preview.setStyleSheet("background:#000; border-radius:12px; color:#888;")
        self.vistas = QStackedWidget()
        self.vistas.addWidget(self.preview)
        self.vistas.addWidget(self.repro)

        # --- linea de tiempo ---
        self.linea = LineaTiempo(self._filas_subtitulos, lambda rol: _c(rol, "#8B5CF6"))
        self.area = AreaTiempo(self.linea)

        # --- herramientas (pestanas) ---
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("QTabBar::tab { padding: 6px 10px; }")   # que quepan las 6
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.addTab(self._tab_subtitulos(), "Subtítulos")
        self.tabs.addTab(self._con_barra(self._tab_estilo()), "Estilo")
        self.tabs.addTab(self._con_barra(self._tab_camara()), "Cámara")
        self.tabs.addTab(self._con_barra(self._tab_recorte()), "Recorte")
        self.tabs.addTab(self._con_barra(self._tab_musica()), "Música")
        self.tabs.addTab(self._con_barra(self._tab_marca()), "Marca")
        self.tabs.currentChanged.connect(self._cambio_tab)
        self.repro.rep.mediaStatusChanged.connect(self._elegir_vista)

        arriba = QSplitter(Qt.Horizontal)
        arriba.setChildrenCollapsible(False)
        arriba.setHandleWidth(12)
        arriba.addWidget(self.tabs)
        arriba.addWidget(self.vistas)
        arriba.setStretchFactor(0, 1)
        arriba.setStretchFactor(1, 1)
        arriba.setSizes([680, 640])
        raiz.addWidget(arriba, 1)
        raiz.addLayout(self._barra_herramientas())
        raiz.addWidget(self.area)

        cabeza = QHBoxLayout()
        cabeza.setSpacing(8)
        izq, der = QHBoxLayout(), QHBoxLayout()
        b = _boton("Cancelar", None, "enlace")
        b.clicked.connect(self.reject)
        izq.addWidget(b)
        izq.addStretch()
        titulo = QLabel(f"Clip {indice + 1}")
        titulo.setObjectName("seccion")
        der.setSpacing(8)
        der.addStretch()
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
        self.aplicar.setToolTip("A qué clips se copian el estilo de letra, la cámara y la marca.\n"
                                "Los subtítulos, el recorte y la música son siempre solo de este.")
        self.aplicar.setVisible(len(clips) > 1)
        der.addWidget(self.aplicar)
        b = ayuda_ui.BotonAyuda("ed_aplicar")
        b.setVisible(len(clips) > 1)
        der.addWidget(b)
        b = _boton("Guardar", "check", "principal")
        b.setToolTip("Guarda los cambios y vuelve a crear el clip")
        b.clicked.connect(self._guardar)
        der.addWidget(b)
        cabeza.addLayout(izq, 1)
        cabeza.addWidget(titulo)
        cabeza.addLayout(der, 1)
        raiz.insertLayout(0, cabeza)
        for b in self.findChildren(QPushButton):
            b.setAutoDefault(False)              # que Enter no guarde ni pulse botones por error

        # --- conectar la linea de tiempo ---
        l, rep = self.linea, self.repro
        l.buscar.connect(rep.ir)
        l.elegido.connect(self._elegir_desde_linea)
        l.editar.connect(self._editar_desde_linea)
        l.sub_moviendo.connect(self._sub_moviendo)
        l.rango_moviendo.connect(self._rango_moviendo)
        l.soltado.connect(self._arrastre_listo)
        rep.avance.connect(self._cabezal)
        rep.lista.connect(self._repro_lista)
        rep.sonando.connect(lambda si: self.btn_play.setIcon(_ic("pause" if si else "play", "#FFFFFF")))
        rep.ondas.connect(self._poner_ondas)
        rep.cuadros.connect(self._poner_cuadros)
        rep.vista.altura.connect(lambda a: self.altura.setValue(round(a * 100)))
        rep.vista.marca_movida.connect(self._marca_arrastrada)

        # la vista previa se actualiza sola 0.5 s despues del ultimo cambio
        self._timer = QTimer(self, singleShot=True, interval=500)
        self._timer.timeout.connect(self.actualizar_preview)
        # la copia se rehace 0.8 s despues del ultimo cambio de camara o recorte
        self._timer_copia = QTimer(self, singleShot=True, interval=800)
        self._timer_copia.timeout.connect(self._preparar_repro)
        ini, fin = self._rango_rel()
        l.poner_limites(*self._limites(ini, fin))
        l.poner_rango(ini, fin)
        rep.rango = (ini, fin)
        self._musica_en_linea()
        self._registrar()
        QTimer.singleShot(0, self.area.encajar)
        QTimer.singleShot(100, self.actualizar_preview)
        QTimer.singleShot(150, self._preparar_repro)
        for tecla, fn in (("Space", rep.play_pausa), ("Ctrl+Space", rep.play_pausa),
                          ("Ctrl+R", self._oir_fila), ("S", self._dividir),
                          ("Delete", self._quitar_fila), ("T", self._nueva_fila),
                          ("Ctrl+Z", self.deshacer), ("Ctrl+Y", self.rehacer),
                          ("Ctrl+Shift+Z", self.rehacer)):
            QShortcut(QKeySequence(tecla), self, activated=fn)

    @staticmethod
    def _con_barra(contenido):
        """Pestanas altas con barra de desplazamiento: la ventana cabe en pantallas chicas."""
        area = QScrollArea()
        area.setObjectName("hoja_tab")
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(contenido)
        area.setMinimumWidth(contenido.minimumSizeHint().width() + 18)
        return area

    def _barra_herramientas(self):
        """Los botones entre el video y la linea de tiempo."""
        def nuevo(donde, texto, icono, tip, fn):
            b = QToolButton()
            b.setObjectName("herramienta")
            b.setText(texto)
            b.setIcon(_ic(icono))
            b.setIconSize(QSize(18, 18))
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda *_: fn())
            donde.addWidget(b)
            return b

        izq, der = QHBoxLayout(), QHBoxLayout()
        for lado in (izq, der):
            lado.setSpacing(1)
        nuevo(izq, "Texto", "plus", "Agrega un subtítulo donde está la línea roja (T)",
              self._nueva_fila)
        nuevo(izq, "Dividir", "scissors", "Parte en dos el subtítulo donde está la línea roja (S)",
              self._dividir)
        nuevo(izq, "Eliminar", "trash-2", "Borra el subtítulo seleccionado (Supr)", self._quitar_fila)
        izq.addSpacing(8)
        nuevo(izq, "Inicio aquí", "arrow-right", "El clip empieza en la línea roja",
              lambda: self._recortar_aqui("inicio"))
        nuevo(izq, "Final aquí", "arrow-left", "El clip termina en la línea roja",
              lambda: self._recortar_aqui("fin"))
        izq.addStretch()

        self.btn_play = _boton("", "play", "redondo", "#FFFFFF")
        self.btn_play.setToolTip("Reproducir o pausar (Espacio)")
        self.btn_play.setFocusPolicy(Qt.NoFocus)
        self.btn_play.clicked.connect(lambda *_: self.repro.play_pausa())

        der.addStretch()
        self.btn_deshacer = nuevo(der, "Deshacer", "rotate-ccw",
                                  "Deshacer cambios de subtítulos y recorte (Ctrl+Z)", self.deshacer)
        self.btn_rehacer = nuevo(der, "Rehacer", "rotate-cw", "Rehacer (Ctrl+Y)", self.rehacer)
        der.addSpacing(8)
        nuevo(der, "Alejar", "minus", "Alejar la línea de tiempo (Ctrl + rueda del mouse)",
              lambda: self.area.poner_zoom(self.linea.pps / 1.4))
        nuevo(der, "Acercar", "plus", "Acercar la línea de tiempo (Ctrl + rueda del mouse)",
              lambda: self.area.poner_zoom(self.linea.pps * 1.4))
        nuevo(der, "Ver todo", "search", "Ajusta la línea de tiempo para ver el clip completo",
              self.area.encajar)
        fila = QHBoxLayout()
        fila.addLayout(izq, 1)
        fila.addWidget(self.btn_play)
        fila.addLayout(der, 1)
        return fila

    # -----------------------------------------------------------------------
    # Pestana Subtitulos
    # -----------------------------------------------------------------------
    def _tab_subtitulos(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._intro("Clic para escuchar. Doble clic para corregir: la frase "
                                "se repite mientras escribes.", "ed_subtitulos"))
        self.tabla = QTableWidget(0, 3)
        self.tabla.setHorizontalHeaderLabels(["Inicio", "Fin", "Texto"])
        self.tabla.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tabla.setColumnWidth(0, 58)
        self.tabla.setColumnWidth(1, 58)
        self.tabla.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.verticalHeader().setVisible(False)
        self.tabla.setShowGrid(False)
        self.tabla.verticalHeader().setDefaultSectionSize(32)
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
        b = _boton("Escuchar", "headphones")
        b.setToolTip("Vuelve a reproducir la fila seleccionada (Ctrl+R)")
        b.clicked.connect(lambda: self._oir_fila())
        fila.addWidget(b)
        for texto, paso, tip in (("−0.1 s", -0.1, "El subtítulo aparece ANTES (si sale atrasado)"),
                                 ("+0.1 s", 0.1, "El subtítulo aparece DESPUÉS (si sale adelantado)")):
            b = _boton(texto)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, x=paso: self._mover_fila(x))
            fila.addWidget(b)
        b = _boton("Unir", "merge")
        b.setToolTip("Junta esta frase con la siguiente")
        b.clicked.connect(self._unir_filas)
        fila.addWidget(b)
        fila.addStretch()
        v.addLayout(fila)

        fila = QHBoxLayout()
        fila.addWidget(QLabel("Palabras por subtítulo:"))
        self.palabras = QSpinBox(minimum=1, maximum=10, value=int(self.estilo.get("palabras", 3)))
        fila.addWidget(self.palabras)
        self.btn_redividir = _boton("Volver a dividir", "refresh-cw")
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

    def _poner_tiempos(self, r, i, f):
        self.tabla.blockSignals(True)
        self.tabla.item(r, 0).setText(f"{i:.2f}")
        self.tabla.item(r, 1).setText(f"{f:.2f}")
        self.tabla.blockSignals(False)

    def _editando(self):
        return self.tabla.state() == QAbstractItemView.EditingState

    # recorte en segundos relativos al inicio original del clip
    def _rango_rel(self):
        ini, fin = self.leer_rango()
        return round(ini - self.base, 2), round(fin - self.base, 2)

    def _limites(self, ini, fin):
        """Hasta donde se puede ver y alargar en la linea de tiempo."""
        return (max(min(ini, 0) - MARGEN_COPIA, -self.base),
                min(max(fin, self.clip["fin_s"] - self.base) + MARGEN_COPIA,
                    self.dur_video - self.base))

    def _preparar_repro(self):
        """Crea la copia sin subtitulos (o la rehace si cambiaste la camara o alargaste el clip)."""
        diseno = self.leer_diseno()
        ini, fin = self._rango_rel()
        a, b = self._tramo_repro
        if self._repro_roto or (diseno == self._diseno_repro and a <= ini and fin <= b):
            return
        self._diseno_repro = copy.deepcopy(diseno)
        self._tramo_repro = a, b = self._limites(ini, fin)
        self.linea.poner_limites(a, b)
        self.preview.setText("Preparando la vista previa...")
        self.repro.preparar(self.video, self.base, self.base + a, self.base + b, self.carpeta,
                            diseno, self.dims, self.datos.get("pista_clip", 0))
        self._elegir_vista()

    def _repro_lista(self):
        self.repro.rango = self._rango_rel()
        self._elegir_vista()

    def _repro_fallo(self, texto):
        """Sin reproductor se puede seguir editando con la imagen fija, como antes."""
        self._repro_roto = True
        self.preview.setToolTip(f"No se pudo preparar el reproductor:\n{texto}")
        self._elegir_vista()
        self._timer.start()

    def _elegir_vista(self, *_):
        con_video = self.repro.listo and not self._repro_roto
        self.vistas.setCurrentIndex(1 if con_video else 0)
        if con_video:
            self.repro.refrescar(self.leer_estilo())

    def _poner_ondas(self, picos, desfase):
        self.linea.ondas, self.linea.ondas_desde = picos, desfase
        self.linea.update()

    def _poner_cuadros(self, cuadros, desfase):
        self.linea.cuadros, self.linea.cuadros_desde = cuadros, desfase
        self.linea.update()

    def _cabezal(self, t):
        self.linea.poner_tiempo(t)
        if self.repro.rep.playbackState() == QMediaPlayer.PlayingState:
            self.area.seguir()

    def _oir_fila(self, fila=None, repetir=False):
        t = self._tiempos(self.tabla.currentRow() if fila is None else fila)
        if t:
            self.repro.frase(t[0], t[1], repetir)

    def _marcar_fila(self, fila):
        """Selecciona la fila SIN reproducirla."""
        self.tabla.blockSignals(True)
        self.tabla.setCurrentCell(fila, 2)
        self.tabla.blockSignals(False)
        self.linea.fila = fila
        self.linea.update()

    def _fila_elegida(self, fila, _col, anterior, _col2):
        self.linea.fila = fila
        self.linea.update()
        self._timer.start()
        if fila != anterior:
            self._oir_fila(fila)

    def _fila_clic(self, fila, _col):
        """Clic en la fila que YA estaba seleccionada: tambien se escucha."""
        if self.repro.rep.playbackState() != QMediaPlayer.PlayingState:
            self._oir_fila(fila)

    def _seguir_fila(self, fila):
        """Al reproducir todo el clip, la tabla va marcando la frase que suena."""
        if fila != self.tabla.currentRow() and not self._editando():
            self._marcar_fila(fila)

    def _celda_cambio(self, item):
        self._cambio()
        t = self._tiempos(item.row())
        if t and item.column() < 2 and item.row() == self.tabla.currentRow():
            self._oir_fila(item.row())           # cambiaste un tiempo: oir como queda

    def _mover_fila(self, paso):
        r = self.tabla.currentRow()
        t = self._tiempos(r)
        if not t:
            return
        self._poner_tiempos(r, t[0] + paso, t[1] + paso)
        self._cambio()
        self._oir_fila(r)

    # -- lo que haces con el mouse en la linea de tiempo --
    def _elegir_desde_linea(self, fila):
        self.tabs.setCurrentIndex(0)
        self._marcar_fila(fila)
        t = self._tiempos(fila)
        if t and not t[0] <= self.linea.t < t[1]:
            self.repro.ir(t[0])                  # llevar el video a esa frase

    def _editar_desde_linea(self, fila):
        self.tabs.setCurrentIndex(0)
        self._marcar_fila(fila)
        self.tabla.setFocus()
        self.tabla.editItem(self.tabla.item(fila, 2))

    def _sub_moviendo(self, fila, i, f):
        self._poner_tiempos(fila, i, f)
        if self.repro.listo:
            self.repro.refrescar(t=self.linea.t)

    def _rango_moviendo(self, ini, fin):
        for sp, val in ((self.sp_ini, ini), (self.sp_fin, fin)):
            sp.blockSignals(True)
            sp.setValue(self.base + val)
            sp.blockSignals(False)
        self._texto_duracion()

    def _arrastre_listo(self):
        self._completar_subtitulos()
        self._cambio()

    def _recortar_aqui(self, borde):
        """Botones 'Empezar aqui' / 'Terminar aqui'."""
        ini, fin = self._rango_rel()
        t = round(self.linea.t, 2)
        if borde == "inicio":
            ini = min(t, fin - 3)
        else:
            fin = max(t, ini + 3)
        self._rango_moviendo(ini, fin)
        self._arrastre_listo()

    def _completar_subtitulos(self):
        """Si alargaste el clip, la parte nueva toma sus subtitulos de la transcripcion."""
        ini, fin = self._rango_rel()
        a, b = self._cubierto
        if ini >= a and fin <= b:
            return
        ruta = Path(self.datos.get("transcripcion", ""))
        if ruta.is_file():
            trans = json.loads(ruta.read_text(encoding="utf-8"))
            for desde, hasta in ((ini, a), (b, fin)):
                if hasta - desde > 0.05:
                    for s in render.dividir_subtitulos(trans, self.base + desde, self.base + hasta,
                                                       self.palabras.value()):
                        self._agregar_fila(s["i"] + desde, min(s["f"] + desde, hasta), s["t"])
            self._ordenar()
        self._cubierto = [min(ini, a), max(fin, b)]

    # -- dividir, ordenar, deshacer --
    def _dividir(self):
        """Parte en dos el subtitulo que esta bajo la linea roja, repartiendo sus palabras."""
        t = self.linea.t
        actual = next((s for s in self._filas_subtitulos() if s[1] + .1 <= t <= s[2] - .1), None)
        if not actual:
            QToolTip.showText(QCursor.pos(), "Pon la línea roja encima de un subtítulo", self)
            return
        fila, i, f, texto = actual
        palabras = texto.split()
        if len(palabras) < 2:
            QToolTip.showText(QCursor.pos(), "Ese subtítulo solo tiene una palabra", self)
            return
        n = min(max(round(len(palabras) * (t - i) / (f - i)), 1), len(palabras) - 1)
        self._poner_tiempos(fila, i, t)
        self.tabla.blockSignals(True)
        self.tabla.item(fila, 2).setText(" ".join(palabras[:n]))
        self.tabla.blockSignals(False)
        self._agregar_fila(t, f, " ".join(palabras[n:]), fila + 1)
        self._marcar_fila(fila + 1)
        self._cambio()

    def _estado(self):
        filas = [tuple(self.tabla.item(r, c).text() if self.tabla.item(r, c) else ""
                       for c in range(3)) for r in range(self.tabla.rowCount())]
        return {"filas": filas, "rango": self.leer_rango(), "cubierto": list(self._cubierto)}

    def _poner_filas(self, filas, seleccion=-1):
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(0)
        for r, celdas in enumerate(filas):
            self.tabla.insertRow(r)
            for c, texto in enumerate(celdas):
                self.tabla.setItem(r, c, QTableWidgetItem(texto))
        self.tabla.blockSignals(False)
        self._marcar_fila(min(seleccion, len(filas) - 1))

    def _ordenar(self):
        """Las filas siempre en el orden en que se escuchan."""
        filas = self._estado()["filas"]
        r = self.tabla.currentRow()
        elegida = filas[r] if 0 <= r < len(filas) else None

        def inicio(fila):
            try:
                return float(fila[0].replace(",", "."))
            except ValueError:
                return 0.0
        nuevas = sorted(filas, key=inicio)
        if nuevas != filas:
            self._poner_filas(nuevas, nuevas.index(elegida) if elegida else -1)

    def _registrar(self):
        """Guarda una foto del estado para Deshacer (solo si algo cambio)."""
        e = self._estado()
        if self._paso < 0 or e != self._historial[self._paso]:
            self._historial = self._historial[: self._paso + 1][-99:] + [e]
            self._paso = len(self._historial) - 1
        self.btn_deshacer.setEnabled(self._paso > 0)
        self.btn_rehacer.setEnabled(self._paso < len(self._historial) - 1)

    def _ir_a_paso(self, n):
        if self._editando() or not 0 <= n < len(self._historial):
            return
        self._paso, e = n, self._historial[n]
        self.repro.detener()
        self._cubierto = list(e["cubierto"])
        self._poner_filas(e["filas"], self.tabla.currentRow())
        ini, fin = e["rango"]
        self._rango_moviendo(ini - self.base, fin - self.base)
        self._cambio()

    def deshacer(self):
        self._ir_a_paso(self._paso - 1)

    def rehacer(self):
        self._ir_a_paso(self._paso + 1)

    def _cambio(self):
        """Despues de CUALQUIER cambio de subtitulos o recorte: guardar para Deshacer y redibujar."""
        if not hasattr(self, "_timer_copia"):
            return                               # la ventana todavia se esta construyendo
        self._registrar()
        ini, fin = self._rango_rel()
        self.repro.rango = (ini, fin)
        self.linea.poner_rango(ini, fin)
        self._timer.start()
        self._timer_copia.start()                # solo la rehace si de verdad hace falta
        if self.repro.listo:
            self.repro.refrescar(t=self.linea.t)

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
        """Agrega un subtitulo en la linea roja, en el espacio libre que haya."""
        t = round(self.linea.t, 2)
        subs = self._filas_subtitulos()
        dentro = next((s for s in subs if s[1] <= t < s[2]), None)
        if dentro:
            t = dentro[2]                        # ahi ya hay texto: ponerlo justo despues
        siguiente = min([s[1] for s in subs if s[1] >= t - .01], default=t + 1.5)
        fin = min(t + 1.5, siguiente)
        if fin - t < 0.2:
            QToolTip.showText(QCursor.pos(), "Aquí no hay espacio libre: mueve la línea roja a un hueco",
                              self)
            return
        fila = sum(1 for s in subs if s[1] < t)
        self._agregar_fila(t, fin, "Nuevo texto", fila)
        self._cambio()
        self._editar_desde_linea(fila)

    def _quitar_fila(self):
        r = self.tabla.currentRow()
        if r >= 0 and not self._editando():
            self.tabla.blockSignals(True)
            self.tabla.removeRow(r)
            self.tabla.blockSignals(False)
            self._marcar_fila(min(r, self.tabla.rowCount() - 1))
            self._cambio()

    def _unir_filas(self):
        r = self.tabla.currentRow()
        if r < 0 or r + 1 >= self.tabla.rowCount():
            return
        a, b = self._estado()["filas"][r:r + 2]
        filas = self._estado()["filas"]
        filas[r:r + 2] = [(a[0], b[1], f"{a[2]} {b[2]}")]
        self._poner_filas(filas, r)
        self._cambio()

    def _redividir(self):
        if QMessageBox.question(self, "Volver a dividir",
                                "Se reemplazarán los subtítulos de este clip.\n¿Continuar?") \
                != QMessageBox.Yes:
            return
        trans = json.loads(Path(self.datos["transcripcion"]).read_text(encoding="utf-8"))
        ini, fin = self._rango_rel()
        subs = render.dividir_subtitulos(trans, self.base + ini, self.base + fin,
                                         self.palabras.value())
        self._poner_filas([(f"{s['i'] + ini:.2f}", f"{s['f'] + ini:.2f}", s["t"]) for s in subs])
        self._cubierto = [ini, fin]
        self._cambio()

    def _leer_subtitulos(self):
        """Los subtitulos del clip YA recortado: tiempos relativos al nuevo inicio."""
        ini, fin = self._rango_rel()
        subs = []
        for r in range(self.tabla.rowCount()):
            t = self._tiempos(r)
            if not t:
                raise ValueError(f"Fila {r + 1}: el inicio y el fin deben ser números (ej. 2.5)")
            i, f, texto = t
            if f <= i:
                raise ValueError(f"Fila {r + 1}: el fin ({f}) debe ser mayor que el inicio ({i}).")
            i, f = max(i, ini) - ini, min(f, fin) - ini
            if texto.strip() and f - i >= 0.05:          # lo que quedo fuera del recorte no va
                subs.append({"i": round(i, 2), "f": round(f, 2), "t": texto.strip()})
        return sorted(subs, key=lambda s: s["i"])

    # -----------------------------------------------------------------------
    # Pestana Estilo
    # -----------------------------------------------------------------------
    def _tab_estilo(self):
        w = QWidget()
        form = QFormLayout(w)
        form.setVerticalSpacing(12)
        form.addRow(self._intro("Cómo se ven tus subtítulos. Los cambios se ven al instante en el video.",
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
            "marca_x": self._marca_xy[0], "marca_y": self._marca_xy[1],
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
        self.formato.currentIndexChanged.connect(self._diseno_cambio)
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
        if idx != 4:
            self.player.stop()                   # la prueba de musica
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
            self._diseno_cambio()

    def _diseno_cambio(self, *_):
        if hasattr(self, "_timer_copia"):
            self._timer.start()
            self._timer_copia.start()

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
        v.addWidget(self._intro("Arrastra las orillas moradas de la línea de tiempo, o "
                                "escribe aquí los segundos exactos.", "ed_recorte"))
        self.dur_video = render.duracion_video(self.video) or (self.clip["fin_s"] + 600)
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
        self._texto_duracion()
        return w

    def _control_tiempo(self, valor, borde):
        sp = QDoubleSpinBox(minimum=0, maximum=self.dur_video, decimals=2, singleStep=0.5,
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
        setattr(self, f"lbl_{borde}", lbl)
        sp.valueChanged.connect(lambda *_: self._rango_cambio())
        return sp, fila

    def leer_rango(self):
        if not hasattr(self, "sp_ini"):
            return self.clip["inicio_s"], self.clip["fin_s"]
        return round(self.sp_ini.value(), 2), round(self.sp_fin.value(), 2)

    def _rango_cambio(self):
        """Escribiste el recorte a mano (o con los botones de la pestana Recorte)."""
        self._texto_duracion()
        if hasattr(self, "_timer_copia"):
            ini, fin = self.leer_rango()
            if fin - ini >= 3:                   # a medio escribir puede ser invalido
                self._arrastre_listo()

    def _texto_duracion(self):
        ini, fin = self.leer_rango()
        dur = fin - ini
        self.lbl_inicio.setText(M.mmss(ini))
        self.lbl_fin.setText(M.mmss(fin))
        avisos = []
        if dur < 3:
            avisos.append("Muy corto: mínimo 3 segundos.")
        elif dur > 180:
            avisos.append("Más de 3 minutos: YouTube ya no lo cuenta como Short.")
        elif dur > 60:
            avisos.append("Más de 60 s: funciona, pero los clips cortos (20-35 s) se ven completos "
                          "más seguido.")
        self.lbl_dur.setText(f"Duración: {dur:.1f} s" + ("\n" + " ".join(avisos) if avisos else ""))

    # -----------------------------------------------------------------------
    # Pestana Musica
    # -----------------------------------------------------------------------
    # -----------------------------------------------------------------------
    # Pestana Marca (logo + nombre del canal arriba del clip)
    # -----------------------------------------------------------------------
    def _tab_marca(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._intro("Tu canal en el clip, para que sepan dónde verte en vivo. "
                                "Arrástrala en el video para ponerla donde quieras.", "ed_marca"))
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
        self.marca_pos.addItem("Donde yo quiera (arrástrala)", "libre")
        self._marca_xy = [float(self.estilo.get("marca_x", .5)), float(self.estilo.get("marca_y", .1))]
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

    def _marca_arrastrada(self, x, y):
        """Moviste la marca con el mouse: la posicion pasa a ser la tuya."""
        self._marca_xy = [round(x, 4), round(y, 4)]
        libre = self.marca_pos.findData("libre")
        if self.marca_pos.currentIndex() != libre:
            self.marca_pos.setCurrentIndex(libre)
        self.repro.refrescar(self.leer_estilo(), t=self.linea.t)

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
        self._musica_en_linea()

    def _musica_en_linea(self):
        self.linea.poner_musica(self.musica["titulo"] if self.musica else "")
        self.area.setFixedHeight(self.linea.alto_total() + 18)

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
        self.repro.detener()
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
            self.repro.refrescar(self.leer_estilo(), t=self.linea.t)
            return
        sub = self._tiempos(self.tabla.currentRow())
        t = self.base + ((sub[0] + sub[1]) / 2 if sub else max(self.linea.t, self._rango_rel()[0]))
        ruta = self.carpeta / "_preview.jpg"
        QApplication.setOverrideCursor(QCursor(Qt.WaitCursor))
        try:
            render.vista_previa(self.video, t, ruta, self.leer_diseno(),
                                sub[2] if sub else "", self.leer_estilo(), self.dims)
            pix = QPixmap(str(ruta))
            self.preview.setPixmap(pix.scaled(self.preview.size(), Qt.KeepAspectRatio,
                                              Qt.SmoothTransformation))
        except render.ErrorRender as e:
            self.preview.setText(f"No se pudo generar la vista previa:\n{e}")
        finally:
            QApplication.restoreOverrideCursor()

    def _guardar(self):
        if self._editando():
            self.tabla.setCurrentIndex(self.tabla.currentIndex())
            self.setFocus()                      # termina la celda que estabas escribiendo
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
        # los subtitulos ya vienen ajustados al recorte: la app no debe moverlos otra vez
        self.resultado = {"subtitulos": subs, "estilo": self.leer_estilo(), "diseno": diseno,
                          "inicio_s": ini, "fin_s": fin, "musica": self.leer_musica(),
                          "aplicar": self.aplicar.currentData()}
        self.accept()

    def done(self, r):
        self._timer.stop()
        self._timer_copia.stop()
        self.repro.cerrar()
        if hasattr(self, "player"):
            self.player.stop()
            self.player.setSource(QUrl())
        for f in ("_preview.jpg", "_fotograma.jpg", "_prueba_audio.m4a"):
            (self.carpeta / f).unlink(missing_ok=True)
        super().done(r)
