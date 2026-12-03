"""
PUBLICAR (logica) - by QuttaDev

Prepara todo para subir un clip a YouTube Shorts o TikTok:
    - detecta el JUEGO (Minecraft, Fortnite...) y el TIPO de momento (humor, tutorial...)
    - sugiere TITULOS a partir de lo que dices en el clip
    - sugiere HASHTAGS con una mezcla que funciona:
        juego + nicho + tema + alcance (#parati) + regional (#mexico) + tu hashtag
    - respeta los limites de cada red (YouTube: 100 caracteres de titulo y pocos hashtags)

No sube nada por si mismo: las APIs de subida exigen auditorias (ver Ayuda).
La ventana (publicar_ui.py) abre la pagina oficial, copia los textos y te deja
arrastrar el video. Asi tus videos salen publicos y monetizables, sin permisos.
"""

import json
import re
import time
from pathlib import Path

import motor
import render

URL_SUBIR = {
    "youtube": "https://www.youtube.com/upload",
    "tiktok": "https://www.tiktok.com/upload",
}
URL_TENDENCIAS = "https://ads.tiktok.com/business/creativecenter/trends/home"

LIMITES = {
    "youtube": {"titulo": 100, "texto": 5000, "hashtags": 4},
    "tiktok": {"titulo": 0, "texto": 2200, "hashtags": 6},
}
NOMBRES = {"youtube": "YouTube Shorts", "tiktok": "TikTok"}


