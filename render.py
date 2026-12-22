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
    "marca": False,          # mostrar la marca del canal (logo + nombre). Solo si el usuario quiere
    "marca_pos": "arriba",   # "arriba", "medio" (en la union camara/juego) o "libre"
    "marca_x": 0.5,          # solo con "libre": centro de la marca, de 0 a 1
    "marca_y": 0.1,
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
    return Path(__file__).resolve().parent / "recursos"   # viajan junto al codigo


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


def fps_video(video) -> float:
    import cv2
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    cap.release()
    return fps


def duracion_video(video) -> float:
    import cv2
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    cuadros = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    cap.release()
    return cuadros / fps if cuadros else 0.0


def fps_salida(fps_origen: float) -> int:
    """Mismo frame rate que el directo (lo que pide YouTube), redondeado a uno estandar y
    con tope de 60 (el maximo de TikTok)."""
    for estandar in (24, 25, 30, 48, 50, 60):
        if abs(fps_origen - estandar) < 1.5:
            return estandar
    return 60 if fps_origen > 45 else 30


_NVENC = None   # None = sin probar todavia; True/False = resultado de la prueba


def usar_nvenc() -> bool:
    """¿Se puede codificar con la tarjeta NVIDIA (NVENC)? Se prueba UNA vez con un video
    diminuto: si falla (driver viejo, sin NVIDIA...), se usa el codificador normal (x264)."""
    global _NVENC
    if _NVENC is None:
        _NVENC = False
        try:
            import gpu
            if gpu.info_gpu():
                ejecutar_ffmpeg(["-f", "lavfi", "-i", "color=black:s=256x256:d=0.2", "-c:v",
                                 "h264_nvenc", "-f", "null", "-"])
                _NVENC = True
        except Exception:
            _NVENC = False
    return _NVENC


def parametros_exportacion(fps: int, nvenc: bool = False) -> list[str]:
    """
    Configuracion recomendada por YouTube para subir video (y compatible con TikTok):
      - H.264 High Profile, 4:2:0, CABAC, 2 cuadros B, GOP cerrado de la mitad del fps
      - bitrate variable: 8 Mbps a 24-30 fps, 12 Mbps a 48-60 fps (1080p)
      - AAC-LC estereo 48 kHz a 384 kbps
      - moov atom al inicio (Fast Start): empieza a reproducirse antes de bajar todo
    """
    maximo = 12 if fps > 30 else 8
    gop = max(fps // 2, 1)
    if nvenc:   # tarjeta NVIDIA: mismo resultado, varias veces mas rapido
        video = ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "19",
                 "-b:v", "0", "-maxrate", f"{maximo}M", "-bufsize", f"{maximo * 2}M",
                 "-profile:v", "high", "-pix_fmt", "yuv420p", "-g", str(gop), "-bf", "2",
                 "-spatial-aq", "1", "-strict_gop", "1"]
    else:
        video = ["-c:v", "libx264", "-profile:v", "high", "-level:v", "4.2", "-pix_fmt", "yuv420p",
                 "-preset", "medium", "-crf", "18", "-maxrate", f"{maximo}M",
                 "-bufsize", f"{maximo * 2}M", "-g", str(gop), "-bf", "2",
                 "-x264-params", "open-gop=0"]
    return [
        *video,
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-c:a", "aac", "-b:a", "384k", "-ar", "48000", "-ac", "2",
        "-movflags", "+faststart",
    ]


# Volumen parejo con el resto de videos de la plataforma (YouTube/TikTok normalizan a ~-14 LUFS)
NIVELAR = "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000"


