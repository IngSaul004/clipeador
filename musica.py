"""
MUSICA (logica) - by QuttaDev

De donde sale la musica de fondo y que licencia tiene:

  1. OPENVERSE (dentro de la app): buscador de la Fundacion WordPress con musica de
     licencia abierta (Jamendo, Freesound, Wikimedia...). Solo pedimos licencias que
     permiten MONETIZAR y usar en cualquier red:
        - CC0 y dominio publico (PDM): sin condiciones.
        - CC BY: libre, pero hay que dar CREDITO -> la app lo agrega sola al publicar.
     NO usamos CC BY-NC (prohibe uso comercial: un video monetizado lo es) ni CC BY-SA
     (obligaria a licenciar TU video igual) ni CC BY-ND.

  2. ARCHIVO DE TU PC: por ejemplo, de la Biblioteca de audio de YouTube. Esa musica
     esta autorizada SOLO para YouTube, asi que la app la marca como "solo YouTube" y
     para TikTok ofrece una version del clip sin musica.
"""

import re
import shutil
from pathlib import Path
from urllib.parse import urlencode

import motor

API = "https://api.openverse.org/v1/audio/"
LICENCIAS_OK = "cc0,pdm,by"           # las que permiten monetizar sin condiciones raras
URL_BIBLIOTECA_YOUTUBE = "https://www.youtube.com/audiolibrary"

ESTADOS = {   # "estado de animo" -> palabras de busqueda (en ingles: el catalogo esta en ingles)
    "Épica": "epic cinematic",
    "Divertida": "funny happy upbeat",
    "Gaming": "video game chiptune",
    "Electrónica": "electronic dance",
    "Lo-fi": "lofi chill",
    "Tensión": "suspense tension",
    "Rock": "rock energetic",
}

NOMBRE_LICENCIA = {"cc0": "CC0 (dominio público)", "pdm": "Dominio público", "by": "CC BY"}


def url_busqueda(texto: str, pagina=1) -> str:
    params = {"q": texto or "music", "category": "music", "license": LICENCIAS_OK,
              "page_size": 20, "page": pagina, "filter_dead": "true", "mature": "false"}
    return API + "?" + urlencode(params)


def leer_resultados(datos: dict) -> list[dict]:
    """Convierte la respuesta de Openverse en una lista simple (y vuelve a filtrar la
    licencia por seguridad: nunca confiar solo en el filtro del servidor)."""
    lista = []
    for r in datos.get("results", []):
        licencia = (r.get("license") or "").lower()
        if licencia not in LICENCIAS_OK.split(","):
            continue
        if not r.get("url"):
            continue
        duracion = r.get("duration") or 0          # Openverse la da en milisegundos
        lista.append({
            "id": r.get("id", ""),
            "titulo": (r.get("title") or "Sin título").strip(),
            "autor": (r.get("creator") or "Desconocido").strip(),
            "url": r["url"],
            "pagina": r.get("foreign_landing_url") or "",
            "licencia": licencia,
            "licencia_version": r.get("license_version") or "",
            "licencia_url": r.get("license_url") or "",
            "atribucion": r.get("attribution") or "",
            "duracion_s": round(duracion / 1000) if duracion > 1000 else duracion,
            "formato": (r.get("filetype") or Path(r["url"]).suffix.lstrip(".") or "mp3").lower(),
            "fuente": "openverse",
            "proveedor": r.get("source") or r.get("provider") or "",
        })
    return lista


def requiere_atribucion(m: dict | None) -> bool:
    return bool(m) and m.get("fuente") == "openverse" and m.get("licencia") == "by"


def solo_youtube(m: dict | None) -> bool:
    return bool(m) and m.get("fuente") == "youtube"


def texto_licencia(m: dict) -> str:
    nombre = NOMBRE_LICENCIA.get(m.get("licencia"), m.get("licencia", "").upper())
    if m.get("licencia") == "by" and m.get("licencia_version"):
        nombre += f" {m['licencia_version']}"
    return nombre


def credito(m: dict | None) -> str:
    """Texto de credito para la descripcion (obligatorio en CC BY, cortesia en los demas)."""
    if not m or m.get("fuente") not in ("openverse",):
        return ""
    base = f'Música: "{m["titulo"]}" de {m["autor"]} ({texto_licencia(m)})'
    if m.get("pagina"):
        base += f" {m['pagina']}"
    if m.get("licencia") == "by" and m.get("licencia_url"):
        base += f" - Licencia: {m['licencia_url']}"
    return base


def mmss(segundos) -> str:
    s = int(segundos or 0)
    return f"{s // 60}:{s % 60:02}"


def carpeta_cache() -> Path:
    c = motor.carpeta_datos() / "musica"
    c.mkdir(parents=True, exist_ok=True)
    return c


def nombre_archivo(m: dict) -> str:
    seguro = re.sub(r"[^\w\-]+", "_", f"{m['autor']}_{m['titulo']}")[:60].strip("_")
    return f"{seguro}_{m['id'][:8]}.{m.get('formato', 'mp3')}"


def copiar_a_proyecto(origen: Path, carpeta_proyecto: Path) -> str:
    """La musica se copia DENTRO del proyecto: asi el proyecto funciona aunque borres la
    cache o muevas la carpeta. Devuelve la ruta relativa (para el reporte.json)."""
    destino = carpeta_proyecto / "_musica"
    destino.mkdir(exist_ok=True)
    final = destino / origen.name
    if not final.exists():
        shutil.copy2(origen, final)
    return f"_musica/{final.name}"
