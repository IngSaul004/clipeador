"""
PUBLICAR (ventana) - by QuttaDev

Asistente para subir tus clips a YouTube Shorts y TikTok SIN permisos especiales:
    1. Abre la pagina oficial de subida.
    2. Arrastras el video desde aqui a la pagina.
    3. Copias titulo y texto (ya con hashtags).
    4. Marcas el clip como publicado (para no repetir).
La logica (titulos, hashtags) esta en publicar.py.
"""

from pathlib import Path

from PySide6.QtCore import QMimeData, QPoint, QRect, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QDrag, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy,
                               QTabWidget, QVBoxLayout, QWidget)

import ayuda_ui
import motor
import musica as M
import render
import publicar as P
import tema


def _ic(nombre, rol="texto2", tam=16) -> QIcon:
    return tema.ACTUAL.icono(nombre, rol, tam) if tema.ACTUAL else QIcon()


def _boton(texto, icono=None, nombre=None, rol=None, tip=None):
    b = QPushButton(texto)
    if nombre:
        b.setObjectName(nombre)
    if icono:
        b.setIcon(_ic(icono, rol or ("#FFFFFF" if nombre == "principal" else
                                     "acento" if nombre == "secundario" else "texto2")))
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def _etiqueta(texto, nombre="muy_tenue"):
    l = QLabel(texto)
    l.setObjectName(nombre)
    return l


