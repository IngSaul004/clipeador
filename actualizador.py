"""
ACTUALIZADOR - by QuttaDev

Como funciona:
  1. Al abrir la app le pregunta a GitHub: "¿cual es el ultimo Release?"
     (https://api.github.com/repos/IngSaul004/clipeador/releases/latest)
  2. Compara ese numero de version con APP_VERSION.
  3. Si hay una mas nueva, muestra un aviso con las novedades.
  4. Al aceptar, descarga el archivo correcto segun como se uso la app:
       - Instalada -> el instalador .exe y lo corre en modo silencioso.
       - Portable  -> el .zip, y un pequeno script reemplaza los archivos
                      cuando la app se cierra (un programa no puede
                      sobrescribirse a si mismo mientras esta abierto).

Todo usa QNetworkAccessManager: las descargas son asincronas, la ventana
nunca se congela y no hace falta crear hilos.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

import motor

REPO = "IngSaul004/clipeador"
URL_API = f"https://api.github.com/repos/{REPO}/releases/latest"
URL_RELEASES = f"https://github.com/{REPO}/releases/latest"


def version_tupla(texto: str) -> tuple:
    """'v1.10.2' -> (1, 10, 2). Comparar tuplas evita el error de '1.10' < '1.9' como texto."""
    return tuple(int(n) for n in re.findall(r"\d+", texto)[:3]) or (0,)


def huella_motor() -> str:
    """La huella del motor instalado (la escribe el build en runtime.txt junto al .exe)."""
    try:
        return (motor.carpeta_app() / "runtime.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def modo_instalacion() -> str:
    if not getattr(sys, "frozen", False):
        return "codigo"        # corriendo con python app.py
    return "portable" if motor.es_portable() else "instalada"


class Actualizador(QObject):
    hay_actualizacion = Signal(dict)     # {"version", "notas", "url_descarga", "tamano"}
    al_dia = Signal()                    # ya tienes la ultima version (solo busqueda manual)
    progreso = Signal(int, int)          # bytes recibidos, total
    error = Signal(str)
    listo_para_instalar = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.red = QNetworkAccessManager(self)
        self.info = None
        self._archivo = None
        self._ruta = None
        self._respuesta = None
        self._manual = False

    # -- 1. buscar ----------------------------------------------------------
    def buscar(self, manual=False):
        self._manual = manual
        pedido = QNetworkRequest(QUrl(URL_API))
        pedido.setRawHeader(b"User-Agent", f"Clipeador/{motor.APP_VERSION}".encode())
        pedido.setRawHeader(b"Accept", b"application/vnd.github+json")
        respuesta = self.red.get(pedido)
        respuesta.finished.connect(lambda: self._al_buscar(respuesta))

    def _al_buscar(self, respuesta: QNetworkReply):
        respuesta.deleteLater()
        if respuesta.error() != QNetworkReply.NoError:
            # sin internet o sin releases: en la busqueda automatica no molestamos al usuario
            if self._manual:
                if respuesta.attribute(QNetworkRequest.HttpStatusCodeAttribute) == 404:
                    self.al_dia.emit()   # todavia no hay ningun Release publicado
                else:
                    self.error.emit(f"No se pudo consultar GitHub:\n{respuesta.errorString()}")
            return
        try:
            datos = json.loads(bytes(respuesta.readAll()).decode("utf-8"))
        except ValueError:
            return
        version = datos.get("tag_name", "")
        if version_tupla(version) <= version_tupla(motor.APP_VERSION):
            if self._manual:
                self.al_dia.emit()
            return
        assets = datos.get("assets", [])
        # 1) ¿hay un paquete de SOLO CODIGO hecho para el motor que tengo? -> descarga pequena
        huella = huella_motor()
        asset, tipo = None, "completa"
        if huella and modo_instalacion() != "codigo":
            asset = next((a for a in assets if a["name"].startswith("Clipeador-codigo-")
                          and a["name"].endswith(f"-rt{huella}.zip")), None)
            tipo = "codigo" if asset else "completa"
        # 2) si no: el paquete completo (cambio el motor: librerias, Python...)
        if not asset:
            clave = "Portable" if modo_instalacion() == "portable" else "Instalador"
            asset = next((a for a in assets if clave in a["name"]), None)
        self.info = {
            "version": version.lstrip("v"),
            "notas": datos.get("body") or "",
            "tipo": tipo,
            "url_descarga": asset["browser_download_url"] if asset else None,
            "nombre": asset["name"] if asset else None,
            "tamano": asset["size"] if asset else 0,
        }
        self.hay_actualizacion.emit(self.info)

    # -- 2. descargar -------------------------------------------------------
    def descargar(self):
        if not self.info or not self.info["url_descarga"]:
            self.error.emit("Este Release todavía no tiene archivos para descargar. "
                            "Intenta en unos minutos.")
            return
        carpeta = Path(tempfile.gettempdir()) / "Clipeador-actualizacion"
        carpeta.mkdir(exist_ok=True)
        self._ruta = carpeta / self.info["nombre"]
        self._archivo = open(self._ruta, "wb")

        pedido = QNetworkRequest(QUrl(self.info["url_descarga"]))
        pedido.setRawHeader(b"User-Agent", f"Clipeador/{motor.APP_VERSION}".encode())
        # GitHub redirige la descarga a otro servidor: hay que seguir la redireccion
        pedido.setAttribute(QNetworkRequest.RedirectPolicyAttribute,
                            QNetworkRequest.NoLessSafeRedirectPolicy)
        self._respuesta = self.red.get(pedido)
        # se escribe a disco mientras llega (no se carga todo en memoria)
        self._respuesta.readyRead.connect(lambda: self._archivo.write(bytes(self._respuesta.readAll())))
        self._respuesta.downloadProgress.connect(lambda r, t: self.progreso.emit(r, t))
        self._respuesta.finished.connect(self._al_descargar)

    def cancelar(self):
        if self._respuesta:
            self._respuesta.abort()

    def _al_descargar(self):
        r = self._respuesta
        self._archivo.write(bytes(r.readAll()))
        self._archivo.close()
        r.deleteLater()
        self._respuesta = None
        if r.error() != QNetworkReply.NoError:
            self._ruta.unlink(missing_ok=True)
            if r.error() != QNetworkReply.OperationCanceledError:
                self.error.emit(f"No se pudo descargar la actualización:\n{r.errorString()}")
            return
        if self.info["tamano"] and self._ruta.stat().st_size != self.info["tamano"]:
            self.error.emit("La descarga llegó incompleta. Intenta de nuevo.")
            return
        self.listo_para_instalar.emit()

    # -- 3a. actualizacion SOLO DE CODIGO --------------------------------------
    def _instalar_codigo(self):
        """Descomprime el codigo nuevo en <datos>/codigo/<version>/ y vuelve a abrir la app.
        El lanzador elegira esa version al arrancar (es la mas nueva para este motor).
        No se toca nada de la version actual: si la nueva falla, se vuelve a la anterior."""
        import shutil
        raiz = motor.carpeta_datos() / "codigo"
        final = raiz / self.info["version"]
        temporal = raiz / (self.info["version"] + ".tmp")
        shutil.rmtree(temporal, ignore_errors=True)
        temporal.mkdir(parents=True)
        with zipfile.ZipFile(self._ruta) as z:
            z.extractall(temporal)
        info = json.loads((temporal / "version.json").read_text(encoding="utf-8"))
        if info.get("runtime") != huella_motor():
            shutil.rmtree(temporal, ignore_errors=True)
            raise RuntimeError("El paquete de código no corresponde a tu versión de la app. "
                               "Descarga la versión completa desde GitHub.")
        shutil.rmtree(final, ignore_errors=True)
        temporal.rename(final)          # cambio "de golpe": nunca queda una carpeta a medias
        self._ruta.unlink(missing_ok=True)
        # volver a abrir la app (el lanzador cargara la version nueva)
        argumentos = [a for a in sys.argv[1:] if not a.startswith("--")]
        subprocess.Popen([sys.executable, *argumentos], close_fds=True)

    # -- 3. instalar --------------------------------------------------------
    def instalar(self):
        """Lanza el proceso que reemplaza la app. Despues hay que CERRAR la app."""
        if self.info.get("tipo") == "codigo":
            self._instalar_codigo()
            return
        sin_ventana = 0x08000000 if os.name == "nt" else 0
        if modo_instalacion() == "instalada":
            # Inno Setup en modo silencioso; el instalador vuelve a abrir la app al terminar
            subprocess.Popen([str(self._ruta), "/SILENT", "/SP-", "/SUPPRESSMSGBOXES",
                              "/CLOSEAPPLICATIONS", "/NORESTART"])
            return

        # portable: descomprimir y dejar un script que copie cuando la app se cierre
        destino = self._ruta.parent / "nuevo"
        if destino.exists():
            import shutil
            shutil.rmtree(destino, ignore_errors=True)
        with zipfile.ZipFile(self._ruta) as z:
            z.extractall(destino)
        nuevo = next((p.parent for p in destino.rglob("Clipeador.exe")), destino)
        app = motor.carpeta_app()
        script = self._ruta.parent / "actualizar.cmd"
        script.write_text(f"""@echo off
chcp 65001 >nul
title Actualizando Clipeador...
:esperar
tasklist /FI "PID eq {os.getpid()}" 2>nul | find "{os.getpid()}" >nul && (timeout /t 1 /nobreak >nul & goto esperar)
rem _internal se reemplaza completo; lo demas se copia encima (asi se conserva la carpeta datos)
robocopy "{nuevo}\\_internal" "{app}\\_internal" /MIR /NFL /NDL /NJH /NJS /R:5 /W:1 >nul
robocopy "{nuevo}\\codigo" "{app}\\codigo" /MIR /NFL /NDL /NJH /NJS /R:5 /W:1 >nul
robocopy "{nuevo}" "{app}" /E /XD "{nuevo}\\_internal" "{nuevo}\\codigo" /XF portable.txt /NFL /NDL /NJH /NJS /R:5 /W:1 >nul
start "" "{app}\\Clipeador.exe"
rmdir /S /Q "{destino}"
del "{self._ruta}"
(goto) 2>nul & del "%~f0"
""", encoding="utf-8")
        subprocess.Popen(["cmd", "/c", str(script)], creationflags=sin_ventana,
                         close_fds=True)