def filtro_audio(tiene_voz: bool, pista: int, musica: dict | None, duracion: float) -> str | None:
    """Arma el filtro de audio: voz (pista del clip) + musica opcional, nivelado.
    La musica es la entrada 1 y se repite si es mas corta que el clip."""
    # async=1: si al directo le faltan pedacitos de audio, se rellenan con silencio (no se desfasa)
    voz = f"[0:a:{pista}]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo"
    if not musica:
        return f"{voz},{NIVELAR}[aout]" if tiene_voz else None
    vol = float(musica.get("volumen", 0.18))
    fuera = max(duracion - 1.5, 0)
    mus = (f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol:.3f},"
           f"afade=t=in:st=0:d=1,afade=t=out:st={fuera:.2f}:d=1.5")
    if not tiene_voz:
        return f"{mus},{NIVELAR}[aout]"
    if musica.get("ducking", True):
        # "ducking": la musica baja sola cuando hablas (la voz controla el compresor)
        return (f"{voz},asplit=2[v1][v2];{mus}[m0];"
                f"[m0][v2]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=350[m1];"
                f"[v1][m1]amix=inputs=2:duration=first:normalize=0,{NIVELAR}[aout]")
    return (f"{voz}[v1];{mus}[m1];"
            f"[v1][m1]amix=inputs=2:duration=first:normalize=0,{NIVELAR}[aout]")


def _entradas(video, inicio, duracion, musica, carpeta: Path) -> list[str]:
    args = ["-ss", f"{inicio:.2f}", "-t", f"{duracion:.2f}", "-i", str(video)]
    if musica:
        ruta = Path(musica["archivo"])
        if not ruta.is_absolute():
            ruta = carpeta / ruta
        if not ruta.exists():
            raise ErrorRender(f"No encuentro la música del clip:\n{ruta}")
        args += ["-stream_loop", "-1", "-ss", f"{float(musica.get('inicio', 0)):.2f}",
                 "-i", str(ruta)]
    return args


def _tiene_audio(video) -> bool:
    from motor import pistas_audio
    return bool(pistas_audio(video))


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
# una pausa mas larga que esto empieza otro subtitulo: si no, la palabra de despues de la pausa
# se veria antes de que la digas
PAUSA_SUBTITULO = 0.35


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
        if actual and (len(actual) >= palabras_por_linea or p[0] - actual[-1][1] > PAUSA_SUBTITULO):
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
        if y["i"] - x["f"] < 0.3:          # y si se enciman, el anterior termina donde empieza el otro
            x["f"] = max(y["i"], x["i"])
    return subs


def ajustar_subtitulos(subs, viejo_ini, viejo_fin, nuevo_ini, nuevo_fin,
                       transcripcion=None, palabras_por_linea=3):
    """
    Al recortar un clip, sus subtitulos (tiempos RELATIVOS al inicio) se desplazan.
      - Los que quedan dentro del nuevo rango se conservan (con tus ediciones de texto).
      - Si el clip se ALARGA, la parte nueva toma subtitulos de la transcripcion.
    """
    delta = nuevo_ini - viejo_ini
    dur = nuevo_fin - nuevo_ini
    resultado = []
    for s in subs:
        i, f = s["i"] - delta, s["f"] - delta
        if f <= 0 or i >= dur:
            continue                              # quedo fuera del recorte
        resultado.append({"i": round(max(i, 0), 2), "f": round(min(f, dur), 2), "t": s["t"]})
    if transcripcion:
        viejo_desde, viejo_hasta = viejo_ini - nuevo_ini, viejo_fin - nuevo_ini
        for s in dividir_subtitulos(transcripcion, nuevo_ini, nuevo_fin, palabras_por_linea):
            centro = (s["i"] + s["f"]) / 2
            if not (viejo_desde <= centro <= viejo_hasta):   # solo lo que NO estaba antes
                resultado.append(s)
    return sorted(resultado, key=lambda s: s["i"])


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
# ---------------------------------------------------------------------------
# Marca del canal (logo + nombre arriba del clip)
# ---------------------------------------------------------------------------
def ruta_marca() -> Path:
    """La imagen de la marca la dibuja la app (marca.py) y se reutiliza en todos los clips."""
    from motor import carpeta_datos
    return carpeta_datos() / "marca.png"


def marca_activa(estilo) -> Path | None:
    ruta = ruta_marca()
    return ruta if estilo.get("marca") and ruta.exists() else None