# ---------------------------------------------------------------------------
# FlowLayout: acomoda los hashtags como palabras en un parrafo (salta de linea solo)
# ---------------------------------------------------------------------------
class FlowLayout(QLayout):
    def __init__(self, parent=None, espacio=6):
        super().__init__(parent)
        self._items = []
        self._esp = espacio
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, ancho):
        return self._acomodar(QRect(0, 0, ancho, 0), probar=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._acomodar(rect, probar=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _acomodar(self, rect, probar):
        x, y, alto_fila = rect.x(), rect.y(), 0
        for it in self._items:
            tam = it.sizeHint()
            if x + tam.width() > rect.right() and alto_fila > 0:
                x, y, alto_fila = rect.x(), y + alto_fila + self._esp, 0
            if not probar:
                it.setGeometry(QRect(QPoint(x, y), tam))
            x += tam.width() + self._esp
            alto_fila = max(alto_fila, tam.height())
        return y + alto_fila - rect.y()


# ---------------------------------------------------------------------------
# Recuadro para ARRASTRAR el video al navegador
# ---------------------------------------------------------------------------
class ArrastraVideo(QFrame):
    """Arrastralo a la pagina de YouTube/TikTok como si fuera un archivo del Explorador."""

    def __init__(self):
        super().__init__()
        self.setObjectName("arrastrar")
        self.setCursor(Qt.OpenHandCursor)
        self.ruta: Path | None = None
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 8, 12, 8)
        h.setSpacing(10)
        self.mini = QLabel()
        self.mini.setFixedSize(27, 48)
        self.mini.setScaledContents(True)
        h.addWidget(self.mini)
        col = QVBoxLayout()
        col.setSpacing(1)
        self.lbl = QLabel("2. Arrastra este video a la página")
        self.lbl.setObjectName("seccion_chica")
        col.addWidget(self.lbl)
        self.archivo = _etiqueta("")
        col.addWidget(self.archivo)
        h.addLayout(col, 1)
        self.grip = QLabel()
        self.grip.setPixmap(_ic("grip-vertical", "tenue", 18).pixmap(18, 18))
        h.addWidget(self.grip)
        self._inicio = None

    def poner(self, ruta: Path):
        self.ruta = ruta
        self.archivo.setText(ruta.name)
        mini = ruta.with_suffix(".jpg")
        if not mini.exists():   # la version sin musica usa la miniatura del clip original
            mini = ruta.with_name(ruta.stem.replace("_sin_musica", "") + ".jpg")
        self.mini.setPixmap(QPixmap(str(mini)) if mini.exists() else QPixmap())

    def mousePressEvent(self, e):
        self._inicio = e.position().toPoint()

    def mouseMoveEvent(self, e):
        if not self.ruta or self._inicio is None:
            return
        if (e.position().toPoint() - self._inicio).manhattanLength() < 8:
            return
        datos = QMimeData()
        datos.setUrls([QUrl.fromLocalFile(str(self.ruta))])   # como arrastrar desde el Explorador
        arrastre = QDrag(self)
        arrastre.setMimeData(datos)
        if not self.mini.pixmap().isNull():
            arrastre.setPixmap(self.mini.pixmap().scaled(54, 96, Qt.KeepAspectRatio,
                                                         Qt.SmoothTransformation))
        arrastre.exec(Qt.CopyAction)
        self._inicio = None


# ---------------------------------------------------------------------------
# Pestana de una red social
# ---------------------------------------------------------------------------
class PanelRed(QWidget):
    def __init__(self, plataforma, dialogo):
        super().__init__()
        self.p, self.d = plataforma, dialogo
        self.limites = P.LIMITES[plataforma]
        self.sugeridos_titulo = []
        self._i_titulo = 0
        self._cargando = False
        # contenido con desplazamiento: si la ventana es baja, nada se aplasta
        exterior = QVBoxLayout(self)
        exterior.setContentsMargins(0, 0, 0, 0)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setObjectName(f"area_{plataforma}")
        area.setStyleSheet(f"#area_{plataforma} {{ background: transparent; }}")
        area.viewport().setAutoFillBackground(False)
        contenido = QWidget()
        contenido.setObjectName(f"contenido_{plataforma}")
        contenido.setStyleSheet(f"#contenido_{plataforma} {{ background: transparent; }}")
        area.setWidget(contenido)
        exterior.addWidget(area)
        v = QVBoxLayout(contenido)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(8)

        # --- titulo (solo YouTube; en TikTok el "titulo" es el inicio del texto) ---
        fila = QHBoxLayout()
        fila.addWidget(ayuda_ui.titulo_opcion("Título" if plataforma == "youtube" else
                                              "Texto del video", "pub_titulo"))
        fila.addStretch()
        self.contador_titulo = _etiqueta("")
        fila.addWidget(self.contador_titulo)
        v.addLayout(fila)
        fila = QHBoxLayout()
        self.titulo = QLineEdit()
        self.titulo.setPlaceholderText("Escribe un título que enganche en 2 segundos")
        self.titulo.textChanged.connect(self._cambio)
        fila.addWidget(self.titulo, 1)
        b = _boton("Otra idea", "sparkles", tip="Cambiar por otra sugerencia")
        b.clicked.connect(self._otra_idea)
        fila.addWidget(b)
        v.addLayout(fila)

        # --- descripcion (YouTube) ---
        self.cuerpo = QPlainTextEdit()
        self.cuerpo.setMaximumHeight(64)
        self.cuerpo.textChanged.connect(self._cambio)
        if plataforma == "youtube":
            v.addWidget(ayuda_ui.titulo_opcion("Descripción", "pub_descripcion"))
            self.cuerpo.setPlaceholderText("Qué pasa en el clip (opcional)")
            v.addWidget(self.cuerpo)
        else:
            self.cuerpo.hide()

        # --- hashtags ---
        fila = QHBoxLayout()
        fila.addWidget(ayuda_ui.titulo_opcion("Hashtags", "pub_hashtags"))
        fila.addStretch()
        self.contador_tags = _etiqueta("")
        fila.addWidget(self.contador_tags)
        v.addLayout(fila)
        self.caja_tags = QWidget()
        self.flow = FlowLayout(self.caja_tags)
        v.addWidget(self.caja_tags)
        fila = QHBoxLayout()
        self.nuevo_tag = QLineEdit()
        self.nuevo_tag.setPlaceholderText("Agregar otro hashtag y Enter")
        self.nuevo_tag.addAction(_ic("hash", "tenue", 14), QLineEdit.LeadingPosition)
        self.nuevo_tag.returnPressed.connect(self._agregar_tag)
        fila.addWidget(self.nuevo_tag, 1)
        self.censurar = QCheckBox("Censurar groserías")
        self.censurar.setToolTip("Recomendado en YouTube: groserías en el título limitan los anuncios.")
        self.censurar.toggled.connect(self._censura_cambio)
        fila.addWidget(self.censurar)
        v.addLayout(fila)

        # --- vista previa de lo que se pegara ---
        self.previa = QLabel()
        self.previa.setObjectName("previa")
        self.previa.setWordWrap(True)
        self.previa.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.previa.setMaximumHeight(96)
        v.addWidget(self.previa)

        # --- musica: en TikTok conviene la version sin musica (y es obligatoria si es de YouTube) ---
        self.sin_musica = QCheckBox("Usar la versión SIN música (agrega un sonido de TikTok)")
        self.sin_musica.setToolTip("Los sonidos de TikTok ayudan al alcance. Y la música de la\n"
                                   "Biblioteca de YouTube solo se puede usar en YouTube.")
        self.sin_musica.toggled.connect(self._sin_musica_cambio)
        self.sin_musica.hide()
        v.addWidget(self.sin_musica)

        # --- pasos ---
        v.addSpacing(4)
        v.addWidget(_etiqueta("PUBLÍCALO EN 4 PASOS", "subseccion"))
        pasos = QGridLayout()
        pasos.setHorizontalSpacing(8)
        pasos.setVerticalSpacing(8)
        b1 = _boton(f"1. Abrir {P.NOMBRES[plataforma]}", "external-link", "secundario")
        b1.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(P.URL_SUBIR[plataforma])))
        pasos.addWidget(b1, 0, 0)
        self.arrastrar = ArrastraVideo()
        pasos.addWidget(self.arrastrar, 0, 1, 2, 1)
        self.b_copiar_t = _boton("3. Copiar título" if plataforma == "youtube" else "3. Copiar texto",
                                 "copy")
        self.b_copiar_t.clicked.connect(lambda: self._copiar("titulo" if plataforma == "youtube"
                                                             else "texto"))
        pasos.addWidget(self.b_copiar_t, 1, 0)
        if plataforma == "youtube":
            b = _boton("4. Copiar descripción", "copy")
            b.clicked.connect(lambda: self._copiar("texto"))
            pasos.addWidget(b, 2, 0)
        self.b_publicado = _boton("Marcar como publicado", "check-check")
        self.b_publicado.setCheckable(True)
        self.b_publicado.toggled.connect(self._publicado)
        pasos.addWidget(self.b_publicado, 2, 1)
        pasos.setColumnStretch(1, 1)
        v.addLayout(pasos)
        self.lbl_copiado = _etiqueta("")
        v.addWidget(self.lbl_copiado)
        v.addStretch()

    # -- cargar un clip ------------------------------------------------------
    def cargar(self, clip, ruta_video: Path):
        self._cargando = True
        self.clip = clip
        guardado = P.estado(clip, self.p)
        juego, tema_clip = self.d.juego, P.detectar_tema(clip.get("lo_que_dices", ""))
        nombre_juego = self.d.nombre_juego()
        self.censurar.setChecked(guardado.get("censurar", self.p == "youtube"))
        self.sugeridos_titulo = P.sugerir_titulos(clip, nombre_juego, tema_clip,
                                                  self.censurar.isChecked())
        self._i_titulo = 0
        self.titulo.setMaxLength(self.limites["titulo"] or 2200)
        self.titulo.setText(guardado.get("titulo") or (self.sugeridos_titulo or [""])[0])
        self.cuerpo.setPlainText(guardado.get("cuerpo") if "cuerpo" in guardado
                                 else P.texto_base(clip, self.censurar.isChecked()))
        elegidos = guardado.get("hashtags") or P.sugerir_hashtags(
            self.p, juego, tema_clip, self.d.propio.text())
        self._poner_chips(P.hashtags_disponibles(juego), elegidos)
        self.ruta_video = ruta_video
        self.musica = clip.get("musica")
        tiene = bool(self.musica) and self.p == "tiktok"
        self.sin_musica.setVisible(tiene)
        if tiene:
            obligatoria = M.solo_youtube(self.musica)
            self.sin_musica.setChecked(obligatoria or guardado.get("sin_musica", True))
            self.sin_musica.setEnabled(not obligatoria)
            if obligatoria:
                self.sin_musica.setText("Se usa la versión SIN música (la canción es de la "
                                        "Biblioteca de YouTube)")
        self._actualizar_video()
        self.b_publicado.blockSignals(True)
        self.b_publicado.setChecked(bool(guardado.get("publicado")))
        self.b_publicado.blockSignals(False)
        self._pintar_publicado()
        self.lbl_copiado.setText("")
        self._cargando = False
        self._cambio()

    VISIBLES = 10   # opciones no elegidas que se ven sin presionar "+ más"

    def _poner_chips(self, disponibles, elegidos, todos=False):
        while self.flow.count():
            w = self.flow.takeAt(0).widget()
            if w:
                w.deleteLater()
        self._disponibles = disponibles
        otros = [t for t in disponibles if t not in elegidos]
        for tag in elegidos:                      # los elegidos primero
            self._chip(tag, True)
        mostrar = otros if todos else otros[:self.VISIBLES]
        for tag in mostrar:
            self._chip(tag, False)
        if len(mostrar) < len(otros):
            mas = QPushButton(f"+ {len(otros) - len(mostrar)} más")
            mas.setObjectName("plano")
            mas.setCursor(Qt.PointingHandCursor)
            mas.clicked.connect(lambda: self._poner_chips(self._disponibles, self.hashtags(), True))
            self.flow.addWidget(mas)

    def _chip(self, tag, marcado):
        c = QPushButton(tag)
        c.setObjectName("chip")
        c.setCheckable(True)
        c.setChecked(marcado)
        c.setCursor(Qt.PointingHandCursor)
        c.toggled.connect(self._cambio)
        self.flow.addWidget(c)
        return c

    def _agregar_tag(self):
        texto = self.nuevo_tag.text().strip().lstrip("#")
        texto = "".join(ch for ch in texto if ch.isalnum() or ch == "_")
        if texto:
            tag = "#" + texto.lower()
            existente = [c for c in self._chips() if c.text().lower() == tag]
            if existente:
                existente[0].setChecked(True)
            else:
                self._chip(tag, True)
        self.nuevo_tag.clear()
        self._cambio()

    def _chips(self):
        return [self.flow.itemAt(i).widget() for i in range(self.flow.count())
                if self.flow.itemAt(i).widget().objectName() == "chip"]

    def hashtags(self) -> list[str]:
        return [c.text() for c in self._chips() if c.isChecked()]

    # -- reaccionar a cambios -------------------------------------------------
    def _otra_idea(self):
        if self.sugeridos_titulo:
            self._i_titulo = (self._i_titulo + 1) % len(self.sugeridos_titulo)
            self.titulo.setText(self.sugeridos_titulo[self._i_titulo])

    def _censura_cambio(self):
        if self._cargando:
            return
        from render import censurar
        if self.censurar.isChecked():
            self.titulo.setText(censurar(self.titulo.text()))
            self.cuerpo.setPlainText(censurar(self.cuerpo.toPlainText()))
        self._cambio()

    def _usa_sin_musica(self):
        return self.p == "tiktok" and bool(self.musica) and self.sin_musica.isChecked()

    def _sin_musica_cambio(self):
        if self._cargando:
            return
        P.estado(self.clip, self.p)["sin_musica"] = self.sin_musica.isChecked()
        self._actualizar_video()
        self._cambio()

    def _actualizar_video(self):
        """El recuadro de arrastrar apunta al clip con musica o a su version sin musica.
        La version sin musica se crea en segundo plano la primera vez (tarda unos segundos)."""
        if not self._usa_sin_musica():
            self.arrastrar.poner(self.ruta_video)
            self.arrastrar.setEnabled(True)
            return
        indice = self.d.datos["clips"].index(self.clip)
        destino = self.ruta_video.with_name(self.ruta_video.stem + "_sin_musica.mp4")
        if destino.exists() and destino.stat().st_mtime >= self.ruta_video.stat().st_mtime:
            self.arrastrar.poner(destino)
            self.arrastrar.setEnabled(True)
            return
        self.arrastrar.setEnabled(False)
        self.arrastrar.lbl.setText("Preparando versión sin música...")
        import threading
        estado = {"listo": None, "error": None}

        def trabajo():
            try:
                estado["listo"] = render.version_sin_musica(self.d.carpeta, self.d.datos, indice)
            except Exception as e:
                estado["error"] = str(e)
        threading.Thread(target=trabajo, daemon=True).start()
        revisar = QTimer(self)
        revisar.setInterval(300)

        def ver():
            if estado["listo"] or estado["error"]:
                revisar.stop()
                self.arrastrar.lbl.setText("2. Arrastra este video a la página")
                if estado["listo"] and self._usa_sin_musica():
                    self.arrastrar.poner(estado["listo"])
                    self.arrastrar.setEnabled(True)
                elif estado["error"]:
                    self.lbl_copiado.setText("No se pudo crear la versión sin música: "
                                             + estado["error"][:120])
        revisar.timeout.connect(ver)
        revisar.start()

    def final(self) -> dict:
        return P.componer(self.p, self.titulo.text(), self.cuerpo.toPlainText(), self.hashtags(),
                          self.d.pie.text() if self.p == "youtube" else "",
                          musica=self.musica, sin_musica=self._usa_sin_musica())

    def _cambio(self, *_):
        if self._cargando:
            return
        f = self.final()
        n_tags = len(self.hashtags())
        if self.p == "youtube":
            self.contador_titulo.setText(f"{len(self.titulo.text())}/{self.limites['titulo']}")
            aviso = "  ·  YouTube solo muestra 3 junto al título" if n_tags > 3 else ""
        else:
            self.contador_titulo.setText(f"{len(f['texto'])}/{self.limites['texto']}")
            aviso = "  ·  con 3 a 5 basta" if n_tags > 5 else ""
        self.contador_tags.setText(f"{n_tags} elegidos{aviso}")
        vista = (f"<b>{f['titulo']}</b><br>" if f["titulo"] else "") + \
            f["texto"].replace("\n", "<br>")
        self.previa.setText(vista or "<i>Vista previa del texto que vas a pegar</i>")
        # guardar en el clip (se escribe a disco al cambiar de clip o cerrar)
        e = P.estado(self.clip, self.p)
        e.update({"titulo": self.titulo.text(), "cuerpo": self.cuerpo.toPlainText(),
                  "hashtags": self.hashtags(), "censurar": self.censurar.isChecked()})
        self.d.sucio = True

    def _copiar(self, que):
        f = self.final()
        QApplication.clipboard().setText(f[que])
        nombre = {"titulo": "Título", "texto": "Descripción" if self.p == "youtube" else "Texto"}[que]
        self.lbl_copiado.setText(f"{nombre} copiado. Pégalo en la página con Ctrl+V.")
        QTimer.singleShot(4000, lambda: self.lbl_copiado.setText(""))

    def _publicado(self, si):
        P.marcar_publicado(self.clip, self.p, si)
        self.d.sucio = True
        self._pintar_publicado()
        self.d.refrescar_lista()

    def _pintar_publicado(self):
        si = self.b_publicado.isChecked()
        self.b_publicado.setText("Publicado" if si else "Marcar como publicado")
        self.b_publicado.setObjectName("secundario" if si else "")
        self.b_publicado.setIcon(_ic("check-check", "acento" if si else "texto2"))
        self.b_publicado.style().unpolish(self.b_publicado)
        self.b_publicado.style().polish(self.b_publicado)


