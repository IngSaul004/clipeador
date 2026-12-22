"""
TEMA - by QuttaDev

Todo lo visual de la app en un solo lugar:
    - Dos paletas (oscura y clara) con los MISMOS nombres de color.
    - La hoja de estilos (QSS) se GENERA a partir de la paleta: un solo diseno,
      dos juegos de colores. Asi nunca se "olvida" un color en uno de los temas.
    - Iconos SVG (set Lucide, licencia ISC) pintados con el color del tema.
    - Sigue el tema de Windows (claro/oscuro) y cambia en vivo si lo cambias.
"""

import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer

# ---------------------------------------------------------------------------
# Paletas
# ---------------------------------------------------------------------------
OSCURO = {
    "fondo": "#101012", "superficie": "#1C1C1E", "superficie2": "#262628", "elevado": "#323235",
    "borde": "#2E2E31", "borde_fuerte": "#48484A", "boton": "#2C2C2F",
    "texto": "#F5F5F7", "texto2": "#AEAEB4", "tenue": "#8E8E93",
    "acento": "#8B5CF6", "acento_hover": "#9D74F8", "acento_suave": "#2F2750",
    "acento2": "#64D2FF", "peligro": "#FF5A52", "peligro_suave": "#3B2021",
    "exito": "#30D158", "seleccion": "#2F2750", "video": "#000000", "segmento": "#48484D",
    "acento_texto": "#B79BFF",
}
CLARO = {
    "fondo": "#F2F2F7", "superficie": "#FFFFFF", "superficie2": "#F5F5F9", "elevado": "#E9E9EE",
    "borde": "#E3E3E8", "borde_fuerte": "#C7C7CC", "boton": "#E9E9EF",
    "texto": "#1C1C1E", "texto2": "#55555B", "tenue": "#737379",
    "acento": "#7C3AED", "acento_hover": "#6D28D9", "acento_suave": "#ECE5FD",
    "acento2": "#0077A8", "peligro": "#D92D20", "peligro_suave": "#FDEBEA",
    "exito": "#1E8E3E", "seleccion": "#ECE5FD", "video": "#000000", "segmento": "#FFFFFF",
    "acento_texto": "#6D28D9",
}


def carpeta_iconos() -> Path:
    return Path(__file__).resolve().parent / "recursos" / "iconos"   # junto al codigo


# ---------------------------------------------------------------------------
# Iconos SVG
# ---------------------------------------------------------------------------
_cache: dict = {}


def icono(nombre: str, color: str, tam: int = 18) -> QIcon:
    """Carga recursos/iconos/<nombre>.svg y lo pinta del color pedido.
    Los SVG de Lucide usan stroke="currentColor": lo reemplazamos por el color."""
    clave = (nombre, color, tam)
    if clave in _cache:
        return _cache[clave]
    ruta = carpeta_iconos() / f"{nombre}.svg"
    if not ruta.exists():
        return QIcon()
    svg = ruta.read_text(encoding="utf-8").replace("currentColor", color)
    render = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    ic = QIcon()
    for escala in (1, 2):                      # nitido tambien en pantallas 4K / 150%
        pix = QPixmap(tam * escala, tam * escala)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        render.render(p, QRectF(0, 0, tam * escala, tam * escala))
        p.end()
        pix.setDevicePixelRatio(escala)
        ic.addPixmap(pix)
    _cache[clave] = ic
    return ic


