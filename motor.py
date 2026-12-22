"""
MOTOR DEL CLIPEADOR - by QuttaDev

Aqui vive TODA la logica (descargar, transcribir, puntuar, cortar).
No sabe nada de ventanas ni de terminal: recibe opciones, avisa su progreso
con una funcion callback y devuelve el resultado. Asi la misma logica la usan:
    - app.py        (la app de escritorio)
    - clipeador.py  (la version de terminal)
"""

import json
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import render

APP_NOMBRE = "Clipeador"
APP_AUTOR = "QuttaDev"
APP_VERSION = "1.12.0"

# ---------------------------------------------------------------------------
# CONFIGURACION: edita estas listas para adaptarlas a tu forma de hablar
# ---------------------------------------------------------------------------
PALABRAS_CLAVE = {
    # emocion / sorpresa (se escriben SIN acentos: la comparacion los ignora)
    "no puede ser": 3, "que paso": 2, "no manches": 3, "increible": 2, "wow": 2,
    "mira": 1, "miren": 1, "ojo": 1, "cuidado": 2, "noo+": 2, "si+i": 2, "vamos": 2,
    "lo logre": 3, "lo logramos": 3,
    # risa
    "(ja){2,}": 2, "(js){2,}": 2,
    # momentos tecnicos (servidores / programacion)
    "funciono": 3, "funciona": 2, "ya quedo": 3, "error": 1, "se crasheo": 3,
    "truco": 2, "secreto": 2, "tutorial": 1, "plugin": 1, "comando": 1, "servidor": 1,
    "configurar": 1, "asi se hace": 3, "paso a paso": 2,
}

# Groserias: en los directos son de los momentos con mas reaccion, valen mucho.
# Se usan raices con \\w* para atrapar variantes: "chingon", "chingada", "chingadera"...
GROSERIAS = {
    r"no mam[ae]s+": 4, r"a la verga": 4, r"verg\w*": 3,
    r"put[oa]s?": 3, r"put[ií]sim\w*": 3, r"pinch[ei]\w*": 2, r"ching\w*": 3,
    r"cabr[oó]n\w*": 3, r"pendej\w*": 3, r"mierd\w*": 3, r"carajo": 2, r"joder": 2,
    r"hijo de (tu|su) \w+": 4, r"que pedo": 2, r"culer[oa]s?": 3, r"mamad[ao]s?": 2,
    r"valio (madre|verga)": 4, r"madrazo\w*": 3, r"ptm": 3, r"ctm": 3, r"alv": 3,
    r"gue+y|we+y|buey": 0.5,          # "guey" es muletilla: vale poquito
}
PESO_GROSERIAS = 1.0   # sube o baja este numero para darles mas o menos importancia


def sin_acentos(texto: str) -> str:
    """'Qué PASÓ güey' -> 'que paso guey' (para comparar sin importar acentos)."""
    import unicodedata
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _compilar(diccionario, multiplicador=1.0):
    # \b = limite de palabra: "puta" NO coincide dentro de "computadora"
    return [(re.compile(rf"\b(?:{sin_acentos(k)})\b"), p * multiplicador)
            for k, p in diccionario.items()]


PATRONES = _compilar(PALABRAS_CLAVE) + _compilar(GROSERIAS, PESO_GROSERIAS)
PATRONES_GROSERIAS = _compilar(GROSERIAS)


def patron_usuario(texto: str) -> re.Pattern | None:
    """Convierte lo que escribe el usuario en una busqueda segura (sin regex que aprender):
       "no way"        -> la frase exacta (sin importar mayusculas, acentos ni espacios dobles)
       "hostia*"       -> * = cualquier final: hostia, hostias, hostiaaa
       "omg|oh my god" -> | = cualquiera de las dos"""
    partes = []
    for alternativa in texto.split("|"):
        t = sin_acentos(alternativa.strip())
        if not t:
            continue
        t = re.escape(t).replace(r"\*", r"\w*")
        partes.append(re.sub(r"(\\ )+", r"\\s+", t))
    if not partes:
        return None
    # (?<!\w) y (?!\w) en vez de \b: funcionan aunque la frase termine en "!" o un numero
    return re.compile(rf"(?<!\w)(?:{'|'.join(partes)})(?!\w)")


def patrones(extra: dict | None = None, groserias: bool = True) -> list:
    """Palabras incluidas + las del usuario. Peso negativo = RESTA (anuncios, saludos...)."""
    lista = _compilar(PALABRAS_CLAVE) + (_compilar(GROSERIAS, PESO_GROSERIAS) if groserias else [])
    for texto, peso in (extra or {}).items():
        r = patron_usuario(texto)
        if r is not None:
            lista.append((r, float(peso)))
    return lista


def palabras_para_whisper(extra: dict | None, limite=25) -> str:
    """Las palabras propias (nombres, jerga del juego) le ensenan a Whisper como escribirlas."""
    vistas = []
    for texto, peso in (extra or {}).items():
        for alt in texto.split("|"):
            alt = alt.replace("*", "").strip()
            if alt and float(peso) > 0 and alt.lower() not in (v.lower() for v in vistas):
                vistas.append(alt)
    return ", ".join(vistas[:limite])


def puntos_de_texto(texto: str, lista=None) -> float:
    t = sin_acentos(texto)
    puntos = sum(p * len(r.findall(t)) for r, p in (lista or PATRONES))
    if "!" in texto or "?" in texto:
        puntos += 0.5
    return puntos


