"""
Arma la CAPA DE CODIGO: tus modulos + recursos + yt-dlp, lista para el .exe.

    python herramientas/armar_codigo.py dist/Clipeador/codigo --zip Clipeador-codigo.zip

Crea dentro de la carpeta un version.json con la version de la app y la huella del motor.
"""
import argparse
import compileall
import json
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runtime_id import RAIZ, huella  # noqa: E402

# todos los .py del proyecto, menos el lanzador (va dentro del .exe) y la version de terminal
NO_VAN = {"lanzador.py", "clipeador.py"}
MODULOS = sorted(p.name for p in RAIZ.glob("*.py") if p.name not in NO_VAN)


def version_app() -> str:
    texto = (RAIZ / "motor.py").read_text(encoding="utf-8")
    return re.search(r'APP_VERSION = "([^"]+)"', texto).group(1)


def armar(destino: Path) -> dict:
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    for m in MODULOS:
        shutil.copy2(RAIZ / m, destino / m)
    shutil.copytree(RAIZ / "recursos", destino / "recursos")
    # librerias de la capa de codigo (yt-dlp): puro Python, se instalan junto a tus modulos
    subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--no-compile",
                    "--target", str(destino), "-r", str(RAIZ / "requirements-codigo.txt")],
                   check=True)
    shutil.rmtree(destino / "bin", ignore_errors=True)
    # .pyc precompilados: la app abre rapido aunque la carpeta sea de solo lectura.
    # "unchecked-hash" = no depende de la fecha de los archivos (el zip no la conserva)
    compileall.compile_dir(str(destino), quiet=1, workers=0,
                           invalidation_mode=compileall.py_compile.PycInvalidationMode.UNCHECKED_HASH)
    info = {"version": version_app(), "runtime": huella(),
            "creado": time.strftime("%Y-%m-%d %H:%M")}
    (destino / "version.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def comprimir(carpeta: Path, archivo: Path):
    """El zip de ACTUALIZACION va sin .pyc: los .pyc se comprimen mal (8.9 MB vs 3.4 MB) y
    Python los vuelve a generar solo la primera vez que abre (la carpeta de datos se puede
    escribir). El paquete completo si los lleva: ahi la carpeta puede ser de solo lectura."""
    with zipfile.ZipFile(archivo, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(carpeta.rglob("*")):
            if f.is_file() and f.suffix != ".pyc" and "__pycache__" not in f.parts:
                z.write(f, f.relative_to(carpeta).as_posix())


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("destino")
    p.add_argument("--zip", help="ademas, crear este .zip con el contenido")
    a = p.parse_args()
    info = armar(Path(a.destino))
    print(f"codigo v{info['version']} para motor {info['runtime']} en {a.destino}")
    if a.zip:
        comprimir(Path(a.destino), Path(a.zip))
        print(f"zip: {a.zip} ({Path(a.zip).stat().st_size / 1048576:.1f} MB)")