# ---------------------------------------------------------------------------
# Hoja de estilos
# ---------------------------------------------------------------------------
def qss(c: dict) -> str:
    i = carpeta_iconos().as_posix()
    no = "qss-no-oscuro" if c is OSCURO else "qss-no-claro"
    return f"""
* {{ font-family: 'Segoe UI Variable Text', 'Segoe UI', 'Inter', sans-serif; font-size: 13px;
     color: {c['texto']}; outline: none; }}
QMainWindow, QDialog, QWidget#raiz {{ background: {c['fondo']}; }}
QToolTip {{ background: {c['elevado']}; color: {c['texto']}; border: none; padding: 6px 8px; }}

/* --- tarjetas: sin bordes, se separan por color --- */
QFrame#panel, QFrame#grupo {{ background: {c['superficie']}; border: none; border-radius: 14px; }}
QFrame#separador {{ background: {c['borde']}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#chip {{ background: {c['superficie2']}; border: none; border-radius: 10px; }}

/* --- textos --- */
QLabel {{ background: transparent; }}
QLabel#grande {{ font-size: 26px; font-weight: 700; }}
QLabel#titulo {{ font-size: 20px; font-weight: 700; }}
QLabel#marca {{ color: {c['acento']}; font-weight: 600; font-size: 12px; }}
QLabel#version {{ color: {c['tenue']}; font-size: 12px; }}
QLabel#seccion {{ font-size: 15px; font-weight: 600; }}
QLabel#subseccion {{ color: {c['tenue']}; font-size: 12px; font-weight: 500; }}
QLabel#tenue {{ color: {c['texto2']}; }}
QLabel#muy_tenue {{ color: {c['tenue']}; font-size: 12px; }}
QLabel#estado_ok {{ color: {c['exito']}; font-weight: 600; }}
QLabel#estado_error {{ color: {c['peligro']}; font-weight: 600; }}
QLabel#acento {{ color: {c['acento2']}; font-weight: 600; }}

/* --- campos --- */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextBrowser {{
    background: {c['superficie2']}; border: 1px solid {c['borde']}; border-radius: 9px;
    padding: 5px 10px; selection-background-color: {c['acento']}; selection-color: white; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{
    border-color: {c['acento']}; }}
QLineEdit:disabled {{ color: {c['tenue']}; }}
QLineEdit#entrada {{ font-size: 15px; padding: 11px 12px; border-radius: 12px;
    background: {c['superficie']}; }}
/* numeros con  -  5  +  */
QSpinBox, QDoubleSpinBox {{ padding: 5px 1px; qproperty-alignment: AlignCenter; }}
QSpinBox QLineEdit, QDoubleSpinBox QLineEdit {{ padding: 0; border: none; background: transparent; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border;
    subcontrol-position: center right; width: 30px; height: 28px; border: none; background: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border;
    subcontrol-position: center left; width: 30px; height: 28px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({i}/qss-mas.svg); width: 14px; height: 14px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({i}/qss-menos.svg); width: 14px;
    height: 14px; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox::down-arrow {{ image: url({i}/qss-abajo.svg); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {c['superficie']}; border: 1px solid {c['borde']};
    border-radius: 10px; padding: 4px; selection-background-color: {c['acento_suave']};
    selection-color: {c['texto']}; }}
QPlainTextEdit#registro {{ font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 11px;
    color: {c['texto2']}; }}
QPlainTextEdit#cita {{ background: transparent; border: none; padding: 0; color: {c['texto2']}; }}

/* --- botones --- */
QPushButton {{ background: {c['boton']}; border: 1px solid transparent; border-radius: 9px;
    padding: 6px 12px; font-weight: 500; }}
QPushButton:hover {{ background: {c['elevado']}; }}
QPushButton:pressed {{ background: {c['borde_fuerte']}; }}
QPushButton:focus {{ border-color: {c['acento']}; }}
QPushButton:disabled {{ color: {c['tenue']}; background: {c['superficie2']}; }}
QPushButton::menu-indicator {{ width: 0; image: none; }}
QPushButton#principal {{ background: {c['acento']}; color: white; font-weight: 600; padding: 7px 16px; }}
QPushButton#principal:hover {{ background: {c['acento_hover']}; }}
QPushButton#principal:disabled {{ background: {c['elevado']}; color: {c['tenue']}; }}
QPushButton#enorme {{ background: {c['acento']}; color: white; font-weight: 600; font-size: 15px;
    padding: 12px 18px; border-radius: 13px; }}
QPushButton#enorme:hover {{ background: {c['acento_hover']}; }}
QPushButton#enorme:disabled {{ background: {c['elevado']}; color: {c['tenue']}; }}
QPushButton#secundario {{ background: {c['acento_suave']}; color: {c['acento_texto']}; font-weight: 600; }}
QPushButton#secundario:disabled {{ background: {c['superficie2']}; color: {c['tenue']}; }}
QPushButton#peligro {{ color: {c['peligro']}; }}
QPushButton#peligro:hover {{ background: {c['peligro_suave']}; }}
QPushButton#icono {{ padding: 6px; min-width: 20px; }}
QPushButton#plano {{ background: transparent; padding: 6px 10px; }}
QPushButton#plano:hover {{ background: {c['elevado']}; }}
QPushButton#enlace {{ background: transparent; color: {c['acento_texto']}; font-weight: 600;
    padding: 6px 6px; }}
QPushButton#redondo {{ background: {c['acento']}; border-radius: 19px; min-width: 38px; max-width: 38px;
    min-height: 38px; max-height: 38px; padding: 0; }}
QPushButton#redondo:hover {{ background: {c['acento_hover']}; }}
QPushButton#fila {{ background: transparent; border-radius: 14px; padding: 13px 14px; text-align: left; }}
QPushButton#fila:hover {{ background: {c['superficie2']}; }}

/* boton con el texto debajo del icono (herramientas del editor) */
QToolButton#herramienta {{ background: transparent; border: none; border-radius: 9px; padding: 4px 7px;
    font-size: 11px; color: {c['texto2']}; }}
QToolButton#herramienta:hover {{ background: {c['elevado']}; color: {c['texto']}; }}
QToolButton#herramienta:pressed {{ background: {c['borde_fuerte']}; }}
QToolButton#herramienta:disabled {{ color: {c['borde_fuerte']}; }}

/* --- control de segmentos:  [ Crear | Mis clips ] --- */
QFrame#segmentos {{ background: {c['boton']}; border-radius: 10px; }}
QPushButton#segmento {{ background: transparent; border-radius: 8px; padding: 5px 20px;
    color: {c['texto2']}; font-weight: 600; }}
QPushButton#segmento:checked {{ background: {c['segmento']}; color: {c['texto']}; }}

/* --- casillas = interruptores --- */
QCheckBox {{ spacing: 9px; background: transparent; }}
QCheckBox::indicator {{ width: 36px; height: 22px; image: url({i}/{no}.svg); }}
QCheckBox::indicator:checked {{ image: url({i}/qss-si.svg); }}
QTableWidget::indicator, QListWidget::indicator {{ width: 36px; height: 22px; }}

/* --- progreso / deslizadores --- */
QProgressBar {{ background: {c['elevado']}; border: none; border-radius: 3px; max-height: 6px;
    min-height: 6px; text-align: center; font-size: 1px; color: transparent; }}
QProgressBar::chunk {{ border-radius: 3px; background: {c['acento']}; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['borde_fuerte']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['acento']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; border: 1px solid {c['borde_fuerte']}; width: 16px;
    height: 16px; margin: -7px 0; border-radius: 9px; }}

/* --- listas, tablas, pestanas --- */
QListWidget, QListView {{ background: transparent; border: none; }}
QTableWidget {{ background: transparent; alternate-background-color: transparent;
    gridline-color: {c['borde']}; border: none;
    selection-background-color: {c['seleccion']}; selection-color: {c['texto']}; }}
QTableWidget::item {{ padding: 0 6px; border: none; }}
QTableWidget QLineEdit {{ border-radius: 0; padding: 0 5px; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: {c['superficie']}; color: {c['tenue']}; border: none;
    border-bottom: 1px solid {c['borde']}; padding: 5px 6px; font-weight: 500; font-size: 12px; }}
QTabWidget::pane {{ background: {c['superficie']}; border: none; border-radius: 14px; top: 6px;
    margin-bottom: 6px; }}
QTabWidget > QWidget > QWidget {{ background: {c['superficie']}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {c['texto2']}; padding: 6px 13px; margin-right: 2px;
    border: none; border-radius: 9px; font-weight: 500; }}
QTabBar::tab:hover {{ color: {c['texto']}; background: {c['superficie2']}; }}
QTabBar::tab:selected {{ color: {c['texto']}; background: {c['segmento']}; font-weight: 600; }}

QSplitter::handle {{ background: transparent; width: 12px; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea#hoja_tab, QScrollArea#hoja_tab > QWidget > QWidget {{ background: {c['superficie']}; }}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['borde_fuerte']}; border-radius: 2px; min-height: 30px; }}
QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c['borde_fuerte']}; border-radius: 2px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {c['tenue']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMenu {{ background: {c['superficie']}; border: 1px solid {c['borde']}; border-radius: 10px;
    padding: 5px; }}
QMenu::item {{ padding: 7px 18px 7px 12px; border-radius: 7px; }}
QMenu::item:selected {{ background: {c['acento_suave']}; }}
QMenu::item:disabled {{ color: {c['tenue']}; }}
QMenu::separator {{ height: 1px; background: {c['borde']}; margin: 4px 8px; }}

/* --- publicar --- */
QPushButton#chip {{ background: {c['superficie2']}; border: 1px solid {c['borde']};
    border-radius: 11px; padding: 4px 11px; font-size: 12px; color: {c['texto2']}; }}
QPushButton#chip:hover {{ border-color: {c['borde_fuerte']}; }}
QPushButton#chip:checked {{ background: {c['acento_suave']}; border-color: {c['acento']};
    color: {c['acento']}; font-weight: 600; }}
QFrame#arrastrar {{ background: {c['superficie2']}; border: 1.5px dashed {c['acento']};
    border-radius: 10px; }}
QFrame#arrastrar:hover {{ background: {c['acento_suave']}; }}
QLabel#seccion_chica {{ font-weight: 600; }}
QLabel#previa {{ background: {c['superficie2']}; border: 1px solid {c['borde']};
    border-radius: 8px; padding: 8px 10px; color: {c['texto2']}; font-size: 12px; }}
QListWidget#lista_publicar::item {{ padding: 6px; border-radius: 8px; margin: 2px 0; }}
QListWidget#lista_publicar::item:selected {{ background: {c['acento_suave']}; color: {c['texto']}; }}
QListWidget#lista_publicar::item:hover:!selected {{ background: {c['elevado']}; }}

/* --- ayuda --- */
QFrame#burbuja {{ background: {c['superficie']}; border: 1px solid {c['borde_fuerte']};
    border-radius: 12px; }}
QLabel#burbuja_titulo {{ font-weight: 700; font-size: 14px; }}
QLabel#burbuja_texto {{ color: {c['texto2']}; }}
QPushButton#ayuda {{ background: transparent; border: none; padding: 0; min-width: 18px;
    max-width: 18px; min-height: 18px; max-height: 18px; border-radius: 9px; }}
QPushButton#ayuda:hover {{ background: {c['acento_suave']}; }}
QLabel#descripcion {{ color: {c['tenue']}; font-size: 12px; padding: 0 2px; }}
QLabel#paso_activo {{ color: {c['acento']}; font-weight: 600; font-size: 12px; }}
QListWidget#guia_indice::item {{ padding: 9px 10px; border-radius: 8px; margin: 1px 0; }}
QListWidget#guia_indice::item:selected {{ background: {c['acento_suave']}; color: {c['acento']}; }}
QListWidget#guia_indice::item:hover:!selected {{ background: {c['elevado']}; }}
"""