# Frase de ejemplo para Whisper: le "ensena" como hablas para que escriba las groserias
# y el slang tal cual (sin suavizarlos) y con buena ortografia.
PROMPT_WHISPER = {
    "es": "Directo de videojuegos en español de México. ¡No mames, güey! ¿Qué pedo? "
          "Está bien chingón, pinche juego, ¡a la verga! No manches, jajaja.",
}

# Alucinaciones tipicas de Whisper cuando solo hay musica o ruido de fondo
ALUCINACIONES = re.compile(
    r"subtitulos (realizados|por)|amara\.org|gracias por ver(lo)?( el video)?\.?$|"
    r"^(\.|\s|musica|\[musica\]|♪)+$", re.IGNORECASE)


# Cambia este numero cuando cambie la forma de transcribir: asi no se reutilizan
# transcripciones viejas (con tiempos malos) de directos que ya habias procesado.
VERSION_TRANSCRIPCION = 2

# Rellena con silencio los huecos del audio. Los VOD de Kick/Twitch a veces pierden pedacitos de
# audio; sin esto el WAV queda mas corto que el video y los subtitulos se ADELANTAN cada vez mas.
AUDIO_SINCRONIZADO = "aresample=16000:async=1:first_pts=0"

RISA_CHAT = re.compile(r"(ja){2,}|(js){2,}|xd+|lol|lmao|kek|😂|🤣", re.IGNORECASE)

PESO_VOZ = 1.0
PESO_AUDIO = 0.6
PESO_CHAT = 1.2

MODELOS_WHISPER = ["tiny", "base", "small", "medium", "large-v3-turbo", "large-v3"]


# ---------------------------------------------------------------------------
# Rutas: funcionan igual en desarrollo, en portable y en version instalada
# ---------------------------------------------------------------------------
def carpeta_app() -> Path:
    """Carpeta donde esta el .exe (o este archivo .py en desarrollo)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


def es_portable() -> bool:
    """La version portable trae un archivo 'portable.txt' junto al .exe."""
    return (carpeta_app() / "portable.txt").exists()


def carpeta_datos() -> Path:
    """Donde guardar modelos de IA y ajustes.
    Portable  -> junto al .exe (todo viaja en la USB).
    Instalada -> %LOCALAPPDATA%/QuttaDev/Clipeador (Program Files no deja escribir)."""
    if es_portable():
        d = carpeta_app() / "datos"
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
        d = Path(base) / APP_AUTOR / APP_NOMBRE
    d.mkdir(parents=True, exist_ok=True)
    return d


def carpeta_salida_default() -> Path:
    return Path.home() / "Videos" / "Clipeador"


def ruta_ffmpeg() -> str:
    """Primero el ffmpeg incluido con la app; si no, el del sistema."""
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    candidatos = [carpeta_app() / "ffmpeg" / exe]
    if hasattr(sys, "_MEIPASS"):
        candidatos.append(Path(sys._MEIPASS) / "ffmpeg" / exe)
    for c in candidatos:
        if c.exists():
            return str(c)
    encontrado = shutil.which("ffmpeg")
    if encontrado:
        return encontrado
    raise ErrorClipeador(
        "No se encontro ffmpeg. Instala con:  winget install ffmpeg  "
        "y vuelve a abrir la app.")


# ---------------------------------------------------------------------------
# Tipos de datos
# ---------------------------------------------------------------------------
class ErrorClipeador(Exception):
    """Error con mensaje entendible para el usuario."""


class Cancelado(Exception):
    """El usuario presiono 'Cancelar'."""


@dataclass
class Opciones:
    fuente: str
    clips: int = 5
    duracion: int = 45
    modelo: str = "small"
    idioma: str = "es"
    formato: str = "camara"      # "camara" | "completo" | "horizontal" (ver render.FORMATOS)
    subtitulos: bool = True
    subs_precisos: bool = True   # volver a transcribir SOLO los clips elegidos con un modelo mejor
    usar_gpu: bool = True
    pista_voz: int = 0           # pista de audio para ANALIZAR (OBS: tu micro en otra pista)
    filtrar_ruido: bool = True   # descartar frases dudosas (audio del juego, musica)
    ignorar_musica: bool = True  # no hacer clips donde suena una cancion (intros, outros)
    saltar_inicio_min: int = 0   # ignorar los primeros N minutos ("empezamos pronto")
    saltar_final_min: int = 0    # ignorar los ultimos N minutos (despedida)
    excluir: list = field(default_factory=list)   # [(inicio_s, fin_s)] tramos ya usados
    proyecto: Path | None = None # si se da, los clips nuevos se AGREGAN a este proyecto
    estilo: dict = field(default_factory=dict)
    palabras_extra: dict = field(default_factory=dict)   # {"no way": 3, "suscribete": -3}
    contar_groserias: bool = True
    carpeta_salida: Path = field(default_factory=carpeta_salida_default)


def segmento_confiable(seg) -> bool:
    """
    Whisper da 3 numeros por frase que ayudan a saber si de verdad alguien hablo:
      no_speech_prob    -> probabilidad de que NO haya voz (0 a 1)
      avg_logprob       -> que tan seguro esta del texto (0 = muy seguro, -2 = adivinando)
      compression_ratio -> si el texto se repite mucho ("no no no no no...") sube de 2.4
    El audio del juego (musica, explosiones, voces lejanas) suele dar valores malos.
    """
    if seg.no_speech_prob > 0.6 and seg.avg_logprob < -0.7:
        return False
    if seg.avg_logprob < -1.1 or seg.compression_ratio > 2.4:
        return False
    if ALUCINACIONES.search(sin_acentos(seg.text.strip())):
        return False
    return True


def _solo_palabras(texto: str) -> str:
    return " ".join(re.findall(r"\w+", sin_acentos(texto).lower()))


def es_eco_del_prompt(texto: str, pistas: str) -> bool:
    """En silencio, Whisper a veces "repite" la frase de ejemplo que le dimos. Eso no lo dijiste tu.
    Solo se descarta con 5 palabras o mas: 'no mames guey' si lo puedes decir de verdad."""
    t = _solo_palabras(texto)
    return len(t.split()) >= 5 and f" {t} " in f" {_solo_palabras(pistas)} "


def modelo_para_subtitulos(modelo: str) -> str:
    """Los clips elegidos son pocos minutos: vale la pena usar un modelo grande."""
    return modelo if modelo.startswith("large") else "large-v3-turbo"


def tramos_de_voz(audio: "np.ndarray", sr=16000) -> list:
    """[(inicio_s, fin_s)] donde hay voz, con pausas desde 0.15 s (Silero VAD, viene con Whisper)."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    op = VadOptions(threshold=0.4, min_silence_duration_ms=150, speech_pad_ms=40)
    return [(t["start"] / sr, t["end"] / sr) for t in get_speech_timestamps(audio, op)]