def _y_marca(diseno, W, H, alto, posicion) -> str:
    """Altura de la marca. 'arriba' deja libre la franja donde TikTok/Shorts ponen sus botones.
    'medio' la centra en la union entre la camara y el juego (como muchos clips de streamers)."""
    if posicion == "medio" and alto == ALTO_V:
        cam = diseno.get("camara")
        if diseno.get("modo") == "camara" and cam:
            _, _, cw, ch = cam
            costura = min(max(_par(ANCHO_V * ch / cw), 420), 900)
        else:
            costura = (ALTO_V - _par(ANCHO_V * H / W)) // 2      # borde de arriba del juego
        return f"{costura}-h/2"
    return str(round(alto * 0.065))


def _con_marca(filtro_v: str, entrada: int, diseno, W, H, ancho, alto, estilo) -> str:
    """Pone la imagen de la marca (entrada N de ffmpeg) encima del video ya armado."""
    k = min(ancho, alto) / ANCHO_V                 # la imagen se dibuja para 1080 de ancho
    escala = f"scale=iw*{k:.4f}:-1," if abs(k - 1) > 0.01 else ""
    x, y = "(W-w)/2", _y_marca(diseno, W, H, alto, estilo.get("marca_pos", "arriba"))
    if estilo.get("marca_pos") == "libre":     # donde la arrastraste, sin salirse del cuadro
        x = f"'max(0,min(W-w,W*{float(estilo.get('marca_x', .5)):.4f}-w/2))'"
        y = f"'max(0,min(H-h,H*{float(estilo.get('marca_y', .1)):.4f}-h/2))'"
    base = filtro_v[: -len("[vout]")]
    return (f"{base}[vbase];[{entrada}:v]{escala}format=rgba[marca];"
            f"[vbase][marca]overlay=x={x}:y={y}[vout]")


def _filtro_completo(diseno, W, H, ass: Path | None, fuentes: str | None, fps: int | None = None):
    filtro, ancho, alto = construir_filtro(diseno, W, H)
    if ass:
        filtro += f",subtitles={ass.name}" + (f":fontsdir={fuentes}" if fuentes else "")
    if fps:
        filtro += f",fps={fps}"                 # frame rate constante (lo piden ambas redes)
    return filtro + "[vout]", ancho, alto   # etiqueta para elegir el video con -map


def renderizar_clip(video, inicio, fin, salida: Path, diseno, subs, estilo, dims=None,
                    pista_audio=0, musica: dict | None = None):
    """Crea el clip final con la configuracion optima para YouTube Shorts y TikTok.
    Escribe primero a un archivo temporal y luego lo reemplaza: nunca queda un clip a medias."""
    W, H = dims or dimensiones(video)
    carpeta = salida.parent
    duracion = fin - inicio
    fps = fps_salida(fps_video(video))
    _, ancho, alto = construir_filtro(diseno, W, H)
    ass = None
    if subs:
        ass = carpeta / (salida.stem + ".ass")
        escribir_ass(subs, estilo, ancho, alto, ass)
    fuentes = preparar_fuente(estilo, carpeta) if subs else None
    filtro_v, _, _ = _filtro_completo(diseno, W, H, ass, fuentes, fps)
    marca = marca_activa(estilo)
    entradas = _entradas(video, inicio, duracion, musica, carpeta)
    if marca:
        filtro_v = _con_marca(filtro_v, 2 if musica else 1, diseno, W, H, ancho, alto, estilo)
        entradas += ["-i", str(marca)]
    filtro_a = filtro_audio(_tiene_audio(video), pista_audio, musica, duracion)
    filtro = filtro_v + (";" + filtro_a if filtro_a else "")
    temporal = salida.with_name(salida.stem + ".tmp.mp4")

    def codificar(nvenc):
        ejecutar_ffmpeg([*entradas,
                         "-filter_complex", filtro,
                         "-map", "[vout]", *(["-map", "[aout]"] if filtro_a else []),
                         *parametros_exportacion(fps, nvenc), "-t", f"{duracion:.2f}",
                         temporal.name], cwd=carpeta)
    try:
        try:
            codificar(usar_nvenc())
        except ErrorRender:
            global _NVENC
            if not _NVENC:
                raise
            _NVENC = False          # la GPU fallo a medio camino: repetir con el procesador
            codificar(False)
        os.replace(temporal, salida)
    finally:
        temporal.unlink(missing_ok=True)
        if ass:
            ass.unlink(missing_ok=True)
    miniatura(salida)


