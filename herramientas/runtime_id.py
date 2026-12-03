"""
Huella del MOTOR (runtime id): un codigo corto que cambia SOLO si cambia algo que va
compilado dentro del .exe (librerias, receta de PyInstaller, lanzador, version de Python).

    python herramientas/runtime_id.py      ->  a3f9c21e07

Si la huella de una version nueva es igual a la del motor que tienes instalado, la app
puede actualizarse bajando solo el codigo. Si es distinta, necesita el paquete completo.
"""
import hashlib
import platform
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ARCHIVOS_DEL_MOTOR = ["requirements-motor.txt", "clipeador.spec", "lanzador.py"]


def huella() -> str:
    h = hashlib.sha256()
    for nombre in ARCHIVOS_DEL_MOTOR:
        # normalizar saltos de linea: Windows (CRLF) y Linux (LF) deben dar la misma huella
        h.update(nombre.encode())
        h.update((RAIZ / nombre).read_bytes().replace(b"\r\n", b"\n"))
    h.update(f"python{sys.version_info.major}.{sys.version_info.minor}-{platform.system()}".encode())
    return h.hexdigest()[:10]


if __name__ == "__main__":
    print(huella())
