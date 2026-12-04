"""Controles comunes: teclado, mandos y paneles arcade.

Todo se guarda con los nombres del RetroPad (a, b, x, y, l, r...), y de ahí se
generan los controles del menú, de RetroArch y de Nintendo 64.

Cada control físico se escribe así:
    teclado   "z", "left shift"     nombre de tecla de SDL
    botón     "b3"
    cruceta   "h0up"
    eje       "a1-"
"""
import base64
import configparser
import ctypes
import io
import json
import os
import select
import struct
import subprocess
import threading
import time
from pathlib import Path

# Los botones se nombran por posición, no por la letra impresa en el mando.
os.environ.setdefault("SDL_GAMECONTROLLER_USE_BUTTON_LABELS", "0")

import pygame

BASE = Path(__file__).resolve().parent
ARCHIVO = BASE / "controles.json"
DIRECCIONES = ("arriba", "abajo", "izquierda", "derecha")
ACCIONES = DIRECCIONES + ("y", "x", "l", "l2", "b", "a", "r", "r2", "select", "start", "salir")
REPETIR_TRAS, REPETIR_CADA = 0.35, 0.10
UMBRAL = 0.5

NOMBRES_MANDO = {
    "arriba": "Arriba", "abajo": "Abajo", "izquierda": "Izquierda", "derecha": "Derecha",
    "b": "Botón de abajo  (✕ o A)", "a": "Botón derecho  (○ o B)",
    "y": "Botón izquierdo  (□ o X)", "x": "Botón de arriba  (△ o Y)",
    "l": "L1", "r": "R1", "l2": "L2", "r2": "R2",
    "select": "Select", "start": "Start", "salir": "Volver al menú",
}
NOMBRES_ARCADE = dict(
    NOMBRES_MANDO, arriba="Palanca arriba", abajo="Palanca abajo",
    izquierda="Palanca izquierda", derecha="Palanca derecha",
    y="Botón 1", x="Botón 2", l="Botón 3", l2="Botón 4",
    b="Botón 5", a="Botón 6", r="Botón 7", r2="Botón 8", select="Moneda",
    salir="Botón de SALIR del juego")

TECLADO_1 = {"arriba": "up", "abajo": "down", "izquierda": "left", "derecha": "right",
             "b": "z", "a": "x", "y": "a", "x": "s", "l": "q", "r": "w", "l2": "e", "r2": "r",
             "select": "backspace", "start": "return", "salir": "escape"}
# Teclas que envían las placas arcade que se hacen pasar por teclado (I-PAC y similares)
PLACA = [
    {"arriba": "up", "abajo": "down", "izquierda": "left", "derecha": "right",
     "y": "left ctrl", "x": "left alt", "l": "space", "l2": "c",
     "b": "left shift", "a": "z", "r": "x", "r2": "v",
     "select": "5", "start": "1", "salir": "escape"},
    {"arriba": "r", "abajo": "f", "izquierda": "d", "derecha": "g",
     "y": "a", "x": "s", "l": "q", "l2": "j", "b": "w", "a": "i", "r": "k", "r2": "l",
     "select": "6", "start": "2"},
]
# Siempre funcionan en el menú, para no quedarse nunca sin controles
TECLAS_FIJAS = {"up": "arriba", "down": "abajo", "left": "izquierda", "right": "derecha",
                "return": "start", "enter": "start", "escape": "salir", "f": "y", "c": "x"}

# nombre SDL: (nombre en RetroArch, código SDL 1.2 que usa mupen64plus, texto en pantalla)
TECLAS = {
    "up": ("up", 273, "↑"), "down": ("down", 274, "↓"),
    "left": ("left", 276, "←"), "right": ("right", 275, "→"),
    "return": ("enter", 13, "Enter"), "escape": ("escape", 27, "Esc"),
    "backspace": ("backspace", 8, "Retroceso"), "space": ("space", 32, "Espacio"),
    "tab": ("tab", 9, "Tab"), "delete": ("del", 127, "Supr"), "insert": ("insert", 277, "Insert"),
    "home": ("home", 278, "Inicio"), "end": ("end", 279, "Fin"),
    "page up": ("pageup", 280, "Re Pág"), "page down": ("pagedown", 281, "Av Pág"),
    "left shift": ("shift", 304, "Mayús izq."), "right shift": ("rshift", 303, "Mayús der."),
    "left ctrl": ("ctrl", 306, "Ctrl izq."), "right ctrl": ("rctrl", 305, "Ctrl der."),
    "left alt": ("alt", 308, "Alt izq."), "right alt": ("ralt", 307, "Alt der."),
    "enter": ("kp_enter", 271, "Enter num."),
    ",": ("comma", 44, ","), ".": ("period", 46, "."), "-": ("minus", 45, "-"),
}
TECLAS.update({c: (c, ord(c), c.upper()) for c in "abcdefghijklmnopqrstuvwxyz"})
TECLAS.update({c: (f"num{c}", ord(c), c) for c in "0123456789"})
TECLAS.update({f"[{n}]": (f"keypad{n}", 256 + n, f"Num {n}") for n in range(10)})

# Atajos de los emuladores que saltan al pulsar letras sin querer
ATAJOS_RETROARCH = (
    "toggle_fast_forward hold_fast_forward toggle_slowmotion hold_slowmotion rewind "
    "toggle_fullscreen shader_next shader_prev shader_toggle pause_toggle "
    "frame_advance reset cheat_index_plus cheat_index_minus cheat_toggle "
    "netplay_game_watch netplay_player_chat netplay_ping_toggle netplay_fade_chat_toggle "
    "recording_toggle streaming_toggle runahead_toggle preempt_toggle game_focus_toggle "
    "fps_toggle ai_service turbo_fire_toggle").split()
ATAJOS_N64 = ["Pause", "Mute", "Increase Volume", "Decrease Volume", "Fast Forward",
              "Speed Limiter Toggle", "Frame Advance", "Gameshark", "Reset", "Speed Down",
              "Speed Up"] + [f"Slot {n}" for n in range(10)]


