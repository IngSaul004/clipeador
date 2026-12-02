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

APP_NOMBRE = "Clipeador"
APP_AUTOR = "QuttaDev"
APP_VERSION = "1.0.0"

# ---------------------------------------------------------------------------
# CONFIGURACION: edita estas listas para adaptarlas a tu forma de hablar
# ---------------------------------------------------------------------------
PALABRAS_CLAVE = {
    # emocion / sorpresa
    "no puede ser": 3, "que paso": 2, "qué pasó": 2, "no manches": 3,
    "increible": 2, "increíble": 2, "wow": 2, "mira": 1, "miren": 1,
    "ojo": 1, "cuidado": 2, "noo": 2, "siii": 2, "vamos": 2,
    "lo logre": 3, "lo logré": 3, "lo logramos": 3,
    # risa
    "jaja": 2, "jajaja": 3, "jsjs": 2,
    # momentos tecnicos (servidores / programacion)
    "funciono": 3, "funcionó": 3, "funciona": 2, "ya quedo": 3, "ya quedó": 3,
    "error": 1, "se crasheo": 3, "se crasheó": 3, "truco": 2, "secreto": 2,
    "tutorial": 1, "plugin": 1, "comando": 1, "servidor": 1, "configurar": 1,
    "asi se hace": 3, "así se hace": 3, "paso a paso": 2,
}
RISA_CHAT = re.compile(r"(ja){2,}|(js){2,}|xd+|lol|lmao|kek|😂|🤣", re.IGNORECASE)

PESO_VOZ = 1.0
PESO_AUDIO = 0.6
PESO_CHAT = 1.2

