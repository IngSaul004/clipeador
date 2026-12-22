"""
Ventana "Palabras clave": el usuario agrega SUS palabras (las que dice cuando pasa algo bueno),
elige cuanto valen, y puede cargar paquetes listos (ingles, Espana, Minecraft...).

Asi la app sirve para cualquier streamer, no solo para el espanol de Mexico que trae incluido.
"""
import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton,
                               QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout)

import ayuda_ui
import motor

IMPORTANCIA = [  # (texto, peso)
    ("Baja", 1), ("Media", 2), ("Alta", 3), ("Muy alta", 5), ("Restar", -3),
]

# Paquetes listos para agregar con un clic. Se pueden editar despues.
PAQUETES = {
    "Gaming en inglés": {
        "lets go|let's go": 3, "no way": 3, "oh my god|omg": 3, "what the": 3, "wtf": 3,
        "clutch": 3, "insane": 2, "gg": 2, "ez": 2, "headshot": 2, "bro": 1, "nooo*": 2,
    },
    "Español de España": {
        "hostia*": 3, "madre mia": 3, "que fuerte": 2, "flipa*": 2, "me cago en": 3,
        "venga ya": 2, "tio": 1, "que pasada": 3,
    },
    "Argentina": {
        "la concha": 3, "boludo*": 2, "zarpado*": 3, "mal ahi": 2, "posta": 1,
        "que haces": 1, "re loco": 2, "no pasa nada": 1,
    },
    "Minecraft": {
        "creeper*": 2, "netherite": 2, "diamante*": 2, "wither": 2, "ender dragon|dragon": 3,
        "aldeano*": 1, "spawn*": 1, "redstone": 1, "lag": 1,
    },
    "Shooters / Fortnite": {
        "victoria magistral": 4, "lo tumbe": 3, "headshot": 2, "ultimo vivo": 3,
        "kill*": 2, "rush": 2, "dale dale": 2, "tirado": 2,
    },
    "Restar: anuncios y saludos": {
        "suscribete|suscribanse": -3, "patrocinador": -3, "codigo de descuento": -3,
        "link en la descripcion": -3, "denle like": -2, "bienvenido*": -1,
    },
}


def leer(ajustes) -> dict:
    try:
        d = json.loads(ajustes.value("palabras", "{}"))
    except (TypeError, ValueError):
        d = {}
    return {"extra": dict(d.get("extra", {})), "groserias": bool(d.get("groserias", True))}


def guardar(ajustes, config: dict):
    ajustes.setValue("palabras", json.dumps(config, ensure_ascii=False))


def _nombre_peso(peso: float) -> str:
    for texto, p in IMPORTANCIA:
        if p == peso:
            return texto
    return f"{peso:g}"