def paleta_qt(c: dict) -> QPalette:
    """Paleta nativa: hace que los dialogos del sistema (abrir archivo, colores,
    mensajes) tambien respeten el tema."""
    p = QPalette()
    rol = {
        QPalette.Window: c["fondo"], QPalette.WindowText: c["texto"], QPalette.Base: c["superficie2"],
        QPalette.AlternateBase: c["superficie"], QPalette.Text: c["texto"],
        QPalette.Button: c["superficie2"], QPalette.ButtonText: c["texto"],
        QPalette.Highlight: c["acento"], QPalette.HighlightedText: "#FFFFFF",
        QPalette.ToolTipBase: c["elevado"], QPalette.ToolTipText: c["texto"],
        QPalette.PlaceholderText: c["tenue"], QPalette.Link: c["acento"],
        QPalette.Mid: c["borde"], QPalette.Midlight: c["borde_fuerte"], QPalette.Dark: c["fondo"],
    }
    for r, color in rol.items():
        p.setColor(r, QColor(color))
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(c["tenue"]))
    p.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(c["tenue"]))
    return p


# ---------------------------------------------------------------------------
# Gestor de tema
# ---------------------------------------------------------------------------
ACTUAL: "GestorTema | None" = None    # el gestor activo (para modulos que no lo reciben)
class GestorTema(QObject):
    """modo: "sistema" | "claro" | "oscuro". Emite 'cambio' cuando cambian los colores."""
    cambio = Signal()

    def __init__(self, app, modo="sistema"):
        super().__init__(app)
        global ACTUAL
        ACTUAL = self
        self.app = app
        self.modo = modo
        self.colores = OSCURO
        sugerencias = QGuiApplication.styleHints()
        # Qt 6.5+: avisa cuando el usuario cambia Windows de claro a oscuro
        if hasattr(sugerencias, "colorSchemeChanged"):
            sugerencias.colorSchemeChanged.connect(lambda *_: self.aplicar())

    def es_oscuro(self) -> bool:
        if self.modo == "oscuro":
            return True
        if self.modo == "claro":
            return False
        esquema = QGuiApplication.styleHints().colorScheme()
        return esquema != Qt.ColorScheme.Light     # Unknown -> oscuro (nuestro diseno original)

    def poner_modo(self, modo: str):
        self.modo = modo
        self.aplicar()

    def aplicar(self):
        self.colores = OSCURO if self.es_oscuro() else CLARO
        self.app.setPalette(paleta_qt(self.colores))
        self.app.setStyleSheet(qss(self.colores))
        self.cambio.emit()

    def icono(self, nombre, rol="texto2", tam=18) -> QIcon:
        color = self.colores.get(rol, rol)    # rol de la paleta o un color directo ("#fff")
        return icono(nombre, color, tam)