def cargar_hashtags() -> dict:
    ruta = Path(__file__).resolve().parent / "recursos" / "hashtags.json"
    return json.loads(ruta.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Detectar juego y tipo de momento
# ---------------------------------------------------------------------------
def _contar(palabras, texto):
    return sum(len(re.findall(rf"\b{re.escape(motor.sin_acentos(p))}\b", texto)) for p in palabras)


def detectar_juego(titulo_directo: str, textos: list[str], datos=None) -> str | None:
    """El titulo del directo pesa mucho (los streamers suelen poner el juego ahi)."""
    datos = datos or cargar_hashtags()
    titulo = motor.sin_acentos(titulo_directo or "")
    todo = motor.sin_acentos(" ".join(textos))
    puntos = {}
    for clave, j in datos["juegos"].items():
        p = _contar(j["palabras"], titulo) * 5 + _contar(j["palabras"], todo)
        if p:
            puntos[clave] = p
    if not puntos:
        return None
    mejor = max(puntos, key=puntos.get)
    return mejor


TEMAS_PALABRAS = {
    "tutorial": ["como se", "asi se hace", "paso a paso", "tutorial", "configurar", "truco",
                 "te enseno", "les enseno", "aprende"],
    "servidor": ["servidor", "server", "plugin", "comando", "consola", "spigot", "paper",
                 "config", "puerto", "hosting"],
    "pvp": ["pvp", "mate", "matar", "kill", "pelea", "combate"],
}


def detectar_tema(texto: str) -> str:
    t = motor.sin_acentos(texto)
    groserias = sum(len(r.findall(t)) for r, _ in motor.PATRONES_GROSERIAS)
    risas = len(re.findall(r"(ja){2,}|(js){2,}", t))
    puntos = {tema: _contar(p, t) for tema, p in TEMAS_PALABRAS.items()}
    puntos["humor"] = risas * 2 + groserias
    if groserias >= 3 and risas == 0:
        puntos["rage"] = groserias
    mejor = max(puntos, key=puntos.get)
    return mejor if puntos[mejor] > 0 else "general"


# ---------------------------------------------------------------------------
# Hashtags
# ---------------------------------------------------------------------------
def sugerir_hashtags(plataforma, juego, tema, propio="", datos=None) -> list[str]:
    """Orden = importancia. En YouTube solo se ven los 3 primeros junto al titulo."""
    datos = datos or cargar_hashtags()
    lista = []
    j = datos["juegos"].get(juego) if juego else None
    if j:
        lista.append(j["principal"])
        nicho = j["nicho"].get(tema) or j["nicho"].get("general", [])
        lista += nicho[:1]
    else:
        lista.append("#gaming")
    lista += datos["temas"].get(tema, [])[:1]
    if propio:
        lista.append("#" + re.sub(r"[^\w]", "", propio.lstrip("#")).lower())
    lista += datos["alcance"].get(plataforma, [])[:1]
    if plataforma == "tiktok":
        lista += datos["regional"][:1]
    # sin repetidos, respetando el orden
    vistos, final = set(), []
    for h in lista:
        if h and h.lower() not in vistos:
            vistos.add(h.lower())
            final.append(h)
    return final[:LIMITES[plataforma]["hashtags"]]


def hashtags_disponibles(juego, datos=None) -> list[str]:
    """Todos los que se pueden elegir con un clic (los 'chips' de la ventana)."""
    datos = datos or cargar_hashtags()
    lista = []
    j = datos["juegos"].get(juego) if juego else None
    if j:
        lista.append(j["principal"])
        for v in j["nicho"].values():
            lista += v
    for v in datos["alcance"].values():
        lista += v
    lista += datos["regional"]
    for v in datos["temas"].values():
        lista += v
    lista += datos["generales_gaming"]
    vistos, final = set(), []
    for h in lista:
        if h.lower() not in vistos:
            vistos.add(h.lower())
            final.append(h)
    return final


# ---------------------------------------------------------------------------
# Titulos y textos
# ---------------------------------------------------------------------------
def _frase_fuerte(clip: dict) -> str:
    """La frase con mas 'emocion' (mismo puntaje que usa el motor), usando ORACIONES
    completas para que el titulo no quede cortado a la mitad."""
    texto = clip.get("lo_que_dices", "") or " ".join(s["t"] for s in clip.get("subtitulos", []))
    oraciones = []
    for o in re.split(r"(?<=[.!?])\s+", texto):
        # oraciones muy largas (Whisper a veces no pone puntos): partir en las comas
        oraciones += re.split(r"(?<=,)\s+", o) if len(o.split()) > 12 else [o]
    oraciones = [o.strip() for o in oraciones if len(o.split()) >= 2]
    # tambien pares de oraciones seguidas, si caben en un titulo
    candidatas = oraciones + [f"{a} {b}" for a, b in zip(oraciones, oraciones[1:])
                              if len(a) + len(b) < 75]
    if not candidatas:
        return ""
    return max(candidatas, key=lambda c: (motor.puntos_de_texto(c), -abs(len(c.split()) - 8)))


def _limpiar(frase: str, maximo=70) -> str:
    frase = re.sub(r"\s+", " ", frase).strip(" .,;")
    frase = re.sub(r"[\s,]*\b(ja|je|js){2,}\w*$", "", frase, flags=re.IGNORECASE)  # risa al final
    frase = frase.strip(" .,;")
    # muletillas al inicio: "bueno ahora vamos..." -> "ahora vamos..."
    frase = re.sub(r"^((bueno|este|pues|o sea|entonces|ok|okay|a ver)[,\s]+)+", "", frase,
                   flags=re.IGNORECASE)
    if len(frase) > maximo:
        frase = frase[:maximo].rsplit(" ", 1)[0] + "..."
    return frase[:1].upper() + frase[1:]


def sugerir_titulos(clip, juego_nombre="", tema="general", censurar=True) -> list[str]:
    frase = _limpiar(_frase_fuerte(clip))
    if censurar:
        frase = render.censurar(frase)
    j = juego_nombre or "mi directo"
    ideas = []
    if frase:
        emocion = motor.puntos_de_texto(frase) >= 2 and frase[-1] not in "!?."
        ideas.append(frase + ("!" if emocion else ""))
        ideas.append(f"{frase} | {j}" if juego_nombre else f"«{frase}»")
    extra = {
        "humor": f"Esto NO salió como esperaba en {j}",
        "rage": f"Perdí la paciencia en {j}",
        "tutorial": f"El truco que nadie te dice en {j}",
        "servidor": f"Configurando mi servidor de {j}… y pasó esto",
        "pvp": f"La pelea más intensa en {j}",
        "general": f"El mejor momento de mi directo de {j}",
    }
    ideas.append(extra.get(tema, extra["general"]))
    return [t[:LIMITES["youtube"]["titulo"]] for t in dict.fromkeys(ideas)]


def texto_base(clip, censurar=False) -> str:
    """Descripcion/caption sin hashtags: lo que dices, recortado."""
    texto = _limpiar(clip.get("lo_que_dices", ""), 180)
    return render.censurar(texto) if censurar else texto


def componer(plataforma, titulo, cuerpo, hashtags, pie="", musica=None, sin_musica=False) -> dict:
    """Lo que se copia y pega en cada red. Si el clip lleva musica con licencia CC, el
    credito se agrega solo (en CC BY es OBLIGATORIO)."""
    import musica as M
    tags = " ".join(hashtags)
    credito = "" if sin_musica else M.credito(musica)
    if plataforma == "youtube":
        partes = [cuerpo.strip(), credito, pie.strip(), tags]
        return {"titulo": titulo.strip(),
                "texto": "\n\n".join(p for p in partes if p)}
    # TikTok no tiene titulo aparte: todo va en el texto del video
    partes = [titulo.strip() if titulo else cuerpo.strip(), tags]
    texto = " ".join(p for p in partes if p)
    return {"titulo": "", "texto": texto + (f"\n\n{credito}" if credito else "")}


# ---------------------------------------------------------------------------
# Estado de publicacion (se guarda en reporte.json)
# ---------------------------------------------------------------------------
def estado(clip, plataforma) -> dict:
    return clip.setdefault("publicacion", {}).setdefault(plataforma, {})


def marcar_publicado(clip, plataforma, si=True):
    e = estado(clip, plataforma)
    e["publicado"] = time.strftime("%Y-%m-%d %H:%M") if si else None