MODELOS_WHISPER = ["tiny", "base", "small", "medium", "large-v3"]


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
    vertical: bool = True
    subtitulos: bool = True
    carpeta_salida: Path = field(default_factory=carpeta_salida_default)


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
        # -nostdin + stdin=DEVNULL: ffmpeg NO debe esperar teclas (si no, en apps con
        # ventana puede quedarse congelado esperando una entrada que nunca llega)
        r = subprocess.run([self.ffmpeg, "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
                            *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", **_sin_ventana())
        if r.returncode != 0:
            raise ErrorClipeador("ffmpeg fallo:\n" + r.stderr[-1500:])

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
        wav = trabajo / "audio.wav"
        if not wav.exists():
            self.avisar(16, "Extrayendo audio...")
            self._ffmpeg(["-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
                          "-c:a", "pcm_s16le", str(wav)])
        with wave.open(str(wav), "rb") as w:
            sr = w.getframerate()
            datos = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        segundos = len(datos) // sr
        if segundos < 5:
            raise ErrorClipeador("El video es demasiado corto o no tiene audio.")
        bloques = datos[: segundos * sr].astype(np.float32).reshape(segundos, sr)
        volumen = 20 * np.log10(np.sqrt((bloques ** 2).mean(axis=1)) + 1e-6)
        self.avisar(20, f"Duracion: {segundos // 60} min {segundos % 60} s")
        return wav, volumen

    # -- PASO 3: transcribir ------------------------------------------------
    def transcribir(self, wav: Path, duracion: int, trabajo: Path):
        cache = trabajo / f"transcripcion_{self.o.modelo}.json"
        if cache.exists():
            self.avisar(75, "Usando transcripcion guardada.")
            return json.loads(cache.read_text(encoding="utf-8"))

        from faster_whisper import WhisperModel
        import ctranslate2

        gpu = ctranslate2.get_cuda_device_count() > 0
        try:
            resultado = self._transcribir_con("cuda" if gpu else "cpu", wav, duracion)
        except Cancelado:
            raise
        except Exception as e:
            if not gpu:
                raise ErrorClipeador(f"Whisper fallo: {e}")
            # Hay tarjeta NVIDIA pero faltan librerias CUDA/cuDNN: seguimos con CPU
            self.avisar(21, "La GPU no esta lista (faltan librerias CUDA). Usando CPU...")
            resultado = self._transcribir_con("cpu", wav, duracion)
        cache.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
        self.avisar(75, f"Transcripcion lista: {len(resultado)} frases.")
        return resultado

    def _transcribir_con(self, dispositivo, wav, duracion):
        from faster_whisper import WhisperModel

        self.avisar(21, f"Cargando IA Whisper '{self.o.modelo}' ({dispositivo.upper()}). "
                        "La primera vez se descarga el modelo, puede tardar...")
        m = WhisperModel(self.o.modelo, device=dispositivo,
                         compute_type="float16" if dispositivo == "cuda" else "int8",
                         download_root=str(carpeta_datos() / "modelos"))
        segmentos, _ = m.transcribe(str(wav), language=self.o.idioma, vad_filter=True)
        resultado, inicio_t = [], time.time()
        for s in segmentos:
            self._revisar()
            resultado.append({"inicio": s.start, "fin": s.end, "texto": s.text.strip()})
            avance = min(s.end / duracion, 1.0)
            transcurrido = time.time() - inicio_t
            resta = transcurrido / avance - transcurrido if avance > 0.02 else 0
            eta = f" - faltan ~{int(resta // 60)} min" if resta > 60 else ""
            self.avisar(22 + avance * 53, f"Transcribiendo {avance * 100:.0f}%{eta}")
        return resultado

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
    def puntaje_por_segundo(cls, transcripcion, volumen, chat):
        n = len(volumen)
        voz = np.zeros(n)
        for s in transcripcion:
            texto = s["texto"].lower()
            puntos = sum(p for k, p in PALABRAS_CLAVE.items() if k in texto)
            if "!" in s["texto"] or "?" in s["texto"]:
                puntos += 0.5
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

    # -- PASO 6: cortar -----------------------------------------------------
    @staticmethod
    def _tiempo_srt(t):
        h, rem = divmod(max(t, 0), 3600)
        m, s = divmod(rem, 60)
        return f"{int(h):02}:{int(m):02}:{int(s):02},{int((s % 1) * 1000):03}"

    def _escribir_srt(self, transcripcion, inicio, fin, ruta):
        n = 0
        with open(ruta, "w", encoding="utf-8") as f:
            for s in transcripcion:
                if s["fin"] <= inicio or s["inicio"] >= fin:
                    continue
                n += 1
                a = max(s["inicio"], inicio) - inicio
                b = min(s["fin"], fin) - inicio
                f.write(f"{n}\n{self._tiempo_srt(a)} --> {self._tiempo_srt(b)}\n{s['texto']}\n\n")
        return n > 0

    def _cortar(self, video, inicio, fin, salida: Path, srt: Path | None):
        filtros = []
        if self.o.vertical:
            filtros.append(
                "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                "crop=1080:1920,boxblur=20:5[fondo];"
                "[0:v]scale=1080:-2[frente];"
                "[fondo][frente]overlay=(W-w)/2:(H-h)/2")
        if srt:
            estilo = ("Fontsize=13,Bold=1,Outline=2,Alignment=2,MarginV=60"
                      if self.o.vertical else "Fontsize=20,Bold=1,Outline=2")
            filtros.append(f"subtitles={srt.name}:force_style='{estilo}'")
        args = ["-ss", f"{inicio:.2f}", "-i", str(video), "-t", f"{fin - inicio:.2f}"]
        if filtros:
            args += ["-filter_complex", ",".join(filtros)]
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                 "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", salida.name]
        self._ffmpeg(args, cwd=salida.parent)

    def _miniatura(self, clip: Path):
        try:
            self._ffmpeg(["-ss", "2", "-i", clip.name, "-frames:v", "1",
                          "-vf", "scale=270:-2", clip.with_suffix(".jpg").name],
                         cwd=clip.parent)
        except ErrorClipeador:
            pass

    # -- TODO JUNTO ---------------------------------------------------------
    def ejecutar(self) -> Path:
        base = Path(self.o.carpeta_salida)
        temp = base / "_descargas"
        # cada fuente tiene su propia carpeta de trabajo (asi se reutiliza la descarga)
        clave = re.sub(r"\W+", "_", self.o.fuente.strip())[-60:]
        trabajo = temp / clave
        trabajo.mkdir(parents=True, exist_ok=True)

        video, chat, titulo = self.descargar(trabajo)
        wav, volumen = self.extraer_audio(video, trabajo)
        transcripcion = self.transcribir(wav, len(volumen), trabajo)

        self._revisar()
        self.avisar(76, "Buscando los mejores momentos...")
        puntaje = self.puntaje_por_segundo(transcripcion, volumen,
                                           self.actividad_chat(chat, len(volumen)))
        momentos = self.elegir_momentos(puntaje, self.o.duracion, self.o.clips)
        if not momentos:
            raise ErrorClipeador("No se encontraron momentos destacados en este video.")

        proyecto = base / f"{time.strftime('%Y-%m-%d_%H%M')} - {_nombre_seguro(titulo)}"
        proyecto.mkdir(parents=True, exist_ok=True)

        reporte = []
        for i, (ini, fin) in enumerate(momentos, 1):
            self.avisar(78 + 22 * (i - 1) / len(momentos), f"Creando clip {i} de {len(momentos)}...")
            ini, fin = self.ajustar_a_frases(ini, fin, transcripcion)
            archivo = proyecto / f"clip_{i:02}_{int(ini // 60):02}m{int(ini % 60):02}s.mp4"
            srt = None
            if self.o.subtitulos:
                srt = proyecto / f"clip_{i:02}.srt"
                if not self._escribir_srt(transcripcion, ini, fin, srt):
                    srt = None
            self._cortar(video, ini, fin, archivo, srt)
            self._miniatura(archivo)
            if srt:
                srt.unlink(missing_ok=True)
            texto = " ".join(s["texto"] for s in transcripcion
                             if s["fin"] > ini and s["inicio"] < fin)
            reporte.append({
                "archivo": archivo.name,
                "inicio_s": round(ini, 1),
                "inicio": f"{int(ini // 3600)}:{int(ini % 3600 // 60):02}:{int(ini % 60):02}",
                "duracion_s": round(fin - ini, 1),
                "puntaje": round(float(puntaje[int(ini):int(fin)].sum()), 1),
                "lo_que_dices": texto[:400],
            })

        (proyecto / "reporte.json").write_text(json.dumps({
            "titulo": titulo, "fuente": self.o.fuente,
            "creado": time.strftime("%Y-%m-%d %H:%M"), "clips": reporte,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        self.avisar(100, f"Listo: {len(reporte)} clips creados.")
        return proyecto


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
