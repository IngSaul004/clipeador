"""
AYUDA (interfaz) - by QuttaDev

Piezas reutilizables para explicar la app:
    BotonAyuda      -> el "?" junto a una opcion; al hacer clic muestra una burbuja
    titulo_opcion() -> "Cantidad (?)" listo para poner sobre un campo
    con_ayuda()     -> una casilla + su "?" en una fila
    IndicadorPasos  -> Descargar > Audio > Transcribir > ... mientras trabaja
    Bienvenida      -> asistente de primeros pasos
    Guia            -> guia completa con indice
Los TEXTOS estan en ayuda.py.
"""

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

import ayuda
import tema


def _ic(nombre, rol="texto2", tam=16) -> QIcon:
    return tema.ACTUAL.icono(nombre, rol, tam) if tema.ACTUAL else QIcon()


def _repintar_con_tema(funcion):
    if tema.ACTUAL:
        tema.ACTUAL.cambio.connect(funcion)


# ---------------------------------------------------------------------------
# Burbuja y boton "?"
# ---------------------------------------------------------------------------
class Burbuja(QFrame):
    """Ventanita flotante con la explicacion. Se cierra sola al hacer clic fuera."""

    def __init__(self, clave, parent=None):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        info = ayuda.OPCIONES[clave]
        exterior = QVBoxLayout(self)
        exterior.setContentsMargins(0, 0, 0, 0)
        caja = QFrame()
        caja.setObjectName("burbuja")
        exterior.addWidget(caja)
        v = QVBoxLayout(caja)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(8)
        fila = QHBoxLayout()
        fila.setSpacing(8)
        icono = QLabel()
        icono.setPixmap(_ic("lightbulb", "acento", 16).pixmap(16, 16))
        fila.addWidget(icono)
        titulo = QLabel(info["titulo"])
        titulo.setObjectName("burbuja_titulo")
        fila.addWidget(titulo, 1)
        v.addLayout(fila)
        texto = QLabel(info["largo"])
        texto.setObjectName("burbuja_texto")
        texto.setWordWrap(True)
        texto.setTextFormat(Qt.RichText)
        texto.setFixedWidth(320)
        v.addWidget(texto)

    def mostrar_junto_a(self, widget):
        self.adjustSize()
        punto = widget.mapToGlobal(QPoint(0, widget.height() + 6))
        pantalla = widget.screen().availableGeometry()
        x = min(max(punto.x() - 20, pantalla.left() + 8), pantalla.right() - self.width() - 8)
        y = punto.y()
        if y + self.height() > pantalla.bottom() - 8:            # no cabe abajo: arriba
            y = widget.mapToGlobal(QPoint(0, 0)).y() - self.height() - 6
        self.move(x, y)
        self.show()


class BotonAyuda(QPushButton):
    def __init__(self, clave):
        super().__init__()
        self.clave = clave
        self.setObjectName("ayuda")
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(ayuda.OPCIONES[clave]["corto"] + "\n(clic para saber más)")
        self.setIconSize(QSize(15, 15))
        self.setFocusPolicy(Qt.NoFocus)
        self._repintar()
        _repintar_con_tema(self._repintar)
        self.clicked.connect(lambda: Burbuja(self.clave, self.window()).mostrar_junto_a(self))

    def _repintar(self):
        try:
            self.setIcon(_ic("circle-help", "tenue", 15))
        except RuntimeError:
            pass


