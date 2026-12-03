"""
GPU NVIDIA - by QuttaDev

Whisper (CTranslate2) puede usar tu tarjeta NVIDIA, pero necesita dos librerias
de NVIDIA que NO vienen con Windows ni con el driver:
    - cuBLAS 12  (matematicas de matrices en la GPU)
    - cuDNN 9    (operaciones de redes neuronales en la GPU)

No las metemos dentro de la app porque pesan ~1.3 GB y la mayoria de usuarios
no tiene NVIDIA. En su lugar, el boton "Activar GPU" descarga los paquetes
OFICIALES de NVIDIA desde PyPI, verifica su huella SHA-256 (para saber que
llegaron completos y sin alterar), extrae solo los .dll y los guarda en la
carpeta de datos de la app.
"""

import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

import motor

# (paquete, version, url, sha256, bytes) -- versiones FIJAS: siempre se instala lo mismo
PAQUETES = [
    ("nvidia-cuda-runtime-cu12", "12.9.79",
     "https://files.pythonhosted.org/packages/59/df/e7c3a360be4f7b93cee39271b792669baeb3846c58a4df6dfcf187a7ffab/nvidia_cuda_runtime_cu12-12.9.79-py3-none-win_amd64.whl",
     "8e018af8fa02363876860388bd10ccb89eb9ab8fb0aa749aaf58430a9f7c4891", 3591604),
    ("nvidia-cuda-nvrtc-cu12", "12.9.86",
     "https://files.pythonhosted.org/packages/52/de/823919be3b9d0ccbf1f784035423c5f18f4267fb0123558d58b813c6ec86/nvidia_cuda_nvrtc_cu12-12.9.86-py3-none-win_amd64.whl",
     "72972ebdcf504d69462d3bcd67e7b81edd25d0fb85a2c46d3ea3517666636349", 76408187),
    ("nvidia-cublas-cu12", "12.9.1.4",
     "https://files.pythonhosted.org/packages/45/a1/a17fade6567c57452cfc8f967a40d1035bb9301db52f27808167fbb2be2f/nvidia_cublas_cu12-12.9.1.4-py3-none-win_amd64.whl",
     "1e5fee10662e6e52bd71dec533fbbd4971bb70a5f24f3bc3793e5c2e9dc640bf", 553153899),
    ("nvidia-cudnn-cu12", "9.10.2.21",
     "https://files.pythonhosted.org/packages/3d/90/0bd6e586701b3a890fd38aa71c387dab4883d619d6e5ad912ccbd05bfd67/nvidia_cudnn_cu12-9.10.2.21-py3-none-win_amd64.whl",
     "c6288de7d63e6cf62988f0923f96dc339cea362decb1bf5b3141883392a7d65e", 692992268),
]
TAMANO_TOTAL = sum(p[4] for p in PAQUETES)

# en este orden se precargan (cada una depende de las anteriores)
DLLS_CLAVE = ["cudart64_12.dll", "cublasLt64_12.dll", "cublas64_12.dll", "cudnn64_9.dll"]

DRIVER_MINIMO = 570      # RTX 50 (Blackwell) necesita driver R570 o mas nuevo


class Cancelado(Exception):
    pass


def carpeta_cuda() -> Path:
    return motor.carpeta_datos() / "cuda"


def instalada() -> bool:
    return all((carpeta_cuda() / d).exists() for d in DLLS_CLAVE)


def info_gpu() -> dict | None:
    """Nombre y driver de la tarjeta, usando nvidia-smi (viene con el driver de NVIDIA)."""
    exe = shutil.which("nvidia-smi")
    if not exe and os.name == "nt":
        candidato = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "nvidia-smi.exe"
        exe = str(candidato) if candidato.exists() else None
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "--query-gpu=name,driver_version", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=8,
                           creationflags=0x08000000 if os.name == "nt" else 0)
        nombre, driver = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")[:2]]
        return {"nombre": nombre, "driver": driver}
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        return None


def problema_driver(info: dict) -> str | None:
    try:
        mayor = int(info["driver"].split(".")[0])
    except (ValueError, KeyError):
        return None
    if mayor < DRIVER_MINIMO:
        return (f"Tu driver de NVIDIA ({info['driver']}) es viejo para CUDA 12.9. "
                f"Actualízalo a la versión {DRIVER_MINIMO} o más nueva desde la app NVIDIA "
                "o nvidia.com/drivers.")
    return None


