# Receta de PyInstaller: construye el MOTOR de la app.
#   pyinstaller clipeador.spec
# Resultado: dist/Clipeador/Clipeador.exe + _internal/ (Python, Qt, Whisper, OpenCV...)
#
# TU CODIGO NO va aqui dentro: lo agrega despues herramientas/armar_codigo.py en
# dist/Clipeador/codigo/. Asi las actualizaciones normales solo bajan el codigo (~MB).
# OJO: cambiar este archivo cambia la huella del motor (actualizacion completa).

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_submodules

# TUS modulos = todos los .py de la carpeta del proyecto. Se detectan solos: si agregas
# un archivo nuevo (ej. publicar.py) NO hace falta tocar esta receta (ni el motor).
PROPIOS = {p.stem for p in Path(SPECPATH).glob("*.py")}

datos, binarios, ocultos = [], [], []

# Librerias que cargan archivos "escondidos" (modelos VAD, DLLs, datos)
for paquete in ("faster_whisper", "ctranslate2", "onnxruntime", "av", "cv2"):
    d, b, h = collect_all(paquete, filter_submodules=lambda m: not m.startswith(
        ("onnxruntime.quantization", "onnxruntime.transformers", "onnxruntime.tools")))
    datos += d
    binarios += b
    ocultos += h

# TODA la libreria estandar de Python: asi el codigo (y yt-dlp) puede usar cualquier
# modulo de Python en futuras versiones sin necesitar un motor nuevo.
NO_STDLIB = {"tkinter", "_tkinter", "turtle", "turtledemo", "idlelib", "test", "lib2to3",
             "ensurepip", "venv", "pydoc_data", "distutils", "antigravity", "this",
             "__phello__", "xxsubtype"}
for nombre in sorted(sys.stdlib_module_names - NO_STDLIB):
    if nombre.startswith("_test") or nombre.startswith("_xx"):
        continue
    ocultos.append(nombre)
    try:
        ocultos += collect_submodules(nombre, filter=lambda m: ".test" not in m)
    except Exception:
        pass

a = Analysis(
    ["lanzador.py"],
    pathex=["."],
    datas=datos,
    binaries=binarios,
    # "app" se analiza SOLO para descubrir que librerias usa tu codigo; despues se quita
    hiddenimports=ocultos + ["app"],
    excludes=["yt_dlp", "matplotlib", "torch", "IPython", "scipy", "pandas", "sympy",
              "pkg_resources", "setuptools", "onnxruntime.quantization",
              "onnxruntime.transformers", "onnxruntime.tools", "PySide6.Qt3DCore",
              "PySide6.QtWebEngineCore", "PySide6.QtQuick3D", "PySide6.QtPdf",
              "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs"],
)
# quitar TUS modulos del paquete: viven en la carpeta "codigo" (actualizable)
a.pure = [m for m in a.pure if m[0].split(".")[0] not in PROPIOS]

pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Clipeador",
    icon="recursos/icono.ico",
    console=False,          # app con ventana, sin consola negra
    version="version_info.txt",
)
coll = COLLECT(exe, a.binaries, a.datas, name="Clipeador")