class DialogoPalabras(QDialog):
    def __init__(self, ajustes, parent=None):
        super().__init__(parent)
        self.ajustes = ajustes
        self.config = leer(ajustes)
        self.setWindowTitle("Palabras clave")
        self.resize(640, 620)
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(10)

        fila = QHBoxLayout()
        t = QLabel("Tus palabras clave")
        t.setObjectName("titulo")
        fila.addWidget(t)
        fila.addWidget(ayuda_ui.BotonAyuda("palabras_clave"))
        fila.addStretch()
        v.addLayout(fila)
        intro = QLabel("Lo que dices cuando pasa algo bueno. Cuando la IA las escucha, ese momento "
                       "sube de puntaje y es más fácil que salga como clip.")
        intro.setObjectName("tenue")
        intro.setWordWrap(True)
        v.addWidget(intro)

        # --- agregar ---
        fila = QHBoxLayout()
        self.entrada = QLineEdit()
        self.entrada.setPlaceholderText("Palabra o frase: no way, hostia*, omg|oh my god")
        self.entrada.returnPressed.connect(self._agregar)
        fila.addWidget(self.entrada, 1)
        self.peso = QComboBox()
        for texto, p in IMPORTANCIA:
            self.peso.addItem(texto, p)
        self.peso.setCurrentIndex(2)
        fila.addWidget(self.peso)
        b = QPushButton("Agregar")
        b.setObjectName("principal")
        b.clicked.connect(self._agregar)
        fila.addWidget(b)
        v.addLayout(fila)
        consejo = QLabel("<b>*</b> = cualquier final (hostia* → hostias, hostiaaa) · "
                         "<b>|</b> = una u otra (omg|oh my god) · acentos y mayúsculas no importan")
        consejo.setObjectName("muy_tenue")
        consejo.setWordWrap(True)
        v.addWidget(consejo)

        # --- tabla ---
        self.tabla = QTableWidget(0, 2)
        self.tabla.setHorizontalHeaderLabels(["Palabra o frase", "Importancia"])
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tabla.verticalHeader().hide()
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        v.addWidget(self.tabla, 1)
        self.vacio = QLabel("Aún no agregas palabras. Escribe arriba o carga un paquete.")
        self.vacio.setObjectName("tenue")
        self.vacio.setAlignment(Qt.AlignCenter)
        v.addWidget(self.vacio)

        fila = QHBoxLayout()
        self.btn_paquete = QPushButton("Cargar paquete")
        menu = QMenu(self)
        for nombre in PAQUETES:
            menu.addAction(nombre, lambda n=nombre: self._paquete(n))
        self.btn_paquete.setMenu(menu)
        fila.addWidget(self.btn_paquete)
        b = QPushButton("Quitar seleccionadas")
        b.setObjectName("peligro")
        b.clicked.connect(self._quitar)
        fila.addWidget(b)
        fila.addStretch()
        b = QPushButton("Ver las incluidas")
        b.clicked.connect(self._ver_incluidas)
        fila.addWidget(b)
        v.addLayout(fila)

        self.groserias = QCheckBox("Contar las groserías como momentos destacados")
        self.groserias.setToolTip("En muchos directos son de lo que más reacción tiene.\n"
                                  "Desactívalo si tu contenido es familiar.")
        self.groserias.setChecked(self.config["groserias"])
        v.addWidget(self.groserias)

        fila = QHBoxLayout()
        nota = QLabel("Se usan al generar clips (también en “Sacar más clips”, sin volver a transcribir).")
        nota.setObjectName("muy_tenue")
        nota.setWordWrap(True)
        fila.addWidget(nota, 1)
        b = QPushButton("Cancelar")
        b.clicked.connect(self.reject)
        fila.addWidget(b)
        b = QPushButton("Guardar")
        b.setObjectName("principal")
        b.clicked.connect(self._guardar)
        fila.addWidget(b)
        v.addLayout(fila)
        self._llenar()

    # -----------------------------------------------------------------------
    def _llenar(self):
        self.tabla.setRowCount(0)
        for texto, peso in sorted(self.config["extra"].items(), key=lambda x: (-x[1], x[0])):
            f = self.tabla.rowCount()
            self.tabla.insertRow(f)
            self.tabla.setItem(f, 0, QTableWidgetItem(texto))
            combo = QComboBox()
            for t, p in IMPORTANCIA:
                combo.addItem(t, p)
            i = combo.findData(peso)
            if i < 0:
                combo.addItem(_nombre_peso(peso), peso)
                i = combo.count() - 1
            combo.setCurrentIndex(i)
            combo.currentIndexChanged.connect(
                lambda _, c=combo, k=texto: self.config["extra"].__setitem__(k, c.currentData()))
            self.tabla.setCellWidget(f, 1, combo)
        self.vacio.setVisible(not self.config["extra"])

    def _agregar(self):
        texto = " ".join(self.entrada.text().split())
        if not texto:
            return
        if motor.patron_usuario(texto) is None:
            QMessageBox.warning(self, "Palabras clave", "Escribe al menos una letra o número.")
            return
        self.config["extra"][texto.lower()] = self.peso.currentData()
        self.entrada.clear()
        self._llenar()

    def _paquete(self, nombre):
        nuevas = {k: p for k, p in PAQUETES[nombre].items() if k not in self.config["extra"]}
        self.config["extra"].update(nuevas)
        self._llenar()
        QMessageBox.information(self, "Palabras clave",
                                f"Se agregaron {len(nuevas)} palabras de “{nombre}”.\n"
                                "Puedes cambiar su importancia o quitar las que no digas.")

    def _quitar(self):
        filas = sorted({i.row() for i in self.tabla.selectedIndexes()}, reverse=True)
        for f in filas:
            self.config["extra"].pop(self.tabla.item(f, 0).text(), None)
        self._llenar()

    def _ver_incluidas(self):
        d = QDialog(self)
        d.setWindowTitle("Palabras incluidas")
        d.resize(520, 520)
        lay = QVBoxLayout(d)
        txt = QTextBrowser()

        def lista(dic):
            return ", ".join(k.replace("\\w*", "*").replace("+", "").replace("[ae]", "a")
                             for k in dic)
        txt.setHtml("<p>Vienen con la app (español de México). Las tuyas se <b>suman</b> a estas.</p>"
                    f"<h4>Emoción, risa y momentos técnicos</h4><p>{lista(motor.PALABRAS_CLAVE)}</p>"
                    f"<h4>Groserías</h4><p>{lista(motor.GROSERIAS)}</p>")
        lay.addWidget(txt)
        d.exec()

    def _guardar(self):
        self.config["groserias"] = self.groserias.isChecked()
        guardar(self.ajustes, self.config)
        self.accept()