_configurada = False


def configurar():
    """Hace que Windows encuentre las DLL de CUDA. Llamar ANTES de usar la GPU."""
    global _configurada
    if _configurada or os.name != "nt" or not instalada():
        return
    carpeta = str(carpeta_cuda())
    os.add_dll_directory(carpeta)                                   # para Python 3.8+
    os.environ["PATH"] = carpeta + os.pathsep + os.environ.get("PATH", "")  # para LoadLibrary
    # precargar en orden: asi, cuando CTranslate2 las pida por nombre, ya estan en memoria
    for dll in DLLS_CLAVE:
        try:
            ctypes.WinDLL(str(carpeta_cuda() / dll))
        except OSError:
            pass
    _configurada = True


def instalar(progreso=None, cancelar=None):
    """
    Descarga y extrae las DLL. progreso(mb_hechos, mb_total, mensaje).
    cancelar: threading.Event opcional.
    """
    destino = carpeta_cuda()
    temporal = destino.parent / "cuda_descarga"
    temporal.mkdir(parents=True, exist_ok=True)
    libre = shutil.disk_usage(temporal).free
    if libre < 4 * 1024 ** 3:
        raise RuntimeError(f"Necesitas al menos 4 GB libres en el disco (tienes "
                           f"{libre / 1024 ** 3:.1f} GB).")

    total_mb = TAMANO_TOTAL // 1048576
    hecho = 0
    nueva = destino.parent / "cuda_nueva"
    shutil.rmtree(nueva, ignore_errors=True)
    nueva.mkdir()

    for paquete, version, url, sha, tamano in PAQUETES:
        archivo = temporal / url.rsplit("/", 1)[1]
        # 1) descargar (se reutiliza si ya estaba completo de un intento anterior)
        if not (archivo.exists() and archivo.stat().st_size == tamano):
            pedido = urllib.request.Request(url, headers={"User-Agent": f"Clipeador/{motor.APP_VERSION}"})
            with urllib.request.urlopen(pedido, timeout=60) as r, open(archivo, "wb") as f:
                recibido = 0
                while True:
                    if cancelar and cancelar.is_set():
                        raise Cancelado()
                    bloque = r.read(1024 * 1024)
                    if not bloque:
                        break
                    f.write(bloque)
                    recibido += len(bloque)
                    if progreso:
                        progreso((hecho + recibido) // 1048576, total_mb,
                                 f"Descargando {paquete} {version}...")
        # 2) verificar huella SHA-256
        if progreso:
            progreso((hecho + tamano) // 1048576, total_mb, f"Verificando {paquete}...")
        h = hashlib.sha256()
        with open(archivo, "rb") as f:
            for bloque in iter(lambda: f.read(4 * 1024 * 1024), b""):
                h.update(bloque)
        if h.hexdigest() != sha:
            archivo.unlink(missing_ok=True)
            raise RuntimeError(f"La descarga de {paquete} llegó dañada. Intenta de nuevo.")
        # 3) extraer solo las DLL (un .whl es un .zip)
        if progreso:
            progreso((hecho + tamano) // 1048576, total_mb, f"Extrayendo {paquete}...")
        with zipfile.ZipFile(archivo) as z:
            for nombre in z.namelist():
                if re.search(r"/bin/[^/]+\.dll$", nombre):
                    with z.open(nombre) as origen, open(nueva / Path(nombre).name, "wb") as fdest:
                        shutil.copyfileobj(origen, fdest, 4 * 1024 * 1024)
        hecho += tamano

    faltan = [d for d in DLLS_CLAVE if not (nueva / d).exists()]
    if faltan:
        raise RuntimeError(f"No se encontraron estas librerías en los paquetes: {faltan}")
    (nueva / "cuda.json").write_text(json.dumps(
        {p[0]: p[1] for p in PAQUETES}, indent=2), encoding="utf-8")

    # cambiar de golpe la carpeta vieja por la nueva (nunca queda a medias)
    shutil.rmtree(destino, ignore_errors=True)
    nueva.rename(destino)
    shutil.rmtree(temporal, ignore_errors=True)
    if progreso:
        progreso(total_mb, total_mb, "¡GPU activada!")