# ---------------------------------------------------------------------------
# La ventana
# ---------------------------------------------------------------------------
class DialogoPublicar(QDialog):
    def __init__(self, carpeta: Path, datos: dict, indice: int, ajustes, parent=None):
        super().__init__(parent)
        self.carpeta, self.datos, self.ajustes = carpeta, datos, ajustes
        self.sucio = False
        self.setWindowTitle("Publicar clips")
        self.resize(1120, 800)
        self.hashtags = P.cargar_hashtags()
        textos = [c.get("lo_que_dices", "") for c in datos["clips"]]
        self.juego = P.detectar_juego(datos.get("titulo", ""), textos, self.hashtags)

        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(16, 16, 16, 16)
        raiz.setSpacing(14)

        # --- izquierda: clips ---
        izq = QVBoxLayout()
        izq.addWidget(_etiqueta("Tus clips", "seccion"))
        self.lista = QListWidget()
        self.lista.setObjectName("lista_publicar")
        self.lista.setFixedWidth(250)
        self.lista.setIconSize(QSize(30, 54))
        self.lista.currentRowChanged.connect(self._elegir)
        izq.addWidget(self.lista, 1)
        raiz.addLayout(izq)

        # --- derecha ---
        der = QVBoxLayout()
        der.setSpacing(10)
        fila = QHBoxLayout()
        fila.setSpacing(10)
        fila.addWidget(_etiqueta("Juego", "tenue"))
        self.combo_juego = QComboBox()
        self.combo_juego.addItem("Otro / varios", None)
        for clave, j in self.hashtags["juegos"].items():
            self.combo_juego.addItem(j["nombre"], clave)
        self.combo_juego.setCurrentIndex(max(self.combo_juego.findData(self.juego), 0))
        self.combo_juego.currentIndexChanged.connect(self._juego_cambio)
        fila.addWidget(self.combo_juego)
        fila.addWidget(ayuda_ui.titulo_opcion("Tu hashtag", "pub_propio", "tenue"))
        self.propio = QLineEdit(self.ajustes.value("hashtag_propio", ""))
        self.propio.setPlaceholderText("#tucanal")
        self.propio.setMaximumWidth(150)
        self.propio.editingFinished.connect(self._propio_cambio)
        fila.addWidget(self.propio)
        fila.addWidget(_etiqueta("Pie en YouTube", "tenue"))
        self.pie = QLineEdit(self.ajustes.value("pie_youtube", ""))
        self.pie.setPlaceholderText("Ej. Sígueme en Kick: kick.com/tucanal")
        self.pie.editingFinished.connect(self._pie_cambio)
        fila.addWidget(self.pie, 1)
        der.addLayout(fila)

        self.tabs = QTabWidget()
        self.paneles = {}
        for red in ("youtube", "tiktok"):
            self.paneles[red] = PanelRed(red, self)
            self.tabs.addTab(self.paneles[red], P.NOMBRES[red])
        der.addWidget(self.tabs, 1)

        fila = QHBoxLayout()
        b = _boton("Ver tendencias de hoy en TikTok", "trending-up", "plano",
                   tip="Abre TikTok Creative Center: lo que está en tendencia hoy")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(P.URL_TENDENCIAS)))
        fila.addWidget(b)
        fila.addWidget(ayuda_ui.BotonAyuda("publicar"))
        fila.addStretch()
        fila.addWidget(_etiqueta(f"Hashtags actualizados: {self.hashtags.get('actualizado', '')}"))
        b = _boton("Cerrar")
        b.clicked.connect(self.accept)
        fila.addWidget(b)
        der.addLayout(fila)
        raiz.addLayout(der, 1)

        self.refrescar_lista()
        self.lista.setCurrentRow(max(0, min(indice, self.lista.count() - 1)))

    def nombre_juego(self):
        j = self.hashtags["juegos"].get(self.juego)
        return j["nombre"] if j else ""

    def refrescar_lista(self):
        fila = self.lista.currentRow()
        self.lista.blockSignals(True)
        self.lista.clear()
        for i, c in enumerate(self.datos["clips"], 1):
            pub = c.get("publicacion", {})
            estados = []
            for red, corto in (("youtube", "YouTube"), ("tiktok", "TikTok")):
                estados.append(f"{corto} {'✓' if pub.get(red, {}).get('publicado') else '·'}")
            item = QListWidgetItem(f"Clip {i}  ·  {c['inicio']}\n" + "    ".join(estados))
            mini = self.carpeta / Path(c["archivo"]).with_suffix(".jpg").name
            if mini.exists():
                item.setIcon(QIcon(str(mini)))
            self.lista.addItem(item)
        self.lista.blockSignals(False)
        if fila >= 0:
            self.lista.setCurrentRow(fila)

    def _elegir(self, fila):
        if not (0 <= fila < len(self.datos["clips"])):
            return
        self._guardar()
        clip = self.datos["clips"][fila]
        for panel in self.paneles.values():
            panel.cargar(clip, self.carpeta / clip["archivo"])

    def _juego_cambio(self):
        self.juego = self.combo_juego.currentData()
        fila = self.lista.currentRow()
        if fila >= 0:
            clip = self.datos["clips"][fila]
            for red, panel in self.paneles.items():
                P.estado(clip, red).pop("hashtags", None)     # volver a sugerir con el juego nuevo
                P.estado(clip, red).pop("titulo", None)
            self._elegir(fila)

    def _propio_cambio(self):
        self.ajustes.setValue("hashtag_propio", self.propio.text().strip())

    def _pie_cambio(self):
        self.ajustes.setValue("pie_youtube", self.pie.text().strip())
        for p in self.paneles.values():
            p._cambio()

    def _guardar(self):
        if self.sucio:
            motor.guardar_proyecto(self.carpeta, self.datos)
            self.sucio = False

    def done(self, r):
        self._guardar()
        super().done(r)
