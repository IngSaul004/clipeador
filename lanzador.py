"""
LANZADOR - by QuttaDev

Esto es lo UNICO que va compilado dentro de Clipeador.exe (junto con el "motor":
Python, Qt, Whisper, OpenCV...). TU CODIGO vive aparte, en carpetas normales:

    <carpeta del exe>/codigo/                 <- el que viene con el instalador
    <datos>/codigo/<version>/                 <- los que baja el actualizador

Al abrir la app, el lanzador:
  1. Lee la "huella" del motor instalado (runtime.txt).
  2. Busca la version de codigo MAS NUEVA que sea compatible con ese motor.
  3. La abre. Si falla al arrancar, la marca como mala y abre la anterior.

Asi una actualizacion normal solo baja tu codigo (~MB) en vez de toda la app (~160 MB).

IMPORTANTE: este archivo casi nunca debe cambiar. Si lo cambias, cambia la huella
del motor y la siguiente actualizacion sera completa.
"""

import json
import os
import re
import shutil
import sys
import traceback
from pathlib import Path

EXE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent


def carpeta_datos() -> Path:
    # misma regla que motor.carpeta_datos(): portable -> junto al exe; instalada -> LOCALAPPDATA
    if (EXE / "portable.txt").exists():
        return EXE / "datos"
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "QuttaDev" / "Clipeador"


def huella_motor() -> str:
    try:
        return (EXE / "runtime.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _version(texto) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", str(texto))[:3]) or (0,)


def _leer_version(carpeta: Path) -> dict:
    try:
        return json.loads((carpeta / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def candidatos() -> list[Path]:
    """Versiones de codigo que se pueden abrir, de la mas nueva a la mas vieja."""
    huella = huella_motor()
    fabrica = EXE / "codigo"
    lista = []
    actualizadas = carpeta_datos() / "codigo"
    if actualizadas.is_dir():
        for c in actualizadas.iterdir():
            info = _leer_version(c)
            if not c.is_dir() or not info:
                continue
            if (c / ".malo").exists():
                continue
            if (c / ".probando").exists():
                # la ultima vez que se intento abrir NO llego a mostrar la ventana: es mala
                (c / ".probando").rename(c / ".malo")
                continue
            if info.get("runtime") != huella:
                shutil.rmtree(c, ignore_errors=True)       # era para otro motor: ya no sirve
                continue
            lista.append(c)
    version_fabrica = _version(_leer_version(fabrica).get("version", "0"))
    # solo sirven las actualizadas MAS NUEVAS que la de fabrica
    lista = [c for c in lista if _version(_leer_version(c).get("version")) > version_fabrica]
    lista.sort(key=lambda c: _version(_leer_version(c).get("version")), reverse=True)
    if fabrica.is_dir():
        lista.append(fabrica)
    return lista


def _olvidar_modulos(carpeta: Path):
    """Si una version fallo, quitamos TODOS los modulos que se cargaron desde su carpeta
    (los tuyos y yt-dlp) para que la siguiente version cargue limpia."""
    raiz = str(carpeta.resolve())
    for nombre, modulo in list(sys.modules.items()):
        archivo = getattr(modulo, "__file__", None) or ""
        if archivo and os.path.abspath(archivo).startswith(raiz):
            del sys.modules[nombre]


def abrir(carpeta: Path):
    sys.path.insert(0, str(carpeta))
    os.environ["CLIPEADOR_CODIGO"] = str(carpeta)
    os.environ["CLIPEADOR_VERSION_CODIGO"] = str(_leer_version(carpeta).get("version", "?"))
    if carpeta.parent.name == "codigo" and carpeta != EXE / "codigo":
        # la app borra este archivo en cuanto muestra la ventana (ver app.confirmar_arranque)
        try:
            (carpeta / ".probando").write_text("1", encoding="utf-8")
        except OSError:
            pass
    import app
    app.main()


def limpiar_viejas(lista: list[Path]):
    """Conserva solo las 2 versiones actualizadas mas nuevas (la actual y una de respaldo)."""
    actualizadas = [c for c in lista if c != EXE / "codigo"]
    for c in actualizadas[2:]:
        shutil.rmtree(c, ignore_errors=True)
    raiz = carpeta_datos() / "codigo"
    if raiz.is_dir():
        for c in raiz.iterdir():
            if c.is_dir() and ((c / ".malo").exists() or c.name.endswith(".tmp")):
                shutil.rmtree(c, ignore_errors=True)


def main():
    errores = []
    lista = candidatos()
    limpiar_viejas(lista)
    for carpeta in lista[:3]:
        try:
            abrir(carpeta)
            return
        except SystemExit:
            raise                                  # la app termino normalmente
        except Exception:
            errores.append(f"{carpeta}:\n{traceback.format_exc()}")
            if carpeta != EXE / "codigo":
                try:
                    (carpeta / ".probando").unlink(missing_ok=True)
                    (carpeta / ".malo").write_text(errores[-1], encoding="utf-8")
                except OSError:
                    pass
            if str(carpeta) in sys.path:
                sys.path.remove(str(carpeta))
            _olvidar_modulos(carpeta)
    # ninguna version pudo abrir: dejar el error donde el usuario pueda mandarlo
    reporte = carpeta_datos() / "error_al_abrir.txt"
    try:
        reporte.parent.mkdir(parents=True, exist_ok=True)
        reporte.write_text("\n\n".join(errores) or "No se encontro la carpeta 'codigo'.",
                           encoding="utf-8")
    except OSError:
        pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(
            0, f"Clipeador no pudo abrir.\n\nDetalles en:\n{reporte}\n\n"
               "Reinstala la app desde GitHub (Releases).", "Clipeador", 0x10)
    except Exception:
        print("\n\n".join(errores), file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