def escribir(ruta, texto):
    """Guarda de una vez, para que un apagón no deje el archivo a medias."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    temporal.write_text(texto, encoding="utf-8")
    temporal.replace(ruta)


def nombre_tecla(codigo):
    """Nombre de la tecla, o None si los emuladores no la admiten."""
    nombre = pygame.key.name(codigo)
    return nombre if nombre in TECLAS else None


def etiqueta(control):
    """Texto corto para mostrar un control físico."""
    if not control:
        return "—"
    if control in TECLAS:
        return TECLAS[control][2]
    tipo, resto = control[0], control[1:]
    if tipo == "b":
        return f"Botón {int(resto) + 1}"
    if tipo == "h":
        return "Cruceta " + {"up": "↑", "down": "↓", "left": "←", "right": "→"}[resto[1:]]
    return f"Eje {int(resto[:-1]) + 1} {'+' if resto[-1] == '+' else '−'}"


def traducir_sdl(mapeo):
    """Pasa un mapeo de mando de SDL a nuestros nombres: (botones, ejes)."""
    equivalencias = {
        "a": "b", "b": "a", "x": "y", "y": "x", "back": "select", "start": "start",
        "leftshoulder": "l", "rightshoulder": "r", "lefttrigger": "l2",
        "righttrigger": "r2", "dpup": "arriba", "dpdown": "abajo",
        "dpleft": "izquierda", "dpright": "derecha"}
    hats = {"1": "up", "2": "right", "4": "down", "8": "left"}
    mapa, ejes = {}, {}
    for sdl, valor in mapeo.items():
        invertido = valor.endswith("~")
        valor = valor.rstrip("~")
        signo = "+"
        if valor[0] in "+-":
            signo, valor = valor[0], valor[1:]
        if sdl in ("leftx", "lefty", "rightx", "righty") and valor[0] == "a":
            ejes[{"leftx": "lx", "lefty": "ly", "rightx": "rx", "righty": "ry"}[sdl]] = int(valor[1:])
        elif sdl in equivalencias:
            if valor[0] == "h":
                hat, mascara = valor[1:].split(".")
                valor = f"h{hat}{hats[mascara]}"
            elif valor[0] == "a":
                valor += "-" if invertido else signo
            mapa[equivalencias[sdl]] = valor
    return mapa, ejes


def mapa_automatico(joy, indice):
    """Mapa inicial: el que SDL conoce para ese modelo o, si no, uno genérico."""
    mapa, ejes = {}, {}
    try:
        from pygame._sdl2 import controller
        controller.init()
        if controller.is_controller(indice):
            c = controller.Controller(indice)
            conocido = c.get_mapping()
            mapa, ejes = traducir_sdl(conocido)
    except (ImportError, pygame.error, KeyError, ValueError, IndexError):
        mapa, ejes = {}, {}
    conocido = bool(mapa)
    if not mapa:
        n = joy.get_numbuttons()
        orden = ["b", "a", "y", "x", "l", "r"]
        orden += ["l2", "r2", "select", "start"] if n >= 10 else ["select", "start"]
        mapa = {accion: f"b{i}" for i, accion in enumerate(orden) if i < n}
    if "arriba" not in mapa:
        if joy.get_numhats():
            mapa.update(arriba="h0up", abajo="h0down", izquierda="h0left", derecha="h0right")
            if not ejes and joy.get_numaxes() >= 2:
                ejes = {"lx": 0, "ly": 1}
        elif joy.get_numaxes() >= 2:
            mapa.update(arriba="a1-", abajo="a1+", izquierda="a0-", derecha="a0+")
    return {"mapa": mapa, "ejes": ejes, "conocido": conocido}


class Mando:
    def __init__(self, joy, indice, config):
        self.joy, self.indice = joy, indice
        self.id, self.guid, self.nombre = joy.get_instance_id(), joy.get_guid(), joy.get_name()
        self.automatico = mapa_automatico(joy, indice)
        self.nuevo = self.guid not in config["mandos"]
        if self.nuevo:
            # Sin sticks ni gatillos analógicos, casi seguro que es un panel arcade
            aspecto = "mando" if len(self.automatico["ejes"]) == 4 else "arcade"
            config["mandos"][self.guid] = dict(self.automatico, nombre=self.nombre, aspecto=aspecto)
        self.perfil = config["mandos"][self.guid]

    def valor(self, control):
        """¿Está pulsado ese control?"""
        try:
            tipo = control[0]
            if tipo == "b":
                return bool(self.joy.get_button(int(control[1:])))
            if tipo == "h":
                x, y = self.joy.get_hat(int(control[1]))
                return {"up": y > 0, "down": y < 0, "left": x < 0, "right": x > 0}[control[2:]]
            v = self.joy.get_axis(int(control[1:-1]))
            return v > UMBRAL if control[-1] == "+" else v < -UMBRAL
        except (pygame.error, ValueError):  # desconectado, o perfil de otro modelo
            return False

    def eje(self, nombre):
        numero = self.perfil["ejes"].get(nombre)
        if numero is None or numero >= self.joy.get_numaxes():
            return 0.0
        return self.joy.get_axis(numero)

    def activas(self):
        activas = {a for a, c in self.perfil["mapa"].items() if c and self.valor(c)}
        x, y = self.eje("lx"), self.eje("ly")
        if max(abs(x), abs(y)) > UMBRAL:
            if abs(x) > abs(y):
                activas.add("derecha" if x > 0 else "izquierda")
            else:
                activas.add("abajo" if y > 0 else "arriba")
        if {"select", "start"} <= activas:
            activas.add("salir")
        return activas

    def reposo(self):
        return [self.joy.get_axis(i) for i in range(self.joy.get_numaxes())]

    def pulsados(self, reposo):
        """Todos los controles físicos pulsados ahora, estén asignados o no."""
        lista = [f"b{i}" for i in range(self.joy.get_numbuttons()) if self.joy.get_button(i)]
        for i in range(self.joy.get_numhats()):
            lista += [f"h{i}{d}" for d in ("up", "down", "left", "right") if self.valor(f"h{i}{d}")]
        for i, inicio in enumerate(reposo):
            v = self.joy.get_axis(i)
            if abs(v) > 0.6 and abs(v - inicio) > 0.6:
                lista.append(f"a{i}{'+' if v > 0 else '-'}")
        return lista


class Entradas:
    """Convierte teclado y mandos en acciones del RetroPad."""

    def __init__(self):
        self.config = {"teclados": [dict(TECLADO_1), {}], "mandos": {},
                       "aspecto_teclados": ["mando", "arcade"]}
        try:
            self.config.update(json.loads(ARCHIVO.read_text(encoding="utf-8")))
        except FileNotFoundError:
            pass
        except ValueError:
            ARCHIVO.replace(ARCHIVO.with_suffix(".dañado"))
        self.mandos, self.teclas = [], set()
        self.nuevos = []  # mandos recién conectados que aún no se han configurado
        self._previas = {}  # acciones activas de cada mando en el fotograma anterior
        self._direccion, self._proxima = None, 0

    def guardar(self):
        escribir(ARCHIVO, json.dumps(self.config, ensure_ascii=False, indent=2))

    def accion_de_tecla(self, nombre):
        for mapa in self.config["teclados"]:
            for accion, tecla in mapa.items():
                if tecla == nombre:
                    return accion
        return TECLAS_FIJAS.get(nombre)

    def teclado_activas(self, jugador):
        return {a for a, t in self.config["teclados"][jugador].items() if t in self.teclas}

    def activas(self):
        """Acciones pulsadas ahora mismo en cualquier dispositivo."""
        todas = {self.accion_de_tecla(t) for t in self.teclas} - {None}
        for m in self.mandos:
            todas |= m.activas()
        return todas

    def procesar(self, eventos):
        """Devuelve las acciones que se acaban de pulsar, con repetición en las direcciones."""
        nuevas, ahora = [], time.monotonic()
        for e in eventos:
            if e.type == pygame.JOYDEVICEADDED:
                joy = pygame.joystick.Joystick(e.device_index)
                if all(m.id != joy.get_instance_id() for m in self.mandos):
                    m = Mando(joy, e.device_index, self.config)
                    self.mandos.append(m)
                    self._previas[m.id] = m.activas()
                    if m.nuevo:
                        self.nuevos.append(m)
            elif e.type == pygame.JOYDEVICEREMOVED:
                self.mandos = [m for m in self.mandos if m.id != e.instance_id]
                self._previas.pop(e.instance_id, None)
            elif e.type == pygame.KEYDOWN:
                nombre = pygame.key.name(e.key)
                if nombre not in self.teclas:
                    self.teclas.add(nombre)
                    accion = self.accion_de_tecla(nombre)
                    if accion:
                        nuevas.append(accion)
            elif e.type == pygame.KEYUP:
                self.teclas.discard(pygame.key.name(e.key))
            elif e.type == pygame.WINDOWFOCUSLOST:
                self.teclas.clear()

        activas = {self.accion_de_tecla(t) for t in self.teclas} - {None}
        for m in self.mandos:
            suyas = m.activas()
            recientes = suyas - self._previas.get(m.id, set())
            # Select + Start es solo «volver al menú»
            nuevas += ["salir"] if "salir" in recientes else [a for a in ACCIONES if a in recientes]
            self._previas[m.id] = suyas
            activas |= suyas

        pulsadas = [a for a in nuevas if a in DIRECCIONES]
        if pulsadas:
            self._direccion, self._proxima = pulsadas[-1], ahora + REPETIR_TRAS
        elif self._direccion not in activas:
            self._direccion = None
        elif ahora >= self._proxima:
            self._proxima = ahora + REPETIR_CADA
            nuevas.append(self._direccion)
        return nuevas


# ---------- emuladores ----------
def config_retroarch(entradas):
    """Controles de los cuatro jugadores en el formato de RetroArch."""
    nombres = {"arriba": "up", "abajo": "down", "izquierda": "left", "derecha": "right"}
    salida = ["# Archivo generado por el menú: cámbialo desde el apartado Controles."]
    for j in range(4):
        teclado = entradas.config["teclados"][j] if j < 2 else {}
        mando = entradas.mandos[j] if j < len(entradas.mandos) else None
        pref = f"input_player{j + 1}_"
        for accion in ACCIONES[:-1]:
            nombre = pref + nombres.get(accion, accion)
            tecla = teclado.get(accion)
            control = (mando.perfil["mapa"].get(accion) if mando else None) or ""
            boton = control[1:] if control[:1] == "b" else control if control[:1] == "h" else "nul"
            eje = control[-1] + control[1:-1] if control[:1] == "a" else "nul"
            salida.append(f'{nombre} = "{TECLAS[tecla][0] if tecla in TECLAS else "nul"}"')
            if mando:
                salida += [f'{nombre}_btn = "{boton}"', f'{nombre}_axis = "{eje}"']
        if mando:
            salida += [f'{pref}joypad_index = "{mando.indice}"', f'{pref}analog_dpad_mode = "1"']
            for nuestro, suyo in (("lx", "l_x"), ("ly", "l_y"), ("rx", "r_x"), ("ry", "r_y")):
                n = mando.perfil["ejes"].get(nuestro)
                for signo, texto in (("+", "plus"), ("-", "minus")):
                    valor = "nul" if n is None else f"{signo}{n}"
                    salida.append(f'{pref}{suyo}_{texto}_axis = "{valor}"')
    tecla = entradas.config["teclados"][0].get("salir", "escape")
    salida.append(f'input_exit_emulator = "{TECLAS.get(tecla, TECLAS["escape"])[0]}"')
    control = (entradas.mandos[0].perfil["mapa"].get("salir") if entradas.mandos else None) or ""
    if control[:1] in ("b", "h"):
        salida.append(f'input_exit_emulator_btn = "{control[1:] if control[0] == "b" else control}"')
    elif control:
        salida.append(f'input_exit_emulator_axis = "{control[-1]}{control[1:-1]}"')
    salida += [f'input_{a} = "nul"' for a in ATAJOS_RETROARCH]
    return "\n".join(salida) + "\n"


def _n64(control):
    """Control físico en el formato de mupen64plus."""
    if control in TECLAS:
        return f"key({TECLAS[control][1]})"
    if control[0] == "b":
        return f"button({control[1:]})"
    if control[0] == "h":
        return f"hat({control[1]} {control[2:].capitalize()})"
    return f"axis({control[1:]})"


def _n64_par(menos, mas):
    """Un eje de N64 a partir de dos controles del mismo tipo."""
    if not menos or not mas:
        return ""
    a, b = _n64(menos), _n64(mas)
    tipo = a.split("(")[0]
    if tipo != b.split("(")[0]:
        return ""
    if tipo == "hat":
        if menos[1] != mas[1]:
            return ""
        return f"hat({menos[1]} {menos[2:].capitalize()} {mas[2:].capitalize()})"
    return f"{tipo}({a[len(tipo) + 1:-1]},{b[len(tipo) + 1:-1]})"


BOTONES_N64 = {  # botón de N64: acciones que lo pulsan, por orden de preferencia
    "Start": ["start"], "A Button": ["b"], "B Button": ["y"], "Z Trig": ["l", "l2"],
    "R Trig": ["r"], "L Trig": ["select"], "C Button D": ["a"], "C Button L": ["x"],
    "C Button R": ["r2"], "C Button U": [],
}


def config_n64(entradas):
    """mupen64plus.cfg completo: lo que no aparece usa los valores del emulador."""
    salida = ["[CoreEvents]", "Version = 1.000000"]
    tecla = entradas.config["teclados"][0].get("salir", "escape")
    salida.append(f"Kbd Mapping Stop = {TECLAS.get(tecla, TECLAS['escape'])[1]}")
    salida += [f"Kbd Mapping {a} = 0" for a in ATAJOS_N64]
    parar = []
    for m in entradas.mandos:
        mapa = m.perfil["mapa"]
        botones = [mapa.get(a) or "" for a in ("select", "start")]
        if all(b[:1] == "b" for b in botones):
            parar.append(f"J{m.indice}B{botones[0][1:]}/B{botones[1][1:]}")
        if (mapa.get("salir") or "")[:1] == "b":
            parar.append(f"J{m.indice}B{mapa['salir'][1:]}")
    salida.append(f'Joy Mapping Stop = "{",".join(parar)}"')

    for j in range(4):
        teclado = entradas.config["teclados"][j] if j < 2 else {}
        mando = entradas.mandos[j] if j < len(entradas.mandos) else None
        mapa = mando.perfil["mapa"] if mando else {}
        ejes = mando.perfil["ejes"] if mando else {}
        conectado = bool(mando or any(teclado.values()) or j == 0)
        salida += ["", f"[Input-SDL-Control{j + 1}]", "version = 2.000000", "mode = 0",
                   f"device = {mando.indice if mando else -1}", f"plugged = {conectado}",
                   "plugin = 2", "mouse = False", 'AnalogDeadzone = "4096,4096"',
                   'AnalogPeak = "32768,32768"']
        camaras = {"C Button D": ("ry", "+", "k"), "C Button U": ("ry", "-", "i"),
                   "C Button L": ("rx", "-", "j"), "C Button R": ("rx", "+", "l")}
        for boton, acciones in BOTONES_N64.items():
            partes = {}
            for control in [teclado.get(a) for a in acciones] + [mapa.get(a) for a in acciones]:
                if control:
                    partes.setdefault(_n64(control).split("(")[0], _n64(control))
            if boton in camaras:  # además, stick derecho y teclas I J K L
                eje, signo, tecla = camaras[boton]
                if eje in ejes:
                    partes.setdefault("axis", f"axis({ejes[eje]}{signo})")
                if j == 0 and tecla not in {t for m in entradas.config["teclados"] for t in m.values()}:
                    partes.setdefault("key", f"key({TECLAS[tecla][1]})")
            salida.append(f'{boton} = "{" ".join(partes.values())}"')
        for nombre, stick, menos, mas in (("X Axis", "lx", "izquierda", "derecha"),
                                          ("Y Axis", "ly", "arriba", "abajo")):
            partes = [_n64_par(teclado.get(menos), teclado.get(mas)),
                      _n64_par(mapa.get(menos), mapa.get(mas))]
            if stick in ejes:
                partes = [p for p in partes if not p.startswith("axis")]
                partes.append(f"axis({ejes[stick]}-,{ejes[stick]}+)")
            salida.append(f'{nombre} = "{" ".join(p for p in partes if p)}"')
    return "\n".join(salida) + "\n"


# Teclas cuyo nombre en X11, que es el que usa Dolphin, no es el de SDL
TECLAS_X11 = {
    "up": "Up", "down": "Down", "left": "Left", "right": "Right", "return": "Return",
    "escape": "Escape", "backspace": "BackSpace", "space": "space", "tab": "Tab",
    "delete": "Delete", "insert": "Insert", "home": "Home", "end": "End", "page up": "Prior",
    "page down": "Next", "left shift": "Shift_L", "right shift": "Shift_R",
    "left ctrl": "Control_L", "right ctrl": "Control_R", "left alt": "Alt_L",
    "right alt": "ISO_Level3_Shift", "enter": "KP_Enter", ",": "comma", ".": "period", "-": "minus",
    "[0]": "KP_Insert", "[1]": "KP_End", "[2]": "KP_Down", "[3]": "KP_Next", "[4]": "KP_Left",
    "[5]": "KP_Begin", "[6]": "KP_Right", "[7]": "KP_Home", "[8]": "KP_Up", "[9]": "KP_Prior",
}
TECLADO_X11 = "XInput2/0/Virtual core pointer"


class MandoDolphin:
    """Traduce los botones de SDL a los nombres que Dolphin da a cada mando.

    Dolphin numera los controles leyendo el dispositivo del sistema, así que aquí
    se cuentan igual que él a partir de las capacidades que publica Linux.
    """

    def __init__(self, mando):
        self.prefijo, self.evento, self.codigos = None, "", []
        try:
            with open("/proc/self/maps", encoding="utf-8") as f:
                ruta = next(linea.split()[-1] for linea in f if "libSDL2-2.0" in linea)
            sdl = ctypes.CDLL(ruta)
            sdl.SDL_JoystickPathForIndex.restype = ctypes.c_char_p
            evento = Path((sdl.SDL_JoystickPathForIndex(mando.indice) or b"").decode()).name
            self.leer(Path("/sys/class/input"), evento)
        except (OSError, StopIteration, ValueError, AttributeError):
            pass  # sin datos del sistema, ese mando no se configura en Dolphin

    def leer(self, raiz, evento):
        def bits(nombre):
            palabras = (raiz / evento / "device" / "capabilities" / nombre).read_text().split()
            return {i * 64 + b for i, p in enumerate(reversed(palabras))
                    for b in range(64) if int(p, 16) >> b & 1}

        teclas, ejes = sorted(bits("key")), sorted(bits("abs"))
        nombre = (raiz / evento / "device" / "name").read_text().strip()
        iguales = [e.name for e in sorted(raiz.glob("event*"), key=lambda e: int(e.name[5:]))
                   if (e / "device" / "name").read_text().strip() == nombre]
        # SDL cuenta primero los botones de mando y después las demás teclas
        sdl_botones = [t for t in teclas if t >= 0x120] + [t for t in teclas if t < 0x120]
        self.codigos, self.evento = sdl_botones, evento
        self.botones = [teclas.index(t) for t in sdl_botones]
        self.ejes = [ejes.index(e) for e in ejes if not 0x10 <= e <= 0x17]
        self.cruces = {h: (ejes.index(0x10 + 2 * h), ejes.index(0x11 + 2 * h))
                       for h in range(4) if 0x10 + 2 * h in ejes and 0x11 + 2 * h in ejes}
        self.prefijo = f"evdev/{iguales.index(evento)}/{nombre}"

    def codigo(self, c):
        """Código de Linux de un botón, o None."""
        if c and c[0] == "b" and int(c[1:]) < len(self.codigos):
            return self.codigos[int(c[1:])]
        return None

    def control(self, c):
        if not c or not self.prefijo:
            return None
        try:
            if c[0] == "b":
                nombre = f"Button {self.botones[int(c[1:])]}"
            elif c[0] == "h":
                x, y = list(self.cruces.values())[int(c[1])]
                nombre = {"up": f"Axis {y}-", "down": f"Axis {y}+",
                          "left": f"Axis {x}-", "right": f"Axis {x}+"}[c[2:]]
            else:
                nombre = f"Axis {self.ejes[int(c[1:-1])]}{c[-1]}"
        except (IndexError, KeyError):
            return None
        return f"`{self.prefijo}:{nombre}`"


def _tecla_dolphin(tecla):
    if tecla not in TECLAS:
        return None
    nombre = TECLAS_X11.get(tecla) or tecla.upper()
    return f"`{TECLADO_X11}:{nombre}`"


BOTONES_GC = {  # control de GameCube: acciones que lo pulsan
    "Buttons/A": ["b"], "Buttons/B": ["y"], "Buttons/X": ["a"], "Buttons/Y": ["x"],
    "Buttons/Z": ["select"], "Buttons/Start": ["start"],
    "Triggers/L": ["l", "l2"], "Triggers/R": ["r", "r2"],
    "Triggers/L-Analog": ["l", "l2"], "Triggers/R-Analog": ["r", "r2"],
}


def config_gamecube(entradas):
    """(GCPadNew.ini, jugadores conectados) para Dolphin."""
    mandos = [(m, MandoDolphin(m)) for m in entradas.mandos[:4]]
    usadas = {t for mapa in entradas.config["teclados"] for t in mapa.values()}
    salida, conectados = [], []
    lados = (("Up", "arriba", "y", "-"), ("Down", "abajo", "y", "+"),
             ("Left", "izquierda", "x", "-"), ("Right", "derecha", "x", "+"))
    for j in range(4):
        teclado = entradas.config["teclados"][j] if j < 2 else {}
        mando, dolphin = mandos[j] if j < len(mandos) else (None, None)
        mapa = mando.perfil["mapa"] if mando else {}
        ejes = mando.perfil["ejes"] if mando else {}
        conectados.append(bool(mando or any(teclado.values()) or j == 0))

        def unir(*partes):
            return " | ".join(dict.fromkeys(p for p in partes if p))

        def del_mando(control):
            return dolphin.control(control) if dolphin else None

        salida += [f"[GCPad{j + 1}]", f"Device = {TECLADO_X11}"]
        for boton, acciones in BOTONES_GC.items():
            salida.append(f"{boton} = " + unir(*[_tecla_dolphin(teclado.get(a)) for a in acciones],
                                               *[del_mando(mapa.get(a)) for a in acciones]))
        for (lado, accion, eje, signo), camara in zip(lados, "ikjl"):
            stick = f"a{ejes['l' + eje]}{signo}" if "l" + eje in ejes else None
            # Con stick, la cruceta es la cruceta; sin él, la palanca mueve el stick
            salida.append(f"Main Stick/{lado} = " + unir(
                _tecla_dolphin(teclado.get(accion)), del_mando(stick or mapa.get(accion))))
            salida.append(f"D-Pad/{lado} = " + unir(del_mando(mapa.get(accion)) if stick else None))
            derecho = f"a{ejes['r' + eje]}{signo}" if "r" + eje in ejes else None
            libre = j == 0 and camara not in usadas
            salida.append(f"C-Stick/{lado} = " + unir(_tecla_dolphin(camara) if libre else None,
                                                      del_mando(derecho)))
    return "\n".join(salida) + "\n", conectados


class _Mascara(ctypes.Structure):
    _fields_ = [("dispositivo", ctypes.c_int), ("largo", ctypes.c_int), ("bits", ctypes.c_char_p)]


class _Evento(ctypes.Structure):  # XGenericEventCookie
    _fields_ = [("tipo", ctypes.c_int), ("serie", ctypes.c_ulong), ("enviado", ctypes.c_int),
                ("pantalla", ctypes.c_void_p), ("extension", ctypes.c_int), ("clase", ctypes.c_int),
                ("cookie", ctypes.c_uint), ("datos", ctypes.c_void_p), ("_resto", ctypes.c_long * 24)]


class _Tecla(ctypes.Structure):  # principio de XIRawEvent
    _fields_ = [("tipo", ctypes.c_int), ("serie", ctypes.c_ulong), ("enviado", ctypes.c_int),
                ("pantalla", ctypes.c_void_p), ("extension", ctypes.c_int), ("clase", ctypes.c_int),
                ("hora", ctypes.c_ulong), ("dispositivo", ctypes.c_int), ("origen", ctypes.c_int),
                ("codigo", ctypes.c_int)]


class TeclasX11:
    """Mira si hay teclas pulsadas mientras el juego está delante (ventanas X11)."""

    TECLA_PULSADA = 13  # XI_RawKeyPress

    def __init__(self, nombres):
        x = self.x = ctypes.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XStringToKeysym.restype = ctypes.c_ulong
        x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        x.XKeysymToKeycode.restype = ctypes.c_ubyte
        x.XQueryKeymap.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        self.pantalla = x.XOpenDisplay(None)
        if not self.pantalla:
            raise OSError("no hay pantalla X11")
        self.codigos = [x.XKeysymToKeycode(self.pantalla, x.XStringToKeysym(
            (TECLAS_X11.get(n) or n).encode())) for n in nombres]
        self.xi = None
        try:
            self.escuchar()
        except (OSError, AttributeError):
            pass  # sin avisos: se sigue mirando cada poco qué teclas están pulsadas

    def escuchar(self):
        """Pide un aviso por cada tecla: un toque corto no se pierde aunque el ordenador vaya justo."""
        x, xi = self.x, ctypes.CDLL("libXi.so.6")
        for f in (x.XDefaultRootWindow, x.XPending, x.XSync, x.XNextEvent, x.XGetEventData,
                  x.XFreeEventData, x.XQueryExtension, xi.XISelectEvents, xi.XIQueryVersion):
            f.argtypes = None
        x.XDefaultRootWindow.restype = ctypes.c_ulong
        p, codigo, nada = ctypes.c_void_p(self.pantalla), ctypes.c_int(), ctypes.c_int()
        mayor, menor = ctypes.c_int(2), ctypes.c_int(2)
        if (not x.XQueryExtension(p, b"XInputExtension", ctypes.byref(codigo), ctypes.byref(nada), ctypes.byref(nada))
                or xi.XIQueryVersion(p, ctypes.byref(mayor), ctypes.byref(menor))):
            return
        bits = bytes([0, 1 << (self.TECLA_PULSADA - 8)])
        mascara = _Mascara(1, len(bits), bits)  # 1: todos los teclados
        if xi.XISelectEvents(p, ctypes.c_ulong(x.XDefaultRootWindow(p)), ctypes.byref(mascara), 1) == 0:
            x.XSync(p, 0)
            self.xi = codigo.value

    def avisada(self):
        """Si ha llegado el aviso de alguna de las teclas desde la última vez."""
        encontrada, p, e = False, ctypes.c_void_p(self.pantalla), _Evento()
        while self.xi is not None and self.x.XPending(p):
            self.x.XNextEvent(p, ctypes.byref(e))
            if e.tipo == 35 and e.extension == self.xi and self.x.XGetEventData(p, ctypes.byref(e)):
                if e.clase == self.TECLA_PULSADA:
                    codigo = ctypes.cast(e.datos, ctypes.POINTER(_Tecla)).contents.codigo
                    encontrada = encontrada or codigo in self.codigos
                self.x.XFreeEventData(p, ctypes.byref(e))
        return encontrada

    def pulsada(self):
        mapa = ctypes.create_string_buffer(32)
        self.x.XQueryKeymap(self.pantalla, mapa)
        return any(c and mapa.raw[c // 8] >> (c % 8) & 1 for c in self.codigos)

    def cerrar(self):
        self.x.XCloseDisplay(self.pantalla)


class Salida(threading.Thread):
    """Cierra el juego con el botón de salir, sea cual sea el emulador.

    Vale el botón «Volver al menú» o Select + Start de cualquier mando, leídos
    directamente del sistema, y la tecla de salir. Con `total`, el emulador no sabe salir
    solo y se cierra al momento. Si no, se le deja un margen para que lo haga él.
    Hay que crearlo antes de cerrar pygame.
    """
    MARGEN = 1.5

    def __init__(self, entradas, total=False, carpeta=Path("/dev/input")):
        super().__init__(daemon=True)
        self.proceso, self.total, self.combos = None, total, {}
        for m in entradas.mandos:
            dolphin, mapa = MandoDolphin(m), m.perfil["mapa"]
            combos = [{dolphin.codigo(mapa.get("select")), dolphin.codigo(mapa.get("start"))},
                      {dolphin.codigo(mapa.get("salir"))}]
            combos = [c for c in combos if None not in c]
            if combos:
                self.combos[carpeta / dolphin.evento] = combos
        mapa = entradas.config["teclados"][0]
        self.teclas = {mapa.get("salir") or "escape"}
        if "escape" not in {t for m in entradas.config["teclados"] for t in m.values()}:
            self.teclas.add("escape")  # libre: sigue sirviendo para salir

    def vigilar(self, proceso):
        self.proceso = proceso
        self.start()

    def cerrar_juego(self):
        if not self.total:
            try:
                self.proceso.wait(self.MARGEN)
                return
            except subprocess.TimeoutExpired:
                pass
        self.proceso.terminate()
        try:
            self.proceso.wait(5)
        except subprocess.TimeoutExpired:
            self.proceso.kill()  # colgado: que la máquina no se quede bloqueada

    def run(self):
        evento, abiertos, teclado = struct.Struct("llHHi"), {}, None
        for ruta, combos in self.combos.items():
            try:
                abiertos[os.open(ruta, os.O_RDONLY | os.O_NONBLOCK)] = (combos, set())
            except OSError:
                pass
        try:
            teclado = TeclasX11(self.teclas)
        except OSError:
            pass
        soltada, salir = False, False
        while (abiertos or teclado) and not salir and self.proceso.poll() is None:
            for fd in select.select(list(abiertos), [], [], 0.04 if teclado else 0.5)[0]:
                combos, pulsados = abiertos[fd]
                try:
                    datos = os.read(fd, evento.size * 64)
                except OSError:
                    datos = b""
                if not datos:  # desconectado
                    os.close(fd)
                    del abiertos[fd]
                    continue
                for *_, tipo, codigo, valor in evento.iter_unpack(datos[:len(datos) // evento.size * evento.size]):
                    if tipo == 1:
                        (pulsados.add if valor else pulsados.discard)(codigo)
                        salir = salir or any(c <= pulsados for c in combos)
            if teclado:
                # Si la tecla ya venía pulsada del menú, primero hay que soltarla
                pulsada = teclado.pulsada()
                salir = salir or ((teclado.avisada() or pulsada) and soltada)
                soltada = soltada or not pulsada
        for fd in abiertos:
            os.close(fd)
        if teclado:
            teclado.cerrar()
        if salir:
            self.cerrar_juego()


def ajustar_ini(ruta, cambios, quitar=(), final=""):
    """Cambia solo esos valores de un .ini y respeta el resto.

    `final` sustituye a las secciones de `quitar`; puede repetir claves.
    """
    ini = configparser.ConfigParser(interpolation=None, strict=False)
    ini.optionxform = str
    try:
        ini.read(ruta, encoding="utf-8")
    except configparser.Error:
        pass  # dañado: Dolphin repone el resto con sus valores
    for seccion, valores in cambios.items():
        if not ini.has_section(seccion):
            ini.add_section(seccion)
        for clave, valor in valores.items():
            ini.set(seccion, clave, str(valor))
    for seccion in quitar:
        ini.remove_section(seccion)
    texto = io.StringIO()
    ini.write(texto)
    escribir(ruta, texto.getvalue() + final)


def escribir_gamecube(entradas):
    carpeta = BASE / "config" / "gamecube" / "Config"
    mandos, conectados = config_gamecube(entradas)
    escribir(carpeta / "GCPadNew.ini", mandos)
    ajustar_ini(carpeta / "Dolphin.ini", {
        "Core": {f"SIDevice{j}": 6 if c else 0 for j, c in enumerate(conectados)},
        # Sin enviar estadísticas de uso ni preguntar por ellas a mitad de una partida
        "Analytics": {"Enabled": False, "PermissionAsked": True}})


# ---------- PlayStation 2 ----------
BASE_MANDOS_PS2 = Path("/usr/share/PCSX2/resources/game_controller_db.txt")
TECLAS_QT = {  # las que Qt llama de otra forma; no distingue izquierda y derecha
    "return": "Return", "enter": "NumpadReturn", "escape": "Escape", "page up": "PageUp",
    "page down": "PageDown", "left shift": "Shift", "right shift": "Shift", "left ctrl": "Control",
    "right ctrl": "Control", "left alt": "Alt", "right alt": "AltGr", ",": "Comma",
    ".": "Period", "-": "Minus"}
TECLAS_QT.update({f"[{n}]": f"Numpad{n}" for n in range(10)})
BOTONES_SDL = {
    "b": "FaceSouth", "a": "FaceEast", "y": "FaceWest", "x": "FaceNorth", "select": "Back",
    "start": "Start", "l": "LeftShoulder", "r": "RightShoulder", "l2": "+LeftTrigger",
    "r2": "+RightTrigger", "arriba": "DPadUp", "abajo": "DPadDown", "izquierda": "DPadLeft",
    "derecha": "DPadRight"}
BOTONES_PS2 = {"Cross": "b", "Circle": "a", "Square": "y", "Triangle": "x", "Select": "select",
               "Start": "start", "L1": "l", "R1": "r", "L2": "l2", "R2": "r2"}


def version_bios(ruta):
    """(región, versión) de una BIOS de PS2, o None si el archivo no lo es.

    La BIOS lleva un índice de entradas de 16 bytes: nombre, 2 bytes y tamaño.
    """
    datos = ruta.read_bytes()
    entrada = inicio = datos.find(b"RESET\0\0\0\0\0")
    posicion = 0
    while 0 <= inicio and entrada + 16 <= len(datos) and datos[entrada]:
        nombre, _, tam = struct.unpack_from("<10sHI", datos, entrada)
        if nombre.rstrip(b"\0") == b"ROMVER":
            texto = datos[posicion:posicion + 14].decode("ascii", "replace")  # p. ej. 0200EC20040614
            return (texto[4], int(texto[:4])) if texto[:4].isdigit() else None
        posicion += (tam + 15) & ~15
        entrada += 16
    return None


def bios_ps2(nombre_juego=""):
    """La BIOS de PS2 más adecuada para el juego, o None si no hay ninguna."""
    lista = []
    for f in sorted((BASE / "bios").glob("*")):
        if f.is_file() and f.suffix.lower() in (".bin", ".rom0") and 4 * 2**20 <= f.stat().st_size <= 8 * 2**20:
            version = version_bios(f)
            if version:
                lista.append((f, *version))
    region = next((letra for letra, zonas in (
        ("A", ("USA",)), ("E", ("Europe", "Spain", "France", "Germany", "Italy", "PAL")), ("J", ("Japan", "NTSC-J")))
        if any(z.lower() in nombre_juego.lower() for z in zonas)), None)
    # Primero la región del juego; después la más moderna
    return max(lista, key=lambda b: (b[1] == region, b[2]), default=(None,))[0]


class MandoPCSX2:
    """Nombres que PCSX2 da a los botones: por posición si conoce el modelo, o por número."""

    def __init__(self, mando):
        self.prefijo = f"SDL-{mando.indice}/"
        botones, ejes = self.de_la_lista(mando.guid)
        if not botones and mando.automatico["conocido"]:
            botones, ejes = mando.automatico["mapa"], mando.automatico["ejes"]
        self.nombres = {control: BOTONES_SDL[accion] for accion, control in botones.items()}
        for eje, n in ejes.items():
            nombre = {"l": "Left", "r": "Right"}[eje[0]] + eje[1].upper()
            self.nombres.update({f"a{n}+": f"+{nombre}", f"a{n}-": f"-{nombre}"})

    @staticmethod
    def de_la_lista(guid):
        """PCSX2 trae su propia lista de mandos, que manda sobre la de SDL."""
        guid = guid[:4] + "0000" + guid[8:]  # la lista no lleva la suma de comprobación
        try:
            with open(BASE_MANDOS_PS2, encoding="utf-8", errors="replace") as f:
                for linea in f:
                    if linea.startswith(guid) and "platform:Linux" in linea:
                        campos = [c.split(":", 1) for c in linea.strip().split(",")[2:] if ":" in c]
                        return traducir_sdl({k: v for k, v in campos if k != "platform" and v})
        except (OSError, ValueError, KeyError):
            pass
        return {}, {}

    def control(self, c):
        if not c:
            return None
        if c in self.nombres:
            return self.prefijo + self.nombres[c]
        if c[0] == "b":
            return f"{self.prefijo}JoyButton{c[1:]}"
        if c[0] == "h":
            lado = {"up": "North", "down": "South", "left": "West", "right": "East"}[c[2:]]
            return f"{self.prefijo}Hat{c[1]}{lado}"
        return f"{self.prefijo}{c[-1]}JoyAxis{c[1:-1]}"


def config_ps2(entradas):
    """Secciones de mandos y atajos de PCSX2.ini."""
    usadas = {t for mapa in entradas.config["teclados"] for t in mapa.values()}
    salida = []
    for j in range(2):
        teclado = entradas.config["teclados"][j]
        mando = entradas.mandos[j] if j < len(entradas.mandos) else None
        traductor = MandoPCSX2(mando) if mando else None
        mapa = mando.perfil["mapa"] if mando else {}
        ejes = mando.perfil["ejes"] if mando else {}
        salida.append(f"[Pad{j + 1}]")
        if not (mando or any(teclado.values())):
            salida += ["Type = None", ""]
            continue
        salida += ["Type = DualShock2", "Deadzone = 0", "AxisScale = 1.33"]

        def tecla(t):
            return f"Keyboard/{TECLAS_QT.get(t) or t.title()}" if t in TECLAS else None

        def poner(boton, *controles):  # una línea por cada control que vale
            salida.extend(f"{boton} = {c}" for c in dict.fromkeys(controles) if c)

        for boton, accion in BOTONES_PS2.items():
            poner(boton, tecla(teclado.get(accion)), traductor and traductor.control(mapa.get(accion)))
        for lado, accion, eje, signo, camara in (("Up", "arriba", "y", "-", "i"), ("Down", "abajo", "y", "+", "k"),
                                                 ("Left", "izquierda", "x", "-", "j"), ("Right", "derecha", "x", "+", "l")):
            directo = traductor and traductor.control(mapa.get(accion))
            stick = f"a{ejes['l' + eje]}{signo}" if "l" + eje in ejes else None
            derecho = f"a{ejes['r' + eje]}{signo}" if "r" + eje in ejes else None
            poner(lado, tecla(teclado.get(accion)), directo)
            # Sin stick, la palanca o las flechas mueven a la vez la cruceta y el stick
            poner("L" + lado, tecla(teclado.get(accion)),
                  traductor.control(stick) if stick else directo)
            poner("R" + lado, tecla(camara) if j == 0 and camara not in usadas else None,
                  traductor and traductor.control(derecho))
        salida.append("")
    salida += ["[Hotkeys]", "SaveStateToSlot = Keyboard/F1", "LoadStateFromSlot = Keyboard/F3", ""]
    return "\n".join(salida)


def geometria_qt(ancho, alto):
    """Una ventana que ocupa toda la pantalla, en el formato en que Qt las guarda."""
    zona = (0, 0, ancho - 1, alto - 1)
    datos = struct.pack(">IHH4i4iiBBi4i", 0x1D9D0CB, 3, 0, *zona, *zona, 0, 0, 0, ancho, *zona)
    return base64.b64encode(datos).decode()


def escribir_ps2(entradas, nombre_juego):
    ruta, bios = BASE / "config" / "ps2" / "PCSX2" / "inis" / "PCSX2.ini", bios_ps2(nombre_juego)
    ventana = {}
    if pygame.display.get_init():
        # PCSX2 dibuja con el tamaño de su última ventana si la pantalla completa llega muy
        # deprisa: se vería en una esquina. Así la ventana ya nace con el tamaño bueno.
        ventana["DisplayWindowGeometry"] = geometria_qt(*pygame.display.get_desktop_sizes()[0])
    ajustar_ini(ruta, {
        "UI": {**ventana, "SettingsVersion": 1, "SetupWizardIncomplete": "false", "ConfirmShutdown": "false",
               "StartFullscreen": "true", "HideMouseCursor": "true"},
        "Folders": {"Bios": BASE / "bios"},
        "Filenames": {"BIOS": bios.name if bios else ""},
        "InputSources": {"Keyboard": "true", "SDL": "true"},
        "AutoUpdater": {"CheckAtStartup": "false"},
    }, quitar=("Pad1", "Pad2", "Hotkeys"), final=config_ps2(entradas))


def escribir_configs(entradas, nombre_juego=""):
    escribir_ps2(entradas, nombre_juego)
    escribir_gamecube(entradas)
    escribir(BASE / "config" / "retroarch-controles.cfg", config_retroarch(entradas))
    escribir(BASE / "config" / "n64" / "mupen64plus.cfg", config_n64(entradas))