def alinear_a_voz(segmentos: list, voz: list, cerca=0.6) -> list:
    """
    Corrige los tiempos por palabra de Whisper usando los tramos donde DE VERDAD hay voz.
    Whisper suele pegar la primera palabra al silencio anterior (sale adelantada) y alargar la
    ultima (se queda en pantalla). Cada palabra se recorta al tramo de voz con el que mas coincide.
    Si queda cerca de un tramo sin tocarlo, se mueve a el; si esta lejos, no se toca (el detector
    puede no reconocer un grito). El orden de las palabras nunca cambia.
    """
    if not voz:
        return segmentos
    resultado, anterior = [], 0.0
    for s in segmentos:
        palabras = []
        for a, b, texto in s.get("palabras") or []:
            comun, va, vb = max((min(b, y) - max(a, x), x, y) for x, y in voz)
            if comun > 0:
                a, b = max(a, va), min(b, vb)
            elif -comun <= cerca:
                dur = min(b - a, 0.4, vb - va)
                a, b = (va, va + dur) if b <= va else (vb - dur, vb)
            a = max(a, anterior)
            b = max(b, a + 0.08)
            anterior = b
            palabras.append([round(a, 2), round(b, 2), texto])
        s = {**s, "palabras": palabras}
        if palabras:
            s["inicio"], s["fin"] = palabras[0][0], palabras[-1][1]
        resultado.append(s)
    return resultado


def reemplazar_tramo(transcripcion: list, nuevos: list, ini: float, fin: float) -> list:
    """Cambia lo que hay entre ini y fin por 'nuevos', sin perder las palabras de los lados.
    Asi el editor (volver a dividir, recortar) tambien usa la version buena."""
    resultado = list(nuevos)
    for s in transcripcion:
        if s["fin"] <= ini or s["inicio"] >= fin:
            resultado.append(s)
            continue
        palabras = s.get("palabras") or []
        for lado in ([p for p in palabras if (p[0] + p[1]) / 2 < ini],
                     [p for p in palabras if (p[0] + p[1]) / 2 > fin]):
            if lado:
                resultado.append({"inicio": lado[0][0], "fin": lado[-1][1], "palabras": lado,
                                  "texto": " ".join(p[2] for p in lado)})
    return sorted(resultado, key=lambda s: s["inicio"])


def _mmss(seg):
    return f"{int(seg // 60)}:{int(seg % 60):02}"


def _tramos(mascara):
    """[F,T,T,F,T] -> [(1,3), (4,5)]"""
    tramos, inicio = [], None
    for i, v in enumerate(list(mascara) + [False]):
        if v and inicio is None:
            inicio = i
        elif not v and inicio is not None:
            tramos.append((inicio, i))
            inicio = None
    return tramos