def prueba_audio(video, inicio, duracion, salida: Path, pista_audio=0, musica=None):
    """Solo el audio (voz + musica) de unos segundos, para escucharlo en el editor."""
    filtro_a = filtro_audio(_tiene_audio(video), pista_audio, musica, duracion)
    if not filtro_a:
        raise ErrorRender("Este clip no tiene audio.")
    ejecutar_ffmpeg([*_entradas(video, inicio, duracion, musica, salida.parent),
                     "-filter_complex", filtro_a, "-map", "[aout]", "-vn",
                     "-c:a", "aac", "-b:a", "192k", "-t", f"{duracion:.2f}", salida.name],
                    cwd=salida.parent)


def args_clip_editar(video, inicio, fin, salida: Path, diseno, dims, pista_audio=0):
    """Argumentos de ffmpeg para la copia ligera SIN subtitulos que usa el editor.
    Mismo corte (-ss) que el clip final: los tiempos coinciden. Devuelve (args, ancho, alto)."""
    W, H = dims
    filtro, ancho, alto = construir_filtro(diseno, W, H)
    k = min(640 / max(ancho, alto), 1)
    w, h = _par(ancho * k), _par(alto * k)
    if alto == ALTO_V and not (diseno.get("modo") == "camara" and diseno.get("camara")):
        # difuminar a 1080x1920 es lentisimo: aqui se achica primero (se ve casi igual)
        filtro = (f"[0:v]fps=30,scale={w}:-2,split[a][frente];"
                  f"[a]scale={w // 4}:{h // 4}:force_original_aspect_ratio=increase,"
                  f"crop={w // 4}:{h // 4},boxblur=2:2,scale={w}:{h}[fondo];"
                  f"[fondo][frente]overlay=(W-w)/2:(H-h)/2,setsar=1[vout]")
    else:
        filtro = f"{filtro},scale={w}:{h},fps=30[vout]"
    mapa = ["-map", "[vout]"]
    if _tiene_audio(video):
        filtro += f";[0:a:{pista_audio}]aresample=48000:async=1:first_pts=0[aout]"
        mapa += ["-map", "[aout]", "-c:a", "aac", "-b:a", "160k", "-ac", "2"]
    return (["-nostdin", "-y", "-hide_banner", "-loglevel", "error",
             *_entradas(video, inicio, fin - inicio, None, Path(salida).parent),
             "-filter_complex", filtro, *mapa,
             # muchos fotogramas clave (-g 10): saltar a una frase es inmediato
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "26", "-g", "10",
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(salida)], w, h)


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
    marca = marca_activa(estilo)
    extra = []
    if marca:
        filtro = _con_marca(filtro, 1, diseno, W, H, ancho, alto, estilo)
        extra = ["-i", str(marca)]
    try:
        ejecutar_ffmpeg(["-ss", f"{max(tiempo, 0):.2f}", "-i", str(video), *extra, "-frames:v", "1",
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
                        pista_audio=datos.get("pista_clip", 0), musica=clip.get("musica"))


def version_sin_musica(carpeta: Path, datos: dict, indice: int) -> Path:
    """Copia del clip SIN musica (por ejemplo para TikTok, donde conviene usar sus sonidos).
    Se crea solo si hace falta y se reutiliza si el clip no cambio."""
    clip = datos["clips"][indice]
    original = carpeta / clip["archivo"]
    if not clip.get("musica"):
        return original
    destino = original.with_name(original.stem + "_sin_musica.mp4")
    if destino.exists() and destino.stat().st_mtime >= original.stat().st_mtime:
        return destino
    video = Path(datos["video"])
    estilo, diseno = config_clip(datos, clip)
    dims = (datos["ancho"], datos["alto"]) if datos.get("ancho") else None
    renderizar_clip(video, clip["inicio_s"], clip["fin_s"], destino, diseno,
                    clip.get("subtitulos", []), estilo, dims,
                    pista_audio=datos.get("pista_clip", 0), musica=None)
    destino.with_suffix(".jpg").unlink(missing_ok=True)
    return destino
