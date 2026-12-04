"""
Marca del canal: una "pastilla" con tu logo y tu nombre que va arriba del clip
(como hacen muchos streamers para que la gente sepa donde encontrarlos).

Se dibuja UNA vez con Qt (texto con buena fuente, bordes suaves, transparencia) y se guarda
como PNG. Despues ffmpeg solo la pega encima de cada clip: es rapido y siempre se ve igual.

Sobre los logos: no traemos los logos de Kick, Twitch o YouTube dentro de la app. Son marcas
registradas y cada plataforma pide usar SUS archivos oficiales y seguir SUS reglas. Por eso:
  - sin logo, usamos un icono generico de "en vivo" con el color de la plataforma;
  - si quieres el logo oficial, lo descargas de su pagina de marca y lo eliges aqui.
"""
import json
import shutil
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetrics, QImage, QPainter,
                           QPainterPath, QPen)
from PySide6.QtSvg import QSvgRenderer

import motor
import render

ANCHO_REF = 1080          # la imagen se dibuja para un video de 1080 de ancho

PLATAFORMAS = {
    # color de fondo, color del texto, como se escribe la direccion
    "kick":    {"nombre": "Kick", "fondo": "#53FC18", "texto": "#0B0E0F", "prefijo": "kick.com/",
                "marca_url": ""},
    "twitch":  {"nombre": "Twitch", "fondo": "#9146FF", "texto": "#FFFFFF", "prefijo": "twitch.tv/",
                "marca_url": "https://www.twitch.tv/p/brand/"},
    "youtube": {"nombre": "YouTube", "fondo": "#FF0033", "texto": "#FFFFFF", "prefijo": "@",
                "marca_url": "https://www.youtube.com/howyoutubeworks/resources/brand-resources/"},
    "tiktok":  {"nombre": "TikTok", "fondo": "#121212", "texto": "#FFFFFF", "prefijo": "@",
                "marca_url": ""},
    "otra":    {"nombre": "Otra", "fondo": "#7C5CFF", "texto": "#FFFFFF", "prefijo": "",
                "marca_url": ""},
}

DEFAULT = {"plataforma": "kick", "nombre": "", "direccion": True, "logo": "", "tamano": 100}

# icono generico "en vivo" (Lucide "radio", licencia ISC): NO es el logo de ninguna plataforma
_ICONO_VIVO = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
               'stroke="{c}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
               '<path d="M4.9 19.1C1 15.2 1 8.8 4.9 4.9"/><path d="M7.8 16.2c-2.3-2.3-2.3-6.1 0-8.5"/>'
               '<circle cx="12" cy="12" r="2" fill="{c}"/><path d="M16.2 7.8c2.3 2.3 2.3 6.1 0 8.5"/>'
               '<path d="M19.1 4.9C23 8.8 23 15.1 19.1 19"/></svg>')


# ---------------------------------------------------------------------------
# Configuracion (se guarda en QSettings como JSON)
# ---------------------------------------------------------------------------
def leer(ajustes) -> dict:
    try:
        return {**DEFAULT, **json.loads(ajustes.value("marca", "{}"))}
    except (TypeError, ValueError):
        return dict(DEFAULT)


def guardar(ajustes, config: dict):
    ajustes.setValue("marca", json.dumps(config))


def texto_de(config: dict) -> str:
    nombre = config.get("nombre", "").strip().lstrip("@")
    if not nombre:
        return ""
    p = PLATAFORMAS.get(config.get("plataforma"), PLATAFORMAS["otra"])
    return (p["prefijo"] + nombre) if config.get("direccion", True) else nombre


def copiar_logo(origen: Path) -> str:
    """Guarda una copia del logo junto a los datos de la app (si borras el original, no pasa nada)."""
    destino = motor.carpeta_datos() / f"marca_logo{origen.suffix.lower()}"
    for viejo in motor.carpeta_datos().glob("marca_logo.*"):
        if viejo != destino:
            viejo.unlink(missing_ok=True)
    shutil.copy2(origen, destino)
    return str(destino)


# ---------------------------------------------------------------------------
# Dibujo
# ---------------------------------------------------------------------------
_FUENTE = None