def detectar_musica(datos: "np.ndarray", sr: int, min_duracion=15) -> "np.ndarray":
    """
    Devuelve un arreglo booleano por segundo: True = ahi suena MUSICA, no una persona hablando.

    Idea (Low Energy Ratio, Scheirer & Slaney 1997):
      La voz tiene micro-pausas entre silabas y palabras: muchos "pedacitos" de 20 ms
      quedan muy por debajo del volumen promedio. La musica suena continua: casi ninguno.
      Contamos que fraccion de pedacitos esta por debajo de la mitad del promedio.
        voz    -> 30% a 60% de pedacitos bajos
        musica -> menos de 12%
    Solo marcamos tramos largos (>= 15 s): una intro o una cancion, no un ruido suelto.
    """
    marco = sr // 50                                  # pedacitos de 20 ms
    n = len(datos) // marco
    if n < 100:
        return np.zeros(len(datos) // sr, dtype=bool)
    rms = np.sqrt((datos[: n * marco].astype(np.float32).reshape(n, marco) ** 2).mean(axis=1))
    segundos = n // 50
    rms = rms[: segundos * 50].reshape(segundos, 50)
    # ventana de 3 s alrededor de cada segundo (mas estable que 1 s)
    ventana = np.concatenate([np.roll(rms, k, axis=0) for k in (-1, 0, 1)], axis=1)
    promedio = ventana.mean(axis=1, keepdims=True)
    ler = (ventana < 0.5 * promedio).mean(axis=1)
    piso = np.percentile(rms.mean(axis=1), 10) * 3 + 1     # silencio no cuenta como musica
    musica = (ler < 0.12) & (rms.mean(axis=1) > piso)
    # suavizar: mayoria en ventanas de 9 s
    k = 9
    suave = np.convolve(musica.astype(float), np.ones(k) / k, mode="same") > 0.5
    # quedarnos solo con tramos largos
    resultado = np.zeros_like(suave)
    for a, b in _tramos(suave):
        if b - a >= min_duracion:
            resultado[a:b] = True
    return resultado


def pistas_audio(video) -> list[dict]:
    """Lista las pistas de audio del archivo (OBS puede grabar hasta 6)."""
    try:
        import av
        with av.open(str(video)) as c:
            return [{"indice": i, "canales": a.channels,
                     "titulo": (a.metadata or {}).get("title") or (a.metadata or {}).get("handler_name", "")}
                    for i, a in enumerate(c.streams.audio)]
    except Exception:
        return []


def _sin_ventana():
    """En Windows, evita que cada llamada a ffmpeg abra una consola negra."""
    if os.name == "nt":
        return {"creationflags": 0x08000000}  # CREATE_NO_WINDOW
    return {}


def _nombre_seguro(texto, largo=50):
    texto = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", texto).strip()
    texto = re.sub(r"\s+", " ", texto)
    return (texto[:largo].rstrip(" .") or "directo")


# ---------------------------------------------------------------------------
# EL MOTOR
# ---------------------------------------------------------------------------
class Motor:
    """
    Uso:
        motor = Motor(opciones, progreso=mi_funcion)
        carpeta = motor.ejecutar()

    progreso(porcentaje: float, mensaje: str) se llama cada vez que avanza.
    motor.cancelar() detiene el proceso en el siguiente punto seguro.
    """

    def __init__(self, opciones: Opciones, progreso=None):
        self.o = opciones
        self._progreso = progreso or (lambda p, m: print(f"[{p:5.1f}%] {m}"))
        self._cancelar = threading.Event()
        self.ffmpeg = ruta_ffmpeg()

    # -- utilidades ---------------------------------------------------------
    def cancelar(self):
        self._cancelar.set()

    def _revisar(self):
        if self._cancelar.is_set():
            raise Cancelado()

    def avisar(self, pct, msg):
        self._progreso(max(0.0, min(100.0, pct)), msg)

    def _ffmpeg(self, args, cwd=None):
        self._revisar()
        try:
            render.ejecutar_ffmpeg(args, cwd=cwd)
        except render.ErrorRender as e:
            raise ErrorClipeador(str(e))

    # -- PASO 1: descargar ----------------------------------------------------
    def descargar(self, trabajo: Path):
        local = Path(self.o.fuente.strip().strip('"'))
        if local.is_file():
            self.avisar(15, f"Usando archivo local: {local.name}")
            return local.resolve(), None, local.stem

        existente = next(trabajo.glob("directo.mp4"), None)
        if existente:
            self.avisar(15, "Video ya descargado antes, se reutiliza.")
            titulo = (trabajo / "titulo.txt").read_text(encoding="utf-8") \
                if (trabajo / "titulo.txt").exists() else "directo"
            return existente, next(trabajo.glob("*.live_chat.json"), None), titulo

        import yt_dlp

        def gancho(d):
            self._revisar()
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                if total:
                    pct = d.get("downloaded_bytes", 0) / total
                    self.avisar(1 + pct * 14, f"Descargando... {pct * 100:.0f}%")

        opciones = {
            "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]/b",
            "merge_output_format": "mp4",
            "outtmpl": str(trabajo / "directo.%(ext)s"),
            "writesubtitles": True,
            "subtitleslangs": ["live_chat"],
            "ffmpeg_location": self.ffmpeg,
            "progress_hooks": [gancho],
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
        }
        self.avisar(1, "Conectando con la plataforma...")
        try:
            with yt_dlp.YoutubeDL(opciones) as ydl:
                info = ydl.extract_info(self.o.fuente, download=True)
        except yt_dlp.utils.DownloadError as e:
            if self._cancelar.is_set():
                raise Cancelado()
            raise ErrorClipeador(
                f"No se pudo descargar el video.\n\n{e}\n\n"
                "Prueba:\n"
                "1) Revisa que el link sea de un VOD/directo terminado.\n"
                "2) Si es Kick y dice 403, espera unos minutos y reintenta.\n"
                "3) Usa tu grabacion de OBS con el boton 'Abrir archivo'.")
        titulo = info.get("title") or "directo"
        (trabajo / "titulo.txt").write_text(titulo, encoding="utf-8")
        video = next(trabajo.glob("directo.mp4"), None) or next(trabajo.glob("directo.*"))
        chat = next(trabajo.glob("*.live_chat.json"), None)
        self.avisar(15, "Descarga lista" + (" (con chat)." if chat else "."))
        return video, chat, titulo

    # -- PASO 2: audio ------------------------------------------------------
    def extraer_audio(self, video: Path, trabajo: Path):
        pistas = pistas_audio(video)
        p = self.o.pista_voz
        if pistas and p >= len(pistas):
            self.avisar(16, f"El video no tiene pista {p + 1}; se usa la pista 1.")
            p = self.o.pista_voz = 0
        wav = trabajo / f"audio_p{p}_v{VERSION_TRANSCRIPCION}.wav"
        if not wav.exists():
            self.avisar(16, f"Extrayendo audio (pista {p + 1} de {max(len(pistas), 1)})...")
            self._ffmpeg(["-i", str(video), "-map", f"0:a:{p}", "-vn", "-ac", "1",
                          "-af", AUDIO_SINCRONIZADO, "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])
            (trabajo / f"audio_p{p}.wav").unlink(missing_ok=True)   # el de versiones viejas
        with wave.open(str(wav), "rb") as w:
            sr = w.getframerate()
            datos = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        segundos = len(datos) // sr
        if segundos < 5:
            raise ErrorClipeador("El video es demasiado corto o no tiene audio.")
        bloques = datos[: segundos * sr].astype(np.float32).reshape(segundos, sr)
        volumen = 20 * np.log10(np.sqrt((bloques ** 2).mean(axis=1)) + 1e-6)

        self.musica = np.zeros(segundos, dtype=bool)
        # con la pista del micro (OBS) no hace falta: ahi no hay musica
        if self.o.ignorar_musica and self.o.pista_voz == 0:
            m = detectar_musica(datos, sr)[:segundos]
            self.musica[: len(m)] = m
            if self.musica.mean() > 0.6:
                self.avisar(20, "El detector de música marcó más del 60% del video; parece un "
                                "error (¿juego con música fuerte?), así que se desactiva.")
                self.musica[:] = False
            elif self.musica.any():
                self.avisar(20, "Música detectada (se ignora): " + ", ".join(
                    f"{_mmss(a)}–{_mmss(b)}" for a, b in _tramos(self.musica)))
        self.avisar(20, f"Duracion: {segundos // 60} min {segundos % 60} s")
        return wav, volumen

    # -- PASO 3: transcribir ------------------------------------------------
    def _ruta_transcripcion(self, trabajo: Path) -> Path:
        return trabajo / (f"transcripcion_{self.o.modelo}_p{self.o.pista_voz}"
                          f"_v{VERSION_TRANSCRIPCION}.json")

    def _con_gpu_o_cpu(self, tarea):
        """Ejecuta tarea(dispositivo) en la GPU si se puede; si la GPU falla, repite en CPU."""
        import gpu as gpu_nvidia
        gpu_nvidia.configurar()      # antes de importar ctranslate2: que encuentre las DLL de CUDA
        import ctranslate2

        usar_gpu = self.o.usar_gpu and ctranslate2.get_cuda_device_count() > 0
        if usar_gpu and os.name == "nt" and not gpu_nvidia.instalada():
            self.avisar(21, "Tienes tarjeta NVIDIA pero la GPU no está activada. "
                            "Usa el botón '⚡ Activar GPU' para transcribir mucho más rápido. "
                            "Por ahora se usa CPU...")
            usar_gpu = False
        if usar_gpu:
            try:
                return tarea("cuda")
            except Cancelado:
                raise
            except Exception as e:
                # la GPU fallo (driver viejo, DLL danada...): seguimos con CPU y mostramos el motivo
                self.avisar(21, f"La GPU falló ({type(e).__name__}: {str(e)[:200]}). Usando CPU...")
        return tarea("cpu")

    def transcribir(self, wav: Path, duracion: int, trabajo: Path):
        cache = self._ruta_transcripcion(trabajo)
        if cache.exists():
            self.avisar(75, "Usando transcripcion guardada.")
            return json.loads(cache.read_text(encoding="utf-8"))

        try:
            resultado = self._con_gpu_o_cpu(lambda d: self._transcribir_con(d, wav, duracion))
        except Cancelado:
            raise
        except Exception as e:
            raise ErrorClipeador(f"Whisper fallo: {e}")
        cache.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
        self.avisar(75, f"Transcripcion lista: {len(resultado)} frases.")
        return resultado

    def _pistas_whisper(self) -> str:
        """Tus palabras clave + una frase de ejemplo de como hablas."""
        return " ".join(x for x in (palabras_para_whisper(self.o.palabras_extra),
                                    PROMPT_WHISPER.get(self.o.idioma, "")) if x)

    def _cargar_whisper(self, modelo: str, dispositivo: str):
        from faster_whisper import WhisperModel
        return WhisperModel(modelo, device=dispositivo,
                            compute_type="float16" if dispositivo == "cuda" else "int8",
                            download_root=str(carpeta_datos() / "modelos"))

    def _frase(self, s, desfase=0.0) -> dict | None:
        """Segmento de Whisper -> diccionario. None si parece ruido o un invento de la IA."""
        if self.o.filtrar_ruido and not segmento_confiable(s):
            return None
        if es_eco_del_prompt(s.text, self._pistas_whisper()):
            return None
        return {"inicio": round(s.start + desfase, 2), "fin": round(s.end + desfase, 2),
                "texto": s.text.strip(),
                "palabras": [[round(w.start + desfase, 2), round(w.end + desfase, 2),
                              w.word.strip()] for w in (s.words or [])]}

    def _transcribir_con(self, dispositivo, wav, duracion):
        self.avisar(21, f"Cargando IA Whisper '{self.o.modelo}' ({dispositivo.upper()}). "
                        "La primera vez se descarga el modelo, puede tardar...")
        m = self._cargar_whisper(self.o.modelo, dispositivo)
        segmentos, _ = m.transcribe(
            str(wav), language=self.o.idioma,
            word_timestamps=True,
            # hotwords y NO initial_prompt: con condition_on_previous_text=False, faster-whisper
            # olvida initial_prompt despues de los primeros 30 s. hotwords va en TODO el directo.
            hotwords=self._pistas_whisper() or None,
            condition_on_previous_text=False,              # evita que el ruido genere "bucles" de texto
            vad_filter=True,
            vad_parameters={"threshold": 0.55, "min_silence_duration_ms": 400, "speech_pad_ms": 250},
        )
        resultado, inicio_t, descartadas = [], time.time(), 0
        for s in segmentos:
            self._revisar()
            frase = self._frase(s)
            if frase is None:
                descartadas += 1
                continue
            resultado.append(frase)
            avance = min(s.end / duracion, 1.0)
            transcurrido = time.time() - inicio_t
            resta = transcurrido / avance - transcurrido if avance > 0.02 else 0
            eta = f" - faltan ~{int(resta // 60)} min" if resta > 60 else ""
            self.avisar(22 + avance * 53, f"Transcribiendo {avance * 100:.0f}%{eta}")
        if descartadas:
            self.avisar(75, f"Se descartaron {descartadas} frases dudosas (audio del juego, "
                            "música o ruido).")
        return resultado

    # -- PASO 3b: subtitulos precisos (solo los clips elegidos) -----------------
    def _audio_del_clip(self, video: Path, ini: float, fin: float, trabajo: Path) -> "np.ndarray":
        """Audio del clip cortado con el MISMO -ss que usa el render: asi coincide con la imagen."""
        wav = trabajo / "_clip.wav"
        self._ffmpeg(["-ss", f"{ini:.2f}", "-t", f"{fin - ini:.2f}", "-i", str(video),
                      "-map", f"0:a:{self.o.pista_voz}", "-vn", "-ac", "1",
                      "-af", AUDIO_SINCRONIZADO, "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])
        try:
            with wave.open(str(wav), "rb") as w:
                datos = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        finally:
            wav.unlink(missing_ok=True)
        return datos.astype(np.float32) / 32768

    def _precisar_con(self, dispositivo, video, rangos, transcripcion, trabajo):
        nombre = modelo_para_subtitulos(self.o.modelo)
        self.avisar(77, f"Subtítulos precisos: cargando '{nombre}' ({dispositivo.upper()}). "
                        "La primera vez se descarga (~1.6 GB)...")
        m = self._cargar_whisper(nombre, dispositivo)
        for k, (ini, fin) in enumerate(rangos, 1):
            self._revisar()
            self.avisar(77, f"Subtítulos precisos: clip {k} de {len(rangos)}...")
            desde = max(ini - 1.0, 0)          # 1 s de contexto: no cortar la primera palabra
            audio = self._audio_del_clip(video, desde, fin + 1.0, trabajo)
            segmentos, _ = m.transcribe(
                audio, language=self.o.idioma, word_timestamps=True,
                hotwords=self._pistas_whisper() or None, condition_on_previous_text=False,
                vad_filter=False,              # sin recortar silencios: el reloj es el del clip
                hallucination_silence_threshold=2.0)
            frases = []
            for s in segmentos:
                self._revisar()
                frase = self._frase(s, desde)
                if frase:
                    frases.append(frase)
            if not frases:                     # nada confiable: se queda la primera version
                continue
            voz = [(a + desde, b + desde) for a, b in tramos_de_voz(audio)]
            frases = alinear_a_voz(frases, voz)
            # solo lo que cae DENTRO del clip (el segundo extra era contexto)
            for f in frases:
                f["palabras"] = [p for p in f["palabras"] if ini <= (p[0] + p[1]) / 2 <= fin]
            frases = [{**f, "inicio": f["palabras"][0][0], "fin": f["palabras"][-1][1],
                       "texto": " ".join(p[2] for p in f["palabras"])}
                      for f in frases if f["palabras"]]
            transcripcion = reemplazar_tramo(transcripcion, frases, ini, fin)
        return transcripcion

    def precisar_subtitulos(self, video, rangos, transcripcion, trabajo):
        """Segunda pasada. Si algo falla (sin internet, poca memoria), los clips salen igual."""
        try:
            nueva = self._con_gpu_o_cpu(
                lambda d: self._precisar_con(d, video, rangos, transcripcion, trabajo))
        except Cancelado:
            raise
        except Exception as e:
            self.avisar(77, f"No se pudieron mejorar los subtítulos ({type(e).__name__}: "
                            f"{str(e)[:200]}). Se usa la transcripción normal.")
            return transcripcion
        self._ruta_transcripcion(trabajo).write_text(
            json.dumps(nueva, ensure_ascii=False, indent=1), encoding="utf-8")
        return nueva

    # -- PASO 4: chat -------------------------------------------------------
    @staticmethod
    def actividad_chat(ruta_chat, duracion):
        conteo = np.zeros(duracion + 1)
        if not ruta_chat:
            return conteo
        with open(ruta_chat, encoding="utf-8") as f:
            for linea in f:
                try:
                    accion = json.loads(linea)["replayChatItemAction"]
                    t = int(accion["videoOffsetTimeMsec"]) / 1000
                    texto = json.dumps(accion["actions"], ensure_ascii=False)
                except (KeyError, ValueError):
                    continue
                if 0 <= int(t) <= duracion:
                    conteo[int(t)] += 2 if RISA_CHAT.search(texto) else 1
        return conteo

    # -- PASO 5: puntaje ----------------------------------------------------
    @staticmethod
    def normalizar(x):
        if x.std() < 1e-9:
            return np.zeros_like(x)
        return np.clip((x - x.mean()) / x.std(), 0, None)

    @classmethod
    def puntaje_por_segundo(cls, transcripcion, volumen, chat, lista=None):
        n = len(volumen)
        voz = np.zeros(n)
        for s in transcripcion:
            puntos = puntos_de_texto(s["texto"], lista)
            a, b = int(s["inicio"]), min(int(math.ceil(s["fin"])), n)
            if puntos and b > a:
                voz[a:b] += puntos
        total = PESO_VOZ * cls.normalizar(voz) + PESO_AUDIO * cls.normalizar(volumen)
        if chat.any():
            chat = chat[:n] if len(chat) >= n else np.pad(chat, (0, n - len(chat)))
            total += PESO_CHAT * cls.normalizar(np.roll(chat, -5))  # el chat va ~5 s atrasado
        return total

    @staticmethod
    def elegir_momentos(puntaje, duracion_clip, cantidad):
        n = len(puntaje)
        if n <= duracion_clip:
            return [(0, n)]
        acumulado = np.concatenate([[0], np.cumsum(puntaje)])
        ventanas = acumulado[duracion_clip:] - acumulado[:-duracion_clip]
        elegidos = []
        for inicio in np.argsort(ventanas)[::-1]:
            if ventanas[inicio] <= 0:
                break
            fin = inicio + duracion_clip
            if all(fin <= a or inicio >= b for a, b in elegidos):
                elegidos.append((int(inicio), int(fin)))
            if len(elegidos) >= cantidad:
                break
        return sorted(elegidos)

    @staticmethod
    def ajustar_a_frases(inicio, fin, transcripcion, margen=4):
        for s in transcripcion:
            if s["inicio"] <= inicio < s["fin"] and inicio - s["inicio"] <= margen:
                inicio = s["inicio"]
            if s["inicio"] < fin <= s["fin"] and s["fin"] - fin <= margen:
                fin = s["fin"]
        return max(0, inicio - 0.3), fin + 0.3

    # -- TODO JUNTO ---------------------------------------------------------
    def ejecutar(self) -> Path:
        base = Path(self.o.carpeta_salida)
        # cada fuente tiene su propia carpeta de trabajo (asi se reutiliza la descarga)
        clave = re.sub(r"\W+", "_", self.o.fuente.strip())[-60:]
        trabajo = base / "_descargas" / clave
        trabajo.mkdir(parents=True, exist_ok=True)

        video, chat, titulo = self.descargar(trabajo)
        wav, volumen = self.extraer_audio(video, trabajo)
        transcripcion = self.transcribir(wav, len(volumen), trabajo)

        self._revisar()
        self.avisar(76, "Buscando los mejores momentos...")
        puntaje = self.puntaje_por_segundo(transcripcion, volumen,
                                           self.actividad_chat(chat, len(volumen)),
                                           patrones(self.o.palabras_extra, self.o.contar_groserias))
        puntaje_real = puntaje.copy()   # para el reporte (sin las zonas prohibidas)
        # zonas prohibidas: musica, inicio y final -> puntaje muy negativo (nunca se eligen)
        prohibido = np.zeros(len(puntaje), dtype=bool)
        prohibido[: len(self.musica)] |= self.musica[: len(puntaje)]
        prohibido[: self.o.saltar_inicio_min * 60] = True
        if self.o.saltar_final_min:
            prohibido[-self.o.saltar_final_min * 60:] = True
        # tramos que ya se usaron en clips anteriores (con 3 s de margen: que no se "toquen")
        for a, b in self.o.excluir:
            prohibido[max(int(a) - 3, 0): int(math.ceil(b)) + 3] = True
        if self.o.excluir:
            self.avisar(76, f"Evitando {len(self.o.excluir)} momentos que ya usaste...")
        if prohibido.all():
            raise ErrorClipeador("Con las zonas ignoradas (música, inicio, final y clips ya "
                                 "hechos) no queda nada del video para buscar clips.")
        puntaje[prohibido] = -abs(puntaje).max() - 1
        momentos = self.elegir_momentos(puntaje, self.o.duracion, self.o.clips)
        # frases dentro de zonas prohibidas (letra de canciones, intro) no van a subtitulos ni texto
        ultimo = len(prohibido) - 1

        def sin_prohibidas(trans):
            return [t for t in trans
                    if not prohibido[min(int((t["inicio"] + t["fin"]) / 2), ultimo)]]
        if not momentos:
            if self.o.excluir:
                raise ErrorClipeador(
                    f"Ya no quedan más momentos destacados en este directo (ya usaste "
                    f"{len(self.o.excluir)}).\n\nPrueba con clips más cortos o desactiva "
                    "'Música' en 'Qué ignorar'.")
            raise ErrorClipeador("No se encontraron momentos destacados en este video.")

        # --- proyecto existente: se respetan su diseno (camara) y su estilo ---
        previo = {}
        if self.o.proyecto and (Path(self.o.proyecto) / "reporte.json").exists():
            previo = json.loads((Path(self.o.proyecto) / "reporte.json").read_text(encoding="utf-8"))

        # --- diseno: buscar la webcam si se pidio ---
        dims = render.dimensiones(video)
        diseno = previo.get("diseno") or {"modo": self.o.formato, "camara": None}
        if not previo and self.o.formato == "camara":
            self.avisar(77, "Buscando tu webcam en el video...")
            diseno["camara"] = render.detectar_camara(video, len(volumen))
            if diseno["camara"]:
                self.avisar(77, f"Webcam encontrada en {diseno['camara']} (x, y, ancho, alto).")
            else:
                self.avisar(77, "No se encontro webcam: se usa juego completo. "
                                "Puedes marcarla a mano en 'Editar clip'.")
        estilo = {**render.ESTILO_DEFAULT, **(previo.get("estilo") or self.o.estilo or {})}

        if previo:
            proyecto = Path(self.o.proyecto)
        else:
            proyecto = base / f"{time.strftime('%Y-%m-%d_%H%M')} - {_nombre_seguro(titulo)}"
        proyecto.mkdir(parents=True, exist_ok=True)

        # los clips anteriores que aun existen se conservan; la numeracion sigue despues
        anteriores = [c for c in previo.get("clips", []) if (proyecto / c["archivo"]).exists()]
        numeros = [int(m.group(1)) for c in anteriores
                   if (m := re.match(r"clip_(\d+)", c["archivo"]))]
        siguiente = max(numeros, default=0) + 1

        rangos = []
        for ini, fin in momentos:
            ini, fin = self.ajustar_a_frases(ini, fin, transcripcion)
            # el ajuste a frases no debe "meterse" otra vez a una zona prohibida (musica, intro)
            while ini < fin - 5 and prohibido[min(int(ini), len(prohibido) - 1)]:
                ini = float(int(ini) + 1)
            while fin > ini + 5 and prohibido[min(int(fin) - 1, len(prohibido) - 1)]:
                fin = float(int(fin) - 1)
            rangos.append((round(ini, 2), round(fin, 2)))   # ffmpeg corta con 2 decimales
        if self.o.subtitulos and self.o.subs_precisos:
            transcripcion = self.precisar_subtitulos(video, rangos, transcripcion, trabajo)
        trans_clips = sin_prohibidas(transcripcion)

        clips = []
        for k, (ini, fin) in enumerate(rangos):
            i = siguiente + k
            self._revisar()
            self.avisar(78 + 22 * k / len(momentos), f"Creando clip {k + 1} de {len(momentos)}...")
            archivo = proyecto / f"clip_{i:02}_{int(ini // 60):02}m{int(ini % 60):02}s.mp4"
            subs = (render.dividir_subtitulos(trans_clips, ini, fin, estilo["palabras"])
                    if self.o.subtitulos else [])
            try:
                render.renderizar_clip(video, ini, fin, archivo, diseno, subs, estilo, dims, pista_audio=0)
            except render.ErrorRender as e:
                raise ErrorClipeador(str(e))
            clips.append({
                "archivo": archivo.name,
                "inicio_s": round(ini, 2),
                "fin_s": round(fin, 2),
                "inicio": f"{int(ini // 3600)}:{int(ini % 3600 // 60):02}:{int(ini % 60):02}",
                "duracion_s": round(fin - ini, 1),
                "puntaje": round(float(puntaje_real[int(ini):int(fin)].sum()), 1),
                "lo_que_dices": " ".join(s["texto"] for s in trans_clips
                                         if s["fin"] > ini and s["inicio"] < fin)[:400],
                "subtitulos": subs,
            })

        # "usados": TODOS los tramos que alguna vez fueron clip (aunque los borres despues),
        # para que "Generar mas" / "Volver a generar" nunca los repitan
        usados = previo.get("usados") or [[c["inicio_s"], c["fin_s"]] for c in previo.get("clips", [])]
        usados = usados + [[c["inicio_s"], c["fin_s"]] for c in clips]

        guardar_proyecto(proyecto, {
            "version": 2, "titulo": titulo, "fuente": self.o.fuente,
            "creado": previo.get("creado") or time.strftime("%Y-%m-%d %H:%M"),
            "video": str(Path(video).resolve()),
            "transcripcion": str(self._ruta_transcripcion(trabajo)),
            "ancho": dims[0], "alto": dims[1],
            "diseno": diseno, "estilo": estilo, "clips": anteriores + clips,
            "pista_voz": self.o.pista_voz, "pista_clip": 0, "usados": usados,
            "modelo": self.o.modelo, "idioma": self.o.idioma,
        })
        self.avisar(100, f"Listo: {len(clips)} clip{'' if len(clips) == 1 else 's'} "
                         f"creado{'' if len(clips) == 1 else 's'}.")
        return proyecto


def tramos_usados(datos: dict) -> list:
    """Tramos ya usados de un proyecto (los de versiones viejas se sacan de sus clips)."""
    return datos.get("usados") or [[c["inicio_s"], c["fin_s"]] for c in datos.get("clips", [])
                                   if "inicio_s" in c and "fin_s" in c]


def guardar_proyecto(carpeta: Path, datos: dict):
    (carpeta / "reporte.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2),
                                          encoding="utf-8")


def leer_proyecto(carpeta: Path) -> dict:
    """Lee el reporte de un proyecto (para la galeria de la app)."""
    r = carpeta / "reporte.json"
    if not r.exists():
        return {}
    datos = json.loads(r.read_text(encoding="utf-8"))
    if isinstance(datos, list):  # formato de la version 0 (solo lista de clips)
        datos = {"titulo": carpeta.name, "clips": datos}
    datos["clips"] = [c for c in datos.get("clips", []) if (carpeta / c["archivo"]).exists()]
    return datos


def listar_proyectos(base: Path) -> list[Path]:
    if not base.exists():
        return []
    return sorted((p for p in base.iterdir()
                   if p.is_dir() and (p / "reporte.json").exists()), reverse=True)
