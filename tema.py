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
    "fondo": "#0D0F14", "superficie": "#151821", "superficie2": "#1C202B", "elevado": "#232836",
    "borde": "#262B38", "borde_fuerte": "#343A4B",
    "texto": "#E8EAF0", "texto2": "#A4ABBD", "tenue": "#6E768A",
    "acento": "#8B5CF6", "acento_hover": "#9D74F8", "acento_suave": "#2A2150",
    "acento2": "#22D3EE", "peligro": "#F05252", "peligro_suave": "#3A1D22",
    "exito": "#34D399", "seleccion": "#2A2150", "video": "#000000",
}
CLARO = {
    "fondo": "#F4F5F9", "superficie": "#FFFFFF", "superficie2": "#F7F8FB", "elevado": "#EEF0F5",
    "borde": "#E3E6EE", "borde_fuerte": "#CDD2DE",
    "texto": "#161922", "texto2": "#4B5263", "tenue": "#8A91A3",
    "acento": "#7C3AED", "acento_hover": "#6D28D9", "acento_suave": "#EEE7FE",
    "acento2": "#0891B2", "peligro": "#DC2626", "peligro_suave": "#FDECEC",
    "exito": "#059669", "seleccion": "#EEE7FE", "video": "#0B0C10",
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
    return f"""
* {{ font-family: 'Segoe UI Variable Text', 'Segoe UI', 'Inter', sans-serif; font-size: 13px;
     color: {c['texto']}; outline: none; }}
QMainWindow, QDialog, QWidget#raiz {{ background: {c['fondo']}; }}
QToolTip {{ background: {c['elevado']}; color: {c['texto']}; border: 1px solid {c['borde_fuerte']};
    border-radius: 6px; padding: 6px 8px; }}

/* --- tarjetas --- */
QFrame#panel {{ background: {c['superficie']}; border: 1px solid {c['borde']}; border-radius: 14px; }}
QFrame#separador {{ background: {c['borde']}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#chip {{ background: {c['superficie2']}; border: 1px solid {c['borde']}; border-radius: 10px; }}

/* --- textos --- */
QLabel {{ background: transparent; }}
QLabel#titulo {{ font-size: 20px; font-weight: 700; }}
QLabel#marca {{ color: {c['acento']}; font-weight: 600; font-size: 12px; }}
QLabel#version {{ color: {c['tenue']}; font-size: 12px; }}
QLabel#seccion {{ font-size: 15px; font-weight: 600; }}
QLabel#subseccion {{ color: {c['tenue']}; font-size: 11px; font-weight: 700; }}
QLabel#tenue {{ color: {c['texto2']}; }}
QLabel#muy_tenue {{ color: {c['tenue']}; font-size: 12px; }}
QLabel#estado_ok {{ color: {c['exito']}; font-weight: 600; }}
QLabel#estado_error {{ color: {c['peligro']}; font-weight: 600; }}
QLabel#acento {{ color: {c['acento2']}; font-weight: 600; }}

/* --- campos --- */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTextBrowser {{
    background: {c['superficie2']}; border: 1px solid {c['borde']}; border-radius: 8px;
    padding: 7px 10px; selection-background-color: {c['acento']}; selection-color: white; }}
QLineEdit:hover, QSpinBox:hover, QComboBox:hover {{ border-color: {c['borde_fuerte']}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {c['acento']}; }}
QLineEdit:disabled {{ color: {c['tenue']}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 18px; border: none; background: transparent; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {c['superficie']}; border: 1px solid {c['borde_fuerte']};
    border-radius: 8px; padding: 4px; selection-background-color: {c['acento_suave']};
    selection-color: {c['texto']}; }}
QPlainTextEdit#registro {{ font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 11px;
    color: {c['texto2']}; }}

/* --- botones --- */
QPushButton {{ background: {c['superficie2']}; border: 1px solid {c['borde']}; border-radius: 8px;
    padding: 8px 14px; font-weight: 500; }}
QPushButton:hover {{ background: {c['elevado']}; border-color: {c['borde_fuerte']}; }}
QPushButton:pressed {{ background: {c['borde']}; }}
QPushButton:disabled {{ color: {c['tenue']}; background: {c['superficie2']}; border-color: {c['borde']}; }}
QPushButton#principal {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {c['acento']},
    stop:1 {c['acento2']}); border: none; color: white; font-weight: 600; font-size: 14px;
    padding: 11px 16px; }}
QPushButton#principal:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 {c['acento_hover']}, stop:1 {c['acento2']}); }}
QPushButton#principal:disabled {{ background: {c['elevado']}; color: {c['tenue']}; }}
QPushButton#secundario {{ background: {c['acento_suave']}; border: 1px solid transparent;
    color: {c['acento']}; font-weight: 600; }}
QPushButton#secundario:hover {{ border-color: {c['acento']}; }}
QPushButton#peligro:hover {{ background: {c['peligro_suave']}; border-color: {c['peligro']};
    color: {c['peligro']}; }}
QPushButton#icono {{ padding: 7px; min-width: 20px; }}
QPushButton#plano {{ background: transparent; border: 1px solid transparent; padding: 7px 10px; }}
QPushButton#plano:hover {{ background: {c['elevado']}; }}

/* --- casillas --- */
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px;
    border: 1.5px solid {c['borde_fuerte']}; background: {c['superficie2']}; }}
QCheckBox::indicator:hover {{ border-color: {c['acento']}; }}
QCheckBox::indicator:checked {{ background: {c['acento']}; border-color: {c['acento']};
    image: url({(carpeta_iconos() / 'check-blanco.svg').as_posix()}); }}

/* --- progreso / deslizadores --- */
QProgressBar {{ background: {c['superficie2']}; border: 1px solid {c['borde']}; border-radius: 6px;
    text-align: center; height: 12px; font-size: 10px; color: {c['texto2']}; }}
QProgressBar::chunk {{ border-radius: 5px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 {c['acento']}, stop:1 {c['acento2']}); }}
QSlider::groove:horizontal {{ height: 4px; background: {c['borde_fuerte']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['acento']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: white; border: 2px solid {c['acento']}; width: 12px;
    height: 12px; margin: -6px 0; border-radius: 8px; }}

/* --- listas, tablas, pestanas --- */
QListWidget, QListView {{ background: transparent; border: none; }}
QTableWidget {{ background: {c['superficie2']}; alternate-background-color: {c['superficie']};
    gridline-color: {c['borde']}; border: 1px solid {c['borde']}; border-radius: 8px;
    selection-background-color: {c['seleccion']}; selection-color: {c['texto']}; }}
QHeaderView::section {{ background: {c['superficie']}; color: {c['tenue']}; border: none;
    border-bottom: 1px solid {c['borde']}; padding: 7px; font-weight: 600; font-size: 12px; }}
QTabWidget::pane {{ background: {c['superficie']}; border: 1px solid {c['borde']};
    border-radius: 12px; top: -1px; }}
QTabWidget > QWidget > QWidget {{ background: {c['superficie']}; }}
QTabBar::tab {{ background: transparent; color: {c['texto2']}; padding: 9px 16px; margin-right: 2px;
    border: none; border-bottom: 2px solid transparent; font-weight: 500; }}
QTabBar::tab:hover {{ color: {c['texto']}; }}
QTabBar::tab:selected {{ color: {c['acento']}; border-bottom: 2px solid {c['acento']}; font-weight: 600; }}

QSplitter::handle {{ background: transparent; width: 10px; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['borde_fuerte']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {c['tenue']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMenu {{ background: {c['superficie']}; border: 1px solid {c['borde_fuerte']}; border-radius: 8px;
    padding: 4px; }}
QMenu::item {{ padding: 7px 14px; border-radius: 6px; }}
QMenu::item:selected {{ background: {c['acento_suave']}; }}
QMenu::separator {{ height: 1px; background: {c['borde']}; margin: 4px 8px; }}

/* --- publicar --- */
QPushButton#chip {{ background: {c['superficie2']}; border: 1px solid {c['borde']};
    border-radius: 13px; padding: 4px 11px; font-size: 12px; color: {c['texto2']}; }}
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