def _familia() -> str:
    global _FUENTE
    if _FUENTE is None:
        ruta = render.carpeta_recursos() / "fuentes" / "Poppins-ExtraBold.ttf"
        i = QFontDatabase.addApplicationFont(str(ruta))
        familias = QFontDatabase.applicationFontFamilies(i) if i >= 0 else []
        _FUENTE = familias[0] if familias else "Arial"
    return _FUENTE


def _pintar_logo(p: QPainter, ruta: str, caja: QRectF, color_icono: str):
    if ruta and Path(ruta).exists():
        if ruta.lower().endswith(".svg"):
            r = QSvgRenderer(ruta)
            if r.isValid():
                tam = r.defaultSize().scaled(caja.size().toSize(), Qt.KeepAspectRatio)
                x = caja.x() + (caja.width() - tam.width()) / 2
                y = caja.y() + (caja.height() - tam.height()) / 2
                r.render(p, QRectF(x, y, tam.width(), tam.height()))
                return
        img = QImage(ruta)
        if not img.isNull():
            img = img.scaled(caja.size().toSize(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawImage(int(caja.x() + (caja.width() - img.width()) / 2),
                        int(caja.y() + (caja.height() - img.height()) / 2), img)
            return
    # sin logo: icono generico "en vivo"
    QSvgRenderer(QByteArray(_ICONO_VIVO.format(c=color_icono).encode())).render(p, caja)


def dibujar(config: dict) -> QImage:
    """Devuelve la pastilla (fondo transparente) lista para pegar en un video de 1080 de ancho."""
    plat = PLATAFORMAS.get(config.get("plataforma"), PLATAFORMAS["otra"])
    texto = texto_de(config) or "tu_canal"
    t = max(60, min(int(config.get("tamano", 100)), 160)) / 100
    alto = round(84 * t)
    sombra = round(8 * t)

    f = QFont(_familia())
    f.setPixelSize(round(40 * t))
    ancho_texto = QFontMetrics(f).horizontalAdvance(texto)
    pad = round(18 * t)
    logo = alto - 2 * round(12 * t)
    ancho = min(pad + logo + round(14 * t) + ancho_texto + pad + round(6 * t), ANCHO_REF - 40)

    img = QImage(ancho + sombra * 2, alto + sombra * 2, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    caja = QRectF(sombra, sombra, ancho, alto)

    # sombra suave (unas capas semitransparentes) para que se lea sobre cualquier fondo
    for i in range(sombra, 0, -2):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 10))
        p.drawRoundedRect(caja.adjusted(-i / 2, -i / 2 + 3 * t, i / 2, i / 2 + 3 * t),
                          alto / 2 + i / 2, alto / 2 + i / 2)

    # pastilla: fondo oscuro + franja del color de la plataforma donde va el logo
    ruta = QPainterPath()
    ruta.addRoundedRect(caja, alto / 2, alto / 2)
    p.setClipPath(ruta)
    p.fillRect(caja, QColor(15, 15, 18, 235))
    franja = QRectF(caja.x(), caja.y(), pad + logo + round(8 * t), alto)
    p.fillRect(franja, QColor(plat["fondo"]))
    p.setClipping(False)
    p.setPen(QPen(QColor(255, 255, 255, 40), max(1.5, 2 * t)))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(caja.adjusted(1, 1, -1, -1), alto / 2, alto / 2)

    _pintar_logo(p, config.get("logo", ""),
                 QRectF(caja.x() + pad - round(2 * t), caja.y() + round(12 * t), logo, logo),
                 plat["texto"])

    p.setFont(f)
    p.setPen(QColor("#FFFFFF"))
    x_texto = franja.right() + round(14 * t)
    p.drawText(QRectF(x_texto, caja.y(), caja.right() - x_texto - pad / 2, alto),
               Qt.AlignVCenter | Qt.AlignLeft, texto)
    p.end()
    return img


def generar(config: dict) -> Path | None:
    """Dibuja y guarda la marca donde la busca render.py. Sin nombre no hay marca."""
    ruta = render.ruta_marca()
    if not texto_de(config):
        ruta.unlink(missing_ok=True)
        return None
    dibujar(config).save(str(ruta), "PNG")
    return ruta
