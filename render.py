"""
RENDER - by QuttaDev

Todo lo que tiene que ver con "como se VE" un clip:
    - detectar la webcam en el directo (OpenCV)
    - armar el diseno vertical (camara arriba + juego abajo, o juego con fondo difuminado)
    - convertir los subtitulos en un archivo .ass con fuente, colores y borde
    - renderizar con ffmpeg (el clip completo o un solo fotograma de vista previa)

motor.py decide QUE momentos cortar; render.py decide COMO se ven.
Por eso el editor de la app puede volver a renderizar un clip sin repetir el analisis.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ANCHO_V, ALTO_V = 1080, 1920   # salida vertical 9:16

ESTILO_DEFAULT = {
    "fuente": "Poppins",
    "tamano": 80,            # en pixeles, pensado para video de 1920 de alto
    "color": "#FFFFFF",
    "borde_color": "#000000",
    "borde": 6,
    "sombra": 0,
    "negrita": True,
    "mayusculas": True,
    "altura": 0.72,          # 0 = arriba, 1 = abajo (donde queda el borde inferior del texto)
    "palabras": 3,           # palabras por subtitulo (frases cortas = estilo Shorts/TikTok)
    "censurar": False,       # "puta" -> "p**a" en los subtitulos (el audio no cambia)
}

# raices de groserias para censurar (se compara cada palabra sin acentos)
_RAICES_GROSERIAS = re.compile(
    r"^(verg|put[oaií]|ching|cabron|pendej|mierd|culer|mamad|mames|mamas|carajo|joder|"
    r"pinch|ptm|ctm|alv|madraz)")


def censurar(texto: str) -> str:
    """'no mames, puto' -> 'no m***s, p**o'. Primera y ultima letra quedan visibles."""
    from motor import sin_acentos

    def tapar(m):
        palabra = m.group(0)
        if len(palabra) > 2 and _RAICES_GROSERIAS.match(sin_acentos(palabra)):
            return palabra[0] + "*" * (len(palabra) - 2) + palabra[-1]
        return palabra
    return re.sub(r"\w+", tapar, texto)

FORMATOS = {
    "camara": "Vertical: cámara arriba + juego",
    "completo": "Vertical: juego completo (fondo difuminado)",
    "horizontal": "Horizontal (formato original)",
}


class ErrorRender(Exception):
    pass


# ---------------------------------------------------------------------------
# Rutas y ffmpeg
# ---------------------------------------------------------------------------
def carpeta_recursos() -> Path:
    if hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS) / "recursos"
    return Path(__file__).resolve().parent / "recursos"


def ffmpeg_exe() -> str:
    from motor import ruta_ffmpeg
    return ruta_ffmpeg()


def ejecutar_ffmpeg(args, cwd=None):
    """Ejecuta ffmpeg sin consola y sin esperar teclas. Lanza ErrorRender si falla."""
    flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
    r = subprocess.run([ffmpeg_exe(), "-nostdin", "-y", "-hide_banner", "-loglevel", "error", *args],
                       cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", **flags)
    if r.returncode != 0:
        raise ErrorRender("ffmpeg fallo:\n" + r.stderr[-1500:])


def dimensiones(video) -> tuple[int, int]:
    import cv2
    cap = cv2.VideoCapture(str(video))
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    if not w or not h:
        raise ErrorRender(f"No se pudo leer el video: {video}")
    return w, h


def _par(x):
    return int(round(x / 2)) * 2


# ---------------------------------------------------------------------------
# Deteccion de webcam
# ---------------------------------------------------------------------------
def detectar_camara(video, duracion_s, muestras=30):
    """
    Busca una cara que aparezca SIEMPRE en el mismo lugar (eso es una webcam en overlay).
    Devuelve [x, y, ancho, alto] en pixeles del video original, o None.

    Logica:
      1. Toma ~30 fotogramas repartidos en todo el directo.
      2. En cada uno detecta caras (Haar cascade de OpenCV, rapido y sin internet).
      3. Agrupa las caras por posicion: la webcam es el grupo que aparece en muchos fotogramas.
      4. Con la posicion y tamano de la cara estima el recuadro completo de la camara.
    """
    import cv2
    import numpy as np

    detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    cap = cv2.VideoCapture(str(video))
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    escala = 960 / W if W > 960 else 1.0
    caras, leidos = [], 0
    for k in range(muestras):
        t = duracion_s * (0.05 + 0.9 * k / max(muestras - 1, 1))
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            continue
        leidos += 1
        gris = cv2.cvtColor(cv2.resize(frame, None, fx=escala, fy=escala), cv2.COLOR_BGR2GRAY)
        hs = gris.shape[0]
        for (x, y, w, h) in detector.detectMultiScale(
                gris, scaleFactor=1.1, minNeighbors=6,
                minSize=(int(hs * 0.04),) * 2, maxSize=(int(hs * 0.5),) * 2):
            caras.append(((x + w / 2) / escala, (y + h / 2) / escala, w / escala))
    cap.release()
    if leidos == 0 or not caras:
        return None

    # el grupo mas grande de caras en (casi) el mismo lugar
    caras = np.array(caras)
    mejor = None
    for c in caras:
        cerca = caras[np.hypot(caras[:, 0] - c[0], caras[:, 1] - c[1]) < c[2] * 0.6]
        if mejor is None or len(cerca) > len(mejor):
            mejor = cerca
    if len(mejor) < max(3, leidos * 0.25):  # aparece en menos de 1/4 de los fotogramas
        return None
    cx, cy, fw = np.median(mejor, axis=0)

    # la cara ocupa mas o menos el centro-alto de una camara 4:3
    w, h = fw * 3.5, fw * 2.65
    x = min(max(cx - w / 2, 0), W - w)
    y = min(max(cy - h * 0.42, 0), H - h)
    w, h = min(w, W), min(h, H)
    return [_par(max(x, 0)), _par(max(y, 0)), _par(w), _par(h)]


# ---------------------------------------------------------------------------
# Diseno (filtro de ffmpeg)
# ---------------------------------------------------------------------------
def construir_filtro(diseno: dict, W: int, H: int):
    """Devuelve (filtro, ancho_salida, alto_salida)."""
    modo = diseno.get("modo", "completo")
    cam = diseno.get("camara")

    if modo == "camara" and cam:
        cx, cy, cw, ch = cam
        alto_cam = min(max(_par(ANCHO_V * ch / cw), 420), 900)
        alto_juego = ALTO_V - alto_cam
        # del juego tomamos una franja central con la proporcion que cabe abajo
        gw = min(W, _par(H * ANCHO_V / alto_juego))
        gx = _par((W - gw) / 2)
        # si el recorte del juego alcanza a la webcam, lo movemos al lado contrario
        if gx < cx + cw and cx < gx + gw:
            if cx + cw / 2 > W / 2 and cx - gw >= 0:
                gx = _par(cx - gw)
            elif cx + cw / 2 <= W / 2 and cx + cw + gw <= W:
                gx = _par(cx + cw)
        filtro = (
            f"[0:v]crop={cw}:{ch}:{cx}:{cy},"
            f"scale={ANCHO_V}:{alto_cam}:force_original_aspect_ratio=increase,"
            f"crop={ANCHO_V}:{alto_cam},setsar=1[cam];"
            f"[0:v]crop={gw}:{H}:{gx}:0,scale={ANCHO_V}:{alto_juego},setsar=1[juego];"
            f"[cam][juego]vstack=inputs=2"
        )
        return filtro, ANCHO_V, ALTO_V

    if modo in ("camara", "completo"):
        filtro = (
            f"[0:v]scale={ANCHO_V}:{ALTO_V}:force_original_aspect_ratio=increase,"
            f"crop={ANCHO_V}:{ALTO_V},boxblur=20:5[fondo];"
            f"[0:v]scale={ANCHO_V}:-2[frente];"
            f"[fondo][frente]overlay=(W-w)/2:(H-h)/2,setsar=1"
        )
        return filtro, ANCHO_V, ALTO_V

    return "[0:v]setsar=1", _par(W), _par(H)  # horizontal


# ---------------------------------------------------------------------------
# Subtitulos
# ---------------------------------------------------------------------------
def dividir_subtitulos(transcripcion, inicio, fin, palabras_por_linea=3):
    """
    Convierte la transcripcion en frases cortas con tiempos RELATIVOS al clip.
    Usa los tiempos por palabra de Whisper; si no existen (transcripciones viejas),
    reparte el tiempo de cada frase entre sus palabras.
    """
    palabras = []
    for s in transcripcion:
        if s["fin"] <= inicio or s["inicio"] >= fin:
            continue
        if s.get("palabras"):
            palabras += [(a, b, t.strip()) for a, b, t in s["palabras"] if t.strip()]
        else:
            ws = s["texto"].split()
            paso = (s["fin"] - s["inicio"]) / max(len(ws), 1)
            palabras += [(s["inicio"] + i * paso, s["inicio"] + (i + 1) * paso, w)
                         for i, w in enumerate(ws)]
    palabras = [p for p in palabras if inicio <= (p[0] + p[1]) / 2 <= fin]

    grupos, actual = [], []
    for p in palabras:
        if actual and (len(actual) >= palabras_por_linea or p[0] - actual[-1][1] > 0.8):
            grupos.append(actual)
            actual = []
        actual.append(p)
        if re.search(r"[.?!]$", p[2]):     # fin de oracion: cortar aqui
            grupos.append(actual)
            actual = []
    if actual:
        grupos.append(actual)

    subs = []
    for g in grupos:
        a = max(g[0][0] - inicio, 0)
        b = min(g[-1][1] - inicio, fin - inicio)
        subs.append({"i": round(a, 2), "f": round(max(b, a + 0.3), 2),
                     "t": " ".join(w for _, _, w in g)})
    for x, y in zip(subs, subs[1:]):       # cerrar huecos pequenos: menos parpadeo
        if 0 < y["i"] - x["f"] < 0.3:
            x["f"] = y["i"]
    return subs


def _color_ass(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}".upper()


def _tiempo_ass(t):
    t = max(t, 0)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02}:{s:05.2f}"


def escribir_ass(subs, estilo, ancho, alto, ruta: Path):
    e = {**ESTILO_DEFAULT, **(estilo or {})}
    tam = round(e["tamano"] * alto / ALTO_V)
    margen_v = round(alto * (1 - e["altura"]))
    lineas = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {ancho}", f"PlayResY: {alto}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Default,{e['fuente']},{tam},{_color_ass(e['color'])},&H000000FF,"
        f"{_color_ass(e['borde_color'])},&H80000000,{-1 if e['negrita'] else 0},0,0,0,"
        f"100,100,0,0,1,{e['borde']},{e['sombra']},2,60,60,{margen_v},1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for s in subs:
        texto = s["t"].replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", r"\N")
        if e.get("censurar"):
            texto = censurar(texto)
        if e["mayusculas"]:
            texto = texto.upper()
        lineas.append(f"Dialogue: 0,{_tiempo_ass(s['i'])},{_tiempo_ass(s['f'])},Default,,0,0,0,,{texto}")
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Fuentes
# ---------------------------------------------------------------------------
def fuentes_incluidas() -> dict[str, Path]:
    """{'Anton': ruta, ...} de las fuentes que trae la app."""
    resultado = {}
    for f in sorted((carpeta_recursos() / "fuentes").glob("*.[ot]tf")):
        # "LuckiestGuy-Regular.ttf" -> "Luckiest Guy" (el nombre interno de la fuente)
        familia = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", f.stem.split("-")[0])
        resultado[familia] = f
    return resultado


def _fuente_windows(familia: str, negrita: bool) -> Path | None:
    """Busca el archivo de una fuente instalada en Windows (registro)."""
    if os.name != "nt":
        return None
    import winreg
    encontrados = []
    for raiz, sub, base in (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts",
             Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"),
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts",
             Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts")):
        try:
            with winreg.OpenKey(raiz, sub) as k:
                for i in range(winreg.QueryInfoKey(k)[1]):
                    nombre, archivo, _ = winreg.EnumValue(k, i)
                    if nombre.lower().startswith(familia.lower()):
                        ruta = Path(archivo) if Path(archivo).is_absolute() else base / archivo
                        if ruta.exists():
                            encontrados.append((nombre, ruta))
        except OSError:
            continue
    if not encontrados:
        return None
    # preferimos la variante Bold si se pidio negrita, si no la normal
    def orden(item):
        n = item[0].lower()
        es_bold = "bold" in n or "black" in n
        return (es_bold != negrita, "italic" in n, len(n))
    return sorted(encontrados, key=orden)[0][1]


def preparar_fuente(estilo: dict, carpeta: Path) -> str | None:
    """Copia el archivo de la fuente a <carpeta>/_fuentes para que ffmpeg la encuentre
    siempre (ruta relativa = sin problemas de 'C:' en los filtros). Devuelve el nombre
    de la carpeta o None si se usara la busqueda normal del sistema."""
    e = {**ESTILO_DEFAULT, **(estilo or {})}
    archivo = fuentes_incluidas().get(e["fuente"]) or _fuente_windows(e["fuente"], e["negrita"])
    if not archivo:
        return None
    destino = carpeta / "_fuentes"
    destino.mkdir(exist_ok=True)
    if not (destino / archivo.name).exists():
        shutil.copy2(archivo, destino / archivo.name)
    return destino.name


# ---------------------------------------------------------------------------
# Renderizar
# ---------------------------------------------------------------------------
def _filtro_completo(diseno, W, H, ass: Path | None, fuentes: str | None):
    filtro, ancho, alto = construir_filtro(diseno, W, H)
    if ass:
        filtro += f",subtitles={ass.name}" + (f":fontsdir={fuentes}" if fuentes else "")
    return filtro + "[vout]", ancho, alto   # etiqueta para elegir el video con -map


def renderizar_clip(video, inicio, fin, salida: Path, diseno, subs, estilo, dims=None,
                    pista_audio=0):
    """Crea el clip final. Escribe primero a un archivo temporal y luego lo reemplaza,
    asi nunca queda un clip a medias si algo falla."""
    W, H = dims or dimensiones(video)
    carpeta = salida.parent
    _, ancho, alto = construir_filtro(diseno, W, H)
    ass = None
    if subs:
        ass = carpeta / (salida.stem + ".ass")
        escribir_ass(subs, estilo, ancho, alto, ass)
    fuentes = preparar_fuente(estilo, carpeta) if subs else None
    filtro, _, _ = _filtro_completo(diseno, W, H, ass, fuentes)
    temporal = salida.with_name(salida.stem + ".tmp.mp4")
    try:
        ejecutar_ffmpeg(["-ss", f"{inicio:.2f}", "-i", str(video), "-t", f"{fin - inicio:.2f}",
                         "-filter_complex", filtro,
                         # video procesado + la pista de audio COMPLETA (juego + voz) en el clip
                         "-map", "[vout]", "-map", f"0:a:{pista_audio}?",
                         "-c:v", "libx264", "-preset", "veryfast",
                         "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
                         "-movflags", "+faststart", temporal.name], cwd=carpeta)
        os.replace(temporal, salida)
    finally:
        temporal.unlink(missing_ok=True)
        if ass:
            ass.unlink(missing_ok=True)
    miniatura(salida)


def miniatura(clip: Path):
    try:
        ejecutar_ffmpeg(["-ss", "1.5", "-i", clip.name, "-frames:v", "1", "-vf", "scale=270:-2",
                         clip.with_suffix(".jpg").name], cwd=clip.parent)
    except ErrorRender:
        pass


def vista_previa(video, tiempo, salida_jpg: Path, diseno, texto, estilo, dims=None):
    """Un solo fotograma con el diseno y un subtitulo de ejemplo (para el editor)."""
    W, H = dims or dimensiones(video)
    carpeta = salida_jpg.parent
    _, ancho, alto = construir_filtro(diseno, W, H)
    ass = None
    if texto:
        ass = carpeta / "_preview.ass"
        escribir_ass([{"i": 0, "f": 10, "t": texto}], estilo, ancho, alto, ass)
    fuentes = preparar_fuente(estilo, carpeta) if texto else None
    filtro, _, _ = _filtro_completo(diseno, W, H, ass, fuentes)
    try:
        ejecutar_ffmpeg(["-ss", f"{max(tiempo, 0):.2f}", "-i", str(video), "-frames:v", "1",
                         "-filter_complex", filtro, "-map", "[vout]", "-q:v", "3",
                         salida_jpg.name], cwd=carpeta)
    finally:
        if ass:
            ass.unlink(missing_ok=True)


def fotograma(video, tiempo, salida_jpg: Path):
    """Fotograma original sin procesar (para elegir el recuadro de la camara)."""
    ejecutar_ffmpeg(["-ss", f"{max(tiempo, 0):.2f}", "-i", str(video), "-frames:v", "1",
                     "-q:v", "3", str(salida_jpg)])


# ---------------------------------------------------------------------------
# Re-renderizar clips de un proyecto ya creado (lo usa el editor de la app)
# ---------------------------------------------------------------------------
def config_clip(datos: dict, clip: dict):
    """El clip puede tener su propio estilo/diseno; si no, usa el del proyecto."""
    estilo = {**ESTILO_DEFAULT, **datos.get("estilo", {}), **clip.get("estilo", {})}
    diseno = clip.get("diseno") or datos.get("diseno") or {"modo": "completo", "camara": None}
    return estilo, diseno


def rerenderizar(carpeta: Path, datos: dict, indices, progreso=None):
    video = Path(datos.get("video", ""))
    if not video.exists():
        raise ErrorRender(f"No encuentro el video original:\n{video}\n\n"
                          "Si lo borraste o moviste, genera el proyecto de nuevo.")
    dims = (datos["ancho"], datos["alto"]) if datos.get("ancho") else dimensiones(video)
    for n, i in enumerate(indices, 1):
        clip = datos["clips"][i]
        if progreso:
            progreso(n - 1, len(indices), f"Renderizando clip {i + 1}...")
        estilo, diseno = config_clip(datos, clip)
        renderizar_clip(video, clip["inicio_s"], clip["fin_s"], carpeta / clip["archivo"],
                        diseno, clip.get("subtitulos", []), estilo, dims,
                        pista_audio=datos.get("pista_clip", 0))