def titulo_opcion(texto, clave, nombre="muy_tenue") -> QWidget:
    """Etiqueta + (?) en una fila, para poner encima de un campo."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(4)
    l = QLabel(texto)
    l.setObjectName(nombre)
    l.setToolTip(ayuda.OPCIONES[clave]["corto"])
    h.addWidget(l)
    h.addWidget(BotonAyuda(clave))
    h.addStretch()
    return w


def con_ayuda(widget, clave) -> QWidget:
    """Cualquier widget (casilla, boton) + (?) a su derecha."""
    widget.setToolTip(ayuda.OPCIONES[clave]["corto"])
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(6)
    h.addWidget(widget)
    h.addWidget(BotonAyuda(clave))
    h.addStretch()
    return w


def descripcion(texto="") -> QLabel:
    l = QLabel(texto)
    l.setObjectName("descripcion")
    l.setWordWrap(True)
    return l


# ---------------------------------------------------------------------------
# Indicador de pasos
# ---------------------------------------------------------------------------
class IndicadorPasos(QWidget):
    """[✓] [✓] [◌ Transcribir] [○] [○] -- cada paso con su icono; el activo con su nombre."""

    def __init__(self):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 2, 0, 2)
        h.setSpacing(6)
        self.iconos, self.nombres = [], []
        for i, (_, nombre, icono) in enumerate(ayuda.PASOS):
            ic = QLabel()
            ic.setToolTip(nombre)
            ic.setFixedSize(18, 18)
            h.addWidget(ic)
            lb = QLabel(nombre)
            lb.setObjectName("paso_activo")
            lb.hide()
            h.addWidget(lb)
            self.iconos.append(ic)
            self.nombres.append(lb)
            if i < len(ayuda.PASOS) - 1:
                flecha = QLabel("›")
                flecha.setObjectName("muy_tenue")
                h.addWidget(flecha)
        h.addStretch()
        self.pct = -1
        _repintar_con_tema(lambda: self.poner(self.pct))
        self.poner(-1)

    def paso_actual(self, pct):
        actual = -1
        for i, (desde, _, _) in enumerate(ayuda.PASOS):
            if pct >= desde:
                actual = i
        return actual

    def poner(self, pct):
        """pct < 0: nada empezado. pct >= 100: todo terminado."""
        self.pct = pct
        actual = self.paso_actual(pct) if pct >= 0 else -1
        for i, (_, _, icono) in enumerate(ayuda.PASOS):
            if pct >= 100 or i < actual:
                pix = _ic("check", "exito", 16)
            elif i == actual:
                pix = _ic(icono, "acento", 16)
            else:
                pix = _ic("circle", "borde_fuerte", 14)
            try:
                self.iconos[i].setPixmap(pix.pixmap(16, 16))
                self.nombres[i].setVisible(i == actual and pct < 100)
            except RuntimeError:
                return


# ---------------------------------------------------------------------------
# Bienvenida (primeros pasos)
# ---------------------------------------------------------------------------
class Bienvenida(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Bienvenido a Clipeador")
        self.setFixedSize(520, 440)
        v = QVBoxLayout(self)
        v.setContentsMargins(32, 30, 32, 22)
        v.setSpacing(14)

        self.pila = QStackedWidget()
        for icono, titulo, texto in ayuda.BIENVENIDA:
            pagina = QWidget()
            pv = QVBoxLayout(pagina)
            pv.setContentsMargins(0, 0, 0, 0)
            pv.setSpacing(14)
            ic = QLabel()
            ic.setPixmap(_ic(icono, "acento", 44).pixmap(44, 44))
            pv.addWidget(ic)
            t = QLabel(titulo)
            t.setObjectName("titulo")
            pv.addWidget(t)
            d = QLabel(texto)
            d.setObjectName("tenue")
            d.setWordWrap(True)
            d.setTextFormat(Qt.RichText)
            pv.addWidget(d)
            pv.addStretch()
            self.pila.addWidget(pagina)
        v.addWidget(self.pila, 1)

        fila = QHBoxLayout()
        self.puntos = QLabel()
        fila.addWidget(self.puntos)
        fila.addStretch()
        self.btn_omitir = QPushButton("Omitir")
        self.btn_omitir.setObjectName("plano")
        self.btn_omitir.clicked.connect(self.accept)
        fila.addWidget(self.btn_omitir)
        self.btn_atras = QPushButton("Anterior")
        self.btn_atras.setIcon(_ic("arrow-left"))
        self.btn_atras.clicked.connect(lambda: self._ir(-1))
        fila.addWidget(self.btn_atras)
        self.btn_sig = QPushButton()
        self.btn_sig.setObjectName("principal")
        self.btn_sig.setLayoutDirection(Qt.RightToLeft)      # icono a la derecha del texto
        self.btn_sig.clicked.connect(lambda: self._ir(1))
        fila.addWidget(self.btn_sig)
        v.addLayout(fila)
        self._ir(0)

    def _ir(self, paso):
        i = self.pila.currentIndex() + paso
        if i >= self.pila.count():
            self.accept()
            return
        self.pila.setCurrentIndex(max(i, 0))
        i = self.pila.currentIndex()
        ultimo = i == self.pila.count() - 1
        self.btn_atras.setVisible(i > 0)
        self.btn_omitir.setVisible(not ultimo)
        self.btn_sig.setText("¡Empezar!" if ultimo else "Siguiente")
        self.btn_sig.setIcon(_ic("check" if ultimo else "arrow-right", "#FFFFFF"))
        c = tema.ACTUAL.colores if tema.ACTUAL else tema.OSCURO
        self.puntos.setText("  ".join(
            f"<span style='color:{c['acento'] if k == i else c['borde_fuerte']}; font-size:18px'>●</span>"
            for k in range(self.pila.count())))


# ---------------------------------------------------------------------------
# Guia completa
# ---------------------------------------------------------------------------
class Guia(QDialog):
    def __init__(self, parent=None, seccion=0):
        super().__init__(parent)
        self.setWindowTitle("Guía de Clipeador")
        self.resize(820, 560)
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 16, 16, 16)
        h.setSpacing(14)

        self.indice = QListWidget()
        self.indice.setObjectName("guia_indice")
        self.indice.setFixedWidth(230)
        self.indice.setIconSize(QSize(18, 18))
        for icono, titulo, _ in ayuda.GUIA:
            self.indice.addItem(QListWidgetItem(_ic(icono, "texto2", 18), titulo))
        h.addWidget(self.indice)

        self.texto = QTextBrowser()
        self.texto.setOpenExternalLinks(True)
        h.addWidget(self.texto, 1)
        self.indice.currentRowChanged.connect(self._mostrar)
        self.indice.setCurrentRow(seccion)

    def _mostrar(self, i):
        if 0 <= i < len(ayuda.GUIA):
            _, titulo, html = ayuda.GUIA[i]
            c = tema.ACTUAL.colores if tema.ACTUAL else tema.OSCURO
            self.texto.setHtml(
                f"<div style='line-height:150%; color:{c['texto']}'>"
                f"<h2 style='margin-bottom:8px'>{titulo}</h2>{html}</div>")
