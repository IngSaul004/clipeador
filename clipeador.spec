# Receta de PyInstaller para construir la app de Windows.
#   pyinstaller clipeador.spec
# Resultado: dist/Clipeador/Clipeador.exe  (carpeta completa = version portable)

from PyInstaller.utils.hooks import collect_all

datos = [("recursos", "recursos")]
binarios = []
ocultos = []

# Librerias que cargan archivos "escondidos" (modelos VAD, DLLs) que PyInstaller no ve solo
for paquete in ("faster_whisper", "ctranslate2", "onnxruntime", "av", "yt_dlp", "cv2"):
    d, b, h = collect_all(paquete, filter_submodules=lambda m: not m.startswith(
        ("onnxruntime.quantization", "onnxruntime.transformers", "onnxruntime.tools")))
    datos += d
    binarios += b
    ocultos += h

a = Analysis(
    ["app.py"],
    datas=datos,
    binaries=binarios,
    hiddenimports=ocultos,
    excludes=["tkinter", "matplotlib", "torch", "IPython", "scipy", "pandas", "sympy",
              "pkg_resources", "setuptools", "onnxruntime.quantization",
              "onnxruntime.transformers", "onnxruntime.tools", "PySide6.Qt3DCore",
              "PySide6.QtWebEngineCore", "PySide6.QtQuick3D", "PySide6.QtPdf",
              "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtGraphs"],
)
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
