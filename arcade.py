#!/usr/bin/env python3
"""Menú arcade giratorio, manejable con teclado, mando o palanca.

    python3 arcade.py                      en ventana
    python3 arcade.py --pantalla-completa  ocupa toda la pantalla
    python3 arcade.py --maquina            en el ordenador arcade: apaga en vez de cerrarse
"""
import array
import json
import math
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import controles as ctl  # antes que pygame: ajusta cómo se nombran los botones
import pygame
from caratulas import Busqueda, ruta_caratula
from dibujo import (ALTO_MAQ, ANCHO_MAQ, APAGADO, CREMA, DORADO, FONDO, PANTALLA_MAQ, ROJO,
                    icono, lineas, maquina, mezclar, olvidar_fuentes, panel, texto, texto_ajustado)

BASE = Path(__file__).resolve().parent
DATOS = BASE / "datos.json"
ANCHO, ALTO = 1280, 720
FILAS, ALTO_FILA, Y_LISTA = 8, 58, 150
FILAS_CTL, ALTO_CTL, Y_CTL = 10, 49, 128
VERDE, AZUL = (48, 128, 88), (52, 98, 148)
SEGUNDOS_CAPTURA = 7
SEGUNDOS_VIGILAR = 3  # cada cuánto se miran las carpetas de juegos
SEGUNDOS_REPOSO = 40  # sin tocar nada, la rueda gira sola
SALIDA_AUDIO = "@DEFAULT_AUDIO_SINK@"
MAX_CARATULAS = 60  # las que se guardan en memoria (unos 35 MB)


def cargar_sistemas():
    """Lee sistemas.json y busca los juegos de cada carpeta."""
    sistemas = json.loads((BASE / "sistemas.json").read_text(encoding="utf-8"))
    for s in sistemas:
        carpeta = BASE / "roms" / s["carpeta"]
        carpeta.mkdir(parents=True, exist_ok=True)
        s["juegos"] = [
            {"id": f"{s['carpeta']}/{f.relative_to(carpeta)}", "nombre": f.stem.replace("_", " "),
             "ruta": f, "sistema": s}
            for f in sorted(carpeta.rglob("*"), key=lambda f: f.name.lower())
            if f.is_file() and f.suffix.lower() in s["extensiones"]
            and "caratulas" not in f.parts
        ]
    return sistemas


def construir_comando(juego):
    """Sustituye las variables de la plantilla; no pasa por la shell."""
    ancho, alto = ANCHO, ALTO
    if pygame.display.get_init():
        ancho, alto = pygame.display.get_desktop_sizes()[0]
    valores = {"resolucion": f"{ancho}x{alto}", "python": sys.executable, "base": str(BASE),
               "rom": str(juego["ruta"]), "nombre": juego["ruta"].stem,
               "carpeta": str(juego["ruta"].parent)}
    return [parte.format(**valores) for parte in juego["sistema"]["comando"]]


def problema_para_lanzar(juego, comando):
    """Devuelve qué falta instalar, o None si todo está listo."""
    falta = shutil.which(comando[0]) is None
    if "-L" in comando:
        falta = falta or not Path(comando[comando.index("-L") + 1]).exists()
    if falta:
        return f"Falta instalar: {juego['sistema'].get('paquetes', comando[0])}"
    bios = juego["sistema"].get("bios", [])
    if bios and not any((BASE / "bios" / b).is_file() for b in bios):
        return f"Falta la BIOS en la carpeta bios: {' o '.join(bios)}"
    if juego["sistema"].get("bios_ps2") and not ctl.bios_ps2():
        return "Falta la BIOS de PS2 en la carpeta bios: un archivo .bin de 4 MB"
    return None


class Vigilante(threading.Thread):
    """Mira las carpetas de juegos y avisa cuando algo cambia y ya está copiado del todo."""

    def __init__(self):
        super().__init__(daemon=True)
        self.nuevos = None  # lista de sistemas actualizada, lista para recoger
        self.en_pausa = False  # mientras se juega, el disco es para el juego
        self.vista = self.firma()

    @staticmethod
    def firma():
        """Nombre, tamaño y fecha de cada archivo de juegos."""
        archivos = set()
        for f in (BASE / "roms").rglob("*"):
            try:
                if "caratulas" not in f.parts and f.is_file():
                    datos = f.stat()
                    archivos.add((str(f), datos.st_size, datos.st_mtime_ns))
            except OSError:
                pass  # se ha borrado mientras se miraba
        return archivos

    def run(self):
        anterior = self.vista
        while True:
            time.sleep(SEGUNDOS_VIGILAR)
            if self.en_pausa:
                continue
            try:
                actual = self.firma()
                # Dos miradas iguales seguidas: la copia ha terminado
                if actual == anterior and actual != self.vista:
                    self.nuevos, self.vista = cargar_sistemas(), actual
                anterior = actual
            except (OSError, ValueError):
                pass  # disco ocupado o sistemas.json a medio editar: se reintenta


class Sonidos:
    """Pitidos de recreativa, generados aquí mismo."""

    def __init__(self):
        self.lista = {}
        try:
            pygame.mixer.init(44100, -16, 2, 512)
            frecuencia, _, canales = pygame.mixer.get_init()
            for nombre, notas in {"mover": [(520, .035)], "entrar": [(440, .06), (660, .06), (880, .10)],
                                  "volver": [(520, .05), (350, .08)], "error": [(170, .20)],
                                  "bien": [(660, .06), (990, .12)]}.items():
                muestras = array.array("h")
                for hz, dur in notas:
                    n = int(frecuencia * dur)
                    for i in range(n):
                        onda = 1 if (i * hz // frecuencia) % 2 == 0 else -1
                        # a medio tono, para que la onda cuadrada no canse
                        v = int(2300 * onda * (1 - i / n))
                        muestras.extend([v] * canales)
                self.lista[nombre] = pygame.mixer.Sound(buffer=muestras)
        except pygame.error:
            self.lista = {}  # sin tarjeta de sonido, el menú funciona igual

    def tocar(self, nombre):
        if nombre in self.lista:
            self.lista[nombre].play()


class Arcade:
    def __init__(self, completa=False, es_maquina=False):
        self.completa, self.es_maquina = completa or es_maquina, es_maquina
        self.sistemas = cargar_sistemas()
        self.datos = {"favoritos": [], "partidas": {}, "ultimo": "", "sonido": True,
                      "caratulas_auto": True, "sin_caratula": []}
        try:
            self.datos.update(json.loads(DATOS.read_text(encoding="utf-8")))
        except FileNotFoundError:
            pass
        except ValueError:
            # No perder en silencio un archivo dañado al volver a guardar.
            DATOS.replace(DATOS.with_suffix(".dañado"))
        self.favoritos = {"nombre": "Favoritos", "carpeta": "favoritos", "color": list(DORADO),
                          "extensiones": [], "juegos": []}
        self.controles = {"nombre": "Controles", "carpeta": "controles", "color": [196, 92, 74],
                          "extensiones": [], "juegos": []}
        self.apagar = {"nombre": "Apagar", "carpeta": "apagar", "color": [150, 152, 168],
                       "extensiones": [], "juegos": []}
        self.volumen = None
        self.entradas = ctl.Entradas()
        self.vista = "rueda"  # rueda, juegos o controles
        self.i_sistema = 0
        self.posicion = {}  # último juego elegido en cada sistema
        self.aviso, self.aviso_hasta, self.aviso_color, self.salir_hasta = "", 0, ROJO, 0
        self.despierto_hasta = 0
        self.abierto = True
        self.actualizar_favoritos()
        nombres = [s["nombre"] for s in self.lista_sistemas]
        if self.datos["ultimo"] in nombres:
            self.i_sistema = nombres.index(self.datos["ultimo"])
        self.giro = self.giro_fin = float(self.i_sistema)
        self.color = tuple(self.sistema["color"])
        self.i_dispositivo = self.i_fila = 0
        self.captura, self.probando_hasta, self.ignorar_hasta = None, 0, 0
        self.busqueda = None  # búsqueda de carátulas en marcha
        self.vigilante = Vigilante()
        self.vigilante.start()
        self.abrir_pantalla()
        self.caratulas_automaticas()  # por si se añadieron juegos con el menú cerrado

    # ---------- estado ----------
    @property
    def lista_sistemas(self):
        favoritos = [self.favoritos] if self.favoritos["juegos"] else []
        return self.sistemas + favoritos + [self.controles] + ([self.apagar] if self.es_maquina else [])

    @property
    def num_consolas(self):
        """Las que tienen lista de juegos: ni Controles ni Apagar."""
        return len(self.sistemas) + bool(self.favoritos["juegos"])

    @property
    def sistema(self):
        return self.lista_sistemas[self.i_sistema]

    @property
    def indice(self):
        guardado = self.posicion.get(self.sistema["nombre"], 0)
        return min(guardado, max(0, len(self.sistema["juegos"]) - 1))

    @property
    def juego(self):
        return self.sistema["juegos"][self.indice] if self.sistema["juegos"] else None

    def actualizar_favoritos(self):
        self.favoritos["juegos"] = [j for s in self.sistemas for j in s["juegos"]
                                    if j["id"] in self.datos["favoritos"]]
        self.i_sistema = min(self.i_sistema, len(self.lista_sistemas) - 1)
        self.giro = self.giro_fin = float(self.i_sistema)

    def guardar(self):
        ctl.escribir(DATOS, json.dumps(self.datos, ensure_ascii=False, indent=2))

    def avisar(self, mensaje, segundos=4, color=ROJO):
        self.aviso, self.aviso_color = mensaje, color
        self.aviso_hasta = time.monotonic() + segundos
        self.despertar()

    def despertar(self):
        """Algo ha cambiado: durante un segundo se dibuja a toda velocidad."""
        self.despierto_hasta = time.monotonic() + 1

    def sonar(self, nombre):
        if self.datos["sonido"]:
            self.sonidos.tocar(nombre)

    # ---------- pantalla ----------
    def abrir_pantalla(self):
        pygame.init()
        olvidar_fuentes()
        pygame.display.set_caption("Arcade")
        modo = pygame.SCALED | (pygame.FULLSCREEN if self.completa else pygame.RESIZABLE)
        try:
            self.pantalla = pygame.display.set_mode((ANCHO, ALTO), modo, vsync=1)
        except pygame.error:  # tarjeta sin sincronización vertical
            self.pantalla = pygame.display.set_mode((ANCHO, ALTO), modo)
        pygame.mouse.set_visible(not self.completa)
        self.traer_al_frente()
        self.reloj = pygame.time.Clock()
        self.sonidos = Sonidos()
        # pygame vuelve a anunciar los mandos conectados cada vez que arranca
        self.entradas.mandos, self.entradas.teclas = [], set()
        self.caratulas, self.maquinas, self.iconos, self.escaladas = {}, {}, {}, {}
        self.gris = pygame.Surface((ANCHO_MAQ * 2, ALTO_MAQ * 2), pygame.SRCALPHA)
        self.tiempo = 0.0
        self.entrada_vista = 0.0  # 0 → 1 al cambiar de pantalla
        self.vuelta = 0.0  # 0 → 1 mientras la carátula se da la vuelta
        self.y_cursor = None
        self.ultimo_toque = self.ultimo_paseo = time.monotonic()
        self.despertar()

    def traer_al_frente(self):
        """El escritorio puede abrir la ventana detrás de las demás."""
        try:
            from pygame._sdl2.video import Window
            pygame.event.pump()
            # Hay que conservar la referencia: pygame guarda un puntero a este objeto
            # y se cae al leer eventos si Python ya lo ha borrado.
            self.ventana = Window.from_display_module()
            self.ventana.focus()
        except (ImportError, AttributeError, pygame.error):
            pass  # no es imprescindible: el menú funciona igual

    def escribir(self, cadena, tam, color, ancho=None, **ancla):
        t = texto(cadena, tam, color, ancho)
        self.pantalla.blit(t, t.get_rect(**ancla))

    def icono_de(self, s):
        if s["nombre"] not in self.iconos:
            self.iconos[s["nombre"]] = icono(s["carpeta"], tuple(s["color"]))
        return self.iconos[s["nombre"]]

    def maquina_de(self, s):
        vacia = not s["juegos"] and s not in (self.controles, self.apagar)
        clave = (s["nombre"], vacia)
        if clave not in self.maquinas:
            base = maquina(s["nombre"], tuple(s["color"]), vacia).convert_alpha()
            ic = self.icono_de(s)
            quieta = base.copy()
            quieta.blit(ic, ic.get_rect(center=PANTALLA_MAQ))
            self.maquinas[clave] = (base, quieta)
        return self.maquinas[clave]

    def caratula(self, juego):
        if juego["id"] in self.caratulas:
            return self.caratulas[juego["id"]]
        w, h = 360, 440
        imagen = None
        ruta = ruta_caratula(juego)
        if ruta:
            try:
                original = pygame.image.load(str(ruta)).convert_alpha()
                e = min(w / original.get_width(), h / original.get_height())
                tam = (max(1, round(original.get_width() * e)),
                       max(1, round(original.get_height() * e)))
                imagen = pygame.transform.smoothscale(original, tam)
            except pygame.error:
                pass  # imagen dañada: se usa la etiqueta
        if imagen is None:  # sin carátula: se dibuja una etiqueta con el título
            color = tuple(juego["sistema"]["color"])
            imagen = pygame.Surface((w, h))
            imagen.fill(CREMA)
            for k in range(3):
                y = 250 + k * 34
                pygame.draw.polygon(imagen, mezclar(color, FONDO, k * 0.22),
                                    [(0, y + 90), (w, y - 30), (w, y + 4), (0, y + 124)])
            y = 30
            for linea in lineas(juego["nombre"], 38, w - 56)[:4]:
                imagen.blit(texto(linea, 38, FONDO, w - 56), (28, y))
                y += 46
            pie = texto(juego["sistema"]["nombre"], 18, FONDO, w - 56)
            imagen.blit(pie, pie.get_rect(bottomright=(w - 28, h - 14)))
        if len(self.caratulas) >= MAX_CARATULAS:
            del self.caratulas[next(iter(self.caratulas))]  # la más antigua
        self.caratulas[juego["id"]] = imagen = imagen.convert_alpha()
        return imagen

    def animar(self, dt):
        self.tiempo += dt

        def acercar(a, b, rapidez):
            return b if abs(b - a) < 0.002 else b + (a - b) * math.exp(-rapidez * dt)

        self.giro = acercar(self.giro, self.giro_fin, 9)
        self.entrada_vista = acercar(self.entrada_vista, 1.0, 10)
        self.vuelta = acercar(self.vuelta, 1.0, 9)
        destino = tuple(self.sistema["color"])
        self.color = tuple(acercar(a, b, 8) for a, b in zip(self.color, destino))

        ahora = time.monotonic()
        if (self.vista == "rueda" and ahora - self.ultimo_toque > SEGUNDOS_REPOSO
                and ahora - self.ultimo_paseo > 3):
            self.ultimo_paseo = ahora
            self.girar(1)
        if self.captura:
            self.avanzar_captura()
        if self.busqueda:
            self.seguir_busqueda()
        if self.vigilante.nuevos and not self.captura:
            self.recargar_juegos()

    def recargar_juegos(self):
        """Incorpora los juegos añadidos o borrados sin perder el sitio."""
        antes = {j["id"] for s in self.sistemas for j in s["juegos"]}
        elegidos = {s["nombre"]: s["juegos"][min(self.posicion.get(s["nombre"], 0), len(s["juegos"]) - 1)]["id"]
                    for s in self.lista_sistemas if s["juegos"]}
        actual = self.sistema["nombre"]
        self.sistemas, self.vigilante.nuevos = self.vigilante.nuevos, None
        self.actualizar_favoritos()
        for s in self.lista_sistemas:
            ids = [j["id"] for j in s["juegos"]]
            if elegidos.get(s["nombre"]) in ids:
                self.posicion[s["nombre"]] = ids.index(elegidos[s["nombre"]])
        nombres = [s["nombre"] for s in self.lista_sistemas]
        if actual in nombres:
            self.i_sistema = nombres.index(actual)
        elif self.vista == "juegos":
            self.cambiar_vista("rueda")
        self.giro = self.giro_fin = float(self.i_sistema)
        nuevos = [j for s in self.sistemas for j in s["juegos"] if j["id"] not in antes]
        if nuevos:
            uno = nuevos[0]
            self.avisar(f"Juego nuevo en {uno['sistema']['nombre']}: {uno['nombre']}" if len(nuevos) == 1
                        else f"{len(nuevos)} juegos nuevos", 5, VERDE)
            self.sonar("bien")
        self.caratulas_automaticas()

    def caratulas_automaticas(self):
        if self.datos["caratulas_auto"] and not self.busqueda:
            busqueda = Busqueda(self.sistemas, self.datos["sin_caratula"], discreta=True)
            if busqueda.total:
                self.busqueda = busqueda
                busqueda.start()

    def buscar_caratulas(self):
        if self.busqueda:
            self.busqueda.discreta = False  # ya hay una en marcha: se muestra
        else:
            self.busqueda = Busqueda(self.sistemas)
            self.busqueda.start()
            self.sonar("entrar")

    def seguir_busqueda(self):
        b = self.busqueda
        if b.is_alive():
            if not b.discreta:
                self.avisar(b.estado, 1, AZUL)
            return
        if not b.discreta or b.encontradas:
            mensaje, bien = b.resumen()
            if b.discreta:  # lo que no se encontró no interesa si nadie lo ha pedido
                mensaje, bien = mensaje.split(". ")[0], True
            self.avisar(mensaje, 7, VERDE if bien else ROJO)
            self.sonar("bien" if bien else "error")
        fallidos = {j["id"] for j in b.sin_caratula} - set(self.datos["sin_caratula"])
        if fallidos:  # no se vuelven a buscar solos cada vez que se abre el menú
            self.datos["sin_caratula"] += sorted(fallidos)
            self.guardar()
        if b.encontradas:
            self.caratulas.clear()
            self.vuelta = 0.0  # la nueva entra girando
        self.busqueda = None
        if not b.error and b.discreta:
            self.caratulas_automaticas()  # juegos que llegaron durante la búsqueda

    def dibujar(self):
        {"rueda": self.dibujar_rueda, "juegos": self.dibujar_juegos,
         "controles": self.dibujar_controles}[self.vista]()
        if time.monotonic() < self.aviso_hasta:
            self.pantalla.fill(self.aviso_color, (0, ALTO - 64, ANCHO, 64))
            self.escribir(self.aviso, 22, CREMA, ANCHO - 128, midleft=(64, ALTO - 32))

    def pie(self, ayuda):
        self.pantalla.fill(mezclar(FONDO, (0, 0, 0), 0.4), (0, ALTO - 48, ANCHO, 48))
        self.escribir(ayuda, 17, APAGADO, ANCHO - 128, midleft=(64, ALTO - 24))

    # ---------- rueda de máquinas ----------
    def dibujar_rueda(self):
        p, color = self.pantalla, tuple(round(c) for c in self.color)
        p.fill(FONDO)
        cx, n = ANCHO // 2, len(self.lista_sistemas)

        # Rayos que giran despacio detrás de la máquina elegida
        rayo = mezclar(FONDO, color, 0.20)
        for k in range(14):
            a = self.tiempo * 0.12 + k * math.tau / 14
            p1, p2 = a - math.tau / 56, a + math.tau / 56
            pygame.draw.polygon(p, rayo, [(cx, 300), (cx + 1100 * math.cos(p1), 300 + 1100 * math.sin(p1)),
                                          (cx + 1100 * math.cos(p2), 300 + 1100 * math.sin(p2))])

        # Plataforma: sus radios giran a la vez que las máquinas
        rx, ry, cy = 610, 128, 512
        pygame.draw.ellipse(p, (8, 9, 15), (cx - rx, cy - ry + 16, 2 * rx, 2 * ry))
        pygame.draw.ellipse(p, mezclar(FONDO, color, 0.55), (cx - rx, cy - ry, 2 * rx, 2 * ry))
        pygame.draw.ellipse(p, mezclar(FONDO, color, 0.14), (cx - rx + 10, cy - ry + 4, 2 * rx - 20, 2 * ry - 10))
        for k in range(n):
            a = (k + 0.5 - self.giro) * math.tau / n
            pygame.draw.line(p, mezclar(FONDO, color, 0.4), (cx, cy),
                             (cx + (rx - 12) * math.sin(a), cy + (ry - 7) * math.cos(a)), 3)

        orden = []
        for i, s in enumerate(self.lista_sistemas):
            angulo = (i - self.giro) * math.tau / n
            orden.append((math.cos(angulo), math.sin(angulo), s, i))
        for fondo, lado, s, i in sorted(orden, key=lambda o: o[0]):
            self.dibujar_maquina(fondo, lado, s, i, cx)

        s = self.sistema
        p.fill(mezclar(FONDO, (0, 0, 0), 0.4), (0, ALTO - 76, ANCHO, 76))
        self.escribir(s["nombre"], 30, color, 420, midleft=(64, ALTO - 38))
        cuantos = len(s["juegos"])
        info = ("Teclado, mandos y palancas" if s is self.controles
                else "Apagar el ordenador" if s is self.apagar
                else "Aún sin juegos" if not cuantos
                else f"{cuantos} {'juego' if cuantos == 1 else 'juegos'}")
        self.escribir(info, 22, CREMA, center=(cx, ALTO - 38))
        self.escribir("← → girar     Enter entrar", 17, APAGADO, midright=(ANCHO - 64, ALTO - 38))

    def dibujar_maquina(self, fondo, lado, s, i, cx):
        p = self.pantalla
        escala = 1 / (1 + 0.80 * (1 - fondo))
        x, base_y = cx + lado * 600 * (0.45 + 0.55 * escala), 622 - 168 * (1 - fondo) / 2
        cerca = max(0.0, 1 - abs(((i - self.giro + 0.5) % len(self.lista_sistemas)) - 0.5) * 2)
        escala *= 1 + 0.10 * cerca
        base, quieta = self.maquina_de(s)
        w = max(8, round(ANCHO_MAQ * escala * (0.80 + 0.20 * abs(fondo)) / 2) * 2)
        h = max(8, round(ALTO_MAQ * escala / 2) * 2)
        luz = round((0.30 + 0.70 * ((fondo + 1) / 2) ** 2) * 16) / 16
        if not s["juegos"] and s not in (self.controles, self.apagar):
            luz *= 0.75
        frente, girando = cerca > 0.5, abs(self.giro - self.giro_fin) > 0.02
        clave = (w, h, luz, None if girando and not frente else frente)
        guardada = self.escaladas.get(s["nombre"])
        if guardada is None or guardada[0] != clave:
            # Mientras gira, las de atrás se reducen con el método rápido: no se nota
            rapido = not frente and clave[3] is None
            reducir = pygame.transform.scale if rapido else pygame.transform.smoothscale
            imagen = reducir(base if frente else quieta, (w, h))
            if luz < 1:  # mezclar con un gris es 15 veces más rápido que fill()
                v = round(255 * luz)
                self.gris.fill((v, v, v, 255), (0, 0, w, h))
                imagen.blit(self.gris, (0, 0), (0, 0, w, h), pygame.BLEND_RGBA_MULT)
            guardada = self.escaladas[s["nombre"]] = (clave, imagen)
        sombra = pygame.Rect(0, 0, w * 1.15, max(6, 34 * escala))
        sombra.center = (x, base_y)
        pygame.draw.ellipse(p, (8, 9, 15), sombra)
        zona = guardada[1].get_rect(midbottom=(round(x), round(base_y + 4 * escala)))
        p.blit(guardada[1], zona)
        if frente:  # el icono gira dentro de la pantalla
            ic = self.icono_de(s)
            f = h / ALTO_MAQ
            vuelta = math.cos(self.tiempo * 1.5)
            tam = (max(2, round(ic.get_width() * f * abs(vuelta))), round(ic.get_height() * f))
            girado = pygame.transform.smoothscale(ic, tam)
            if vuelta < 0:
                girado = pygame.transform.flip(girado, True, False)
            p.blit(girado, girado.get_rect(center=(zona.x + PANTALLA_MAQ[0] * w / ANCHO_MAQ,
                                                   zona.y + PANTALLA_MAQ[1] * f)))

    # ---------- lista de juegos ----------
    def cabecera(self, actual, anterior, siguiente, color):
        p = self.pantalla
        p.fill(color, (0, 0, ANCHO, 96))
        titulo = texto_ajustado(actual, 42, FONDO, 640)
        p.blit(titulo, titulo.get_rect(center=(ANCHO // 2, 48)))
        if anterior is not None:
            oscuro = mezclar(color, FONDO, 0.72)
            self.escribir(anterior, 20, oscuro, 220, midleft=(64, 48))
            self.escribir(siguiente, 20, oscuro, 220, midright=(ANCHO - 64, 48))
            pygame.draw.polygon(p, FONDO, [(46, 36), (46, 60), (30, 48)])
            pygame.draw.polygon(p, FONDO, [(ANCHO - 46, 36), (ANCHO - 46, 60), (ANCHO - 30, 48)])

    def cursor(self, y, alto, color):
        """Barra de selección, que se desliza hasta la fila elegida."""
        self.y_cursor = y if self.y_cursor is None else self.y_cursor + (y - self.y_cursor) * 0.35
        yc = round(self.y_cursor)
        ancho = round(772 * self.entrada_vista)
        pygame.draw.polygon(self.pantalla, CREMA, [(0, yc), (ancho, yc), (ancho - 28, yc + alto), (0, yc + alto)])
        self.pantalla.fill(color, (0, yc, 40, alto))

    def dibujar_juegos(self):
        p, color = self.pantalla, tuple(round(c) for c in self.color)
        p.fill(FONDO)
        for k in range(4):
            x = 880 + k * 92 + round(300 * (1 - self.entrada_vista))
            pygame.draw.polygon(p, mezclar(FONDO, color, 0.50 - k * 0.11),
                                [(x + 190, 96), (x + 282, 96), (x + 92, ALTO), (x, ALTO)])
        n = self.num_consolas
        self.cabecera(self.sistema["nombre"], self.lista_sistemas[(self.i_sistema - 1) % n]["nombre"],
                      self.lista_sistemas[(self.i_sistema + 1) % n]["nombre"], color)
        if self.juego:
            self.dibujar_lista(color)
            self.dibujar_ficha()
        else:
            self.escribir("Aún no hay juegos aquí", 36, CREMA, topleft=(64, 250))
            self.escribir(f"Copia tus juegos en  roms/{self.sistema['carpeta']}/", 24, CREMA, topleft=(64, 312))
            self.escribir(f"Formatos: {', '.join(self.sistema['extensiones'])}", 20, APAGADO, topleft=(64, 354))
            self.escribir("Aparecerán aquí solos en unos segundos.", 20, APAGADO, topleft=(64, 386))
            ic = self.icono_de(self.sistema)
            p.blit(ic, ic.get_rect(center=(1020, 340)))
        self.pie("Flechas: moverse     Enter: jugar     F: favorito     C: buscar carátulas     Esc: volver")

    def dibujar_lista(self, color):
        p, juegos = self.pantalla, self.sistema["juegos"]
        inicio = max(0, min(self.indice - FILAS // 2, len(juegos) - FILAS))
        corrido = round(-260 * (1 - self.entrada_vista))
        self.cursor(Y_LISTA + (self.indice - inicio) * ALTO_FILA, 52, color)
        for fila, juego in enumerate(juegos[inicio:inicio + FILAS]):
            y, elegido = Y_LISTA + fila * ALTO_FILA, inicio + fila == self.indice
            self.escribir(juego["nombre"], 27, FONDO if elegido else CREMA, 610, midleft=(64 + corrido, y + 26))
            if juego["id"] in self.datos["favoritos"]:
                self.escribir("★", 25, ROJO if elegido else DORADO, center=(714 + corrido, y + 26))
        self.barra(self.indice, len(juegos), FILAS, Y_LISTA, FILAS * ALTO_FILA, color)

    def barra(self, indice, total, visibles, y0, alto_total, color):
        if total > visibles:
            alto = max(30, alto_total * visibles // total)
            y = y0 + (alto_total - alto) * indice // (total - 1)
            self.pantalla.fill(color, (784, y, 6, alto))

    def dibujar_ficha(self):
        imagen = self.caratula(self.juego)
        # La carátula entra girando sobre sí misma
        ancho = abs(math.cos(math.pi * 1.5 * (1 - self.vuelta)))
        if self.vuelta < 1:
            imagen = pygame.transform.smoothscale(
                imagen, (max(2, round(imagen.get_width() * ancho)), imagen.get_height()))
        zona = imagen.get_rect(center=(1020, 360))
        self.pantalla.fill((8, 9, 15), zona.move(12, 12))
        self.pantalla.blit(imagen, zona)
        veces = self.datos["partidas"].get(self.juego["id"], 0)
        info = "Sin estrenar" if not veces else f"Jugado {veces} {'vez' if veces == 1 else 'veces'}"
        self.escribir(f"{self.indice + 1} de {len(self.sistema['juegos'])}   ·   {info}", 19, CREMA,
                      center=(1020, 624))

    # ---------- controles ----------
    @property
    def dispositivos(self):
        return self.entradas.mandos + [0, 1]  # 0 y 1 son los teclados de cada jugador

    @property
    def dispositivo(self):
        self.i_dispositivo = min(self.i_dispositivo, len(self.dispositivos) - 1)
        return self.dispositivos[self.i_dispositivo]

    def nombre_dispositivo(self, d):
        if isinstance(d, int):
            return f"Jugador {d + 1} · Teclado"
        return f"Jugador {self.entradas.mandos.index(d) + 1} · {d.nombre}"

    def mapa_de(self, d):
        return self.entradas.config["teclados"][d] if isinstance(d, int) else d.perfil["mapa"]

    def aspecto_de(self, d):
        return self.entradas.config["aspecto_teclados"][d] if isinstance(d, int) else d.perfil["aspecto"]

    def acciones_de(self, d):
        # Solo el primer teclado puede cerrar un juego
        return [a for a in ctl.ACCIONES if not (d == 1 and a == "salir")]

    def filas_controles(self):
        """Filas de la pantalla: (clave, texto, valor)."""
        d, mapa = self.dispositivo, self.mapa_de(self.dispositivo)
        arcade = self.aspecto_de(d) == "arcade"
        nombres = ctl.NOMBRES_ARCADE if arcade else ctl.NOMBRES_MANDO
        filas = [("asistente", "Configurar todo, paso a paso", ""),
                 ("probar", "Probar los botones", ""),
                 ("aspecto", "Tipo", "Palanca y botones" if arcade else "Mando normal")]
        if isinstance(d, int):
            filas.append(("placa", "Usar las teclas de una placa arcade", ""))
        for a in self.acciones_de(d):
            valor = ctl.etiqueta(mapa.get(a))
            if a == "salir" and not mapa.get(a) and not isinstance(d, int):
                valor = "Moneda + Start" if arcade else "Select + Start"
            filas.append((a, nombres[a], valor))
        return filas + [("reponer", "Restablecer este dispositivo", ""),
                        ("caratulas", "Buscar carátulas en internet", ""),
                        ("auto", "Carátulas automáticas", "Sí" if self.datos["caratulas_auto"] else "No"),
                        ("sonido", "Sonidos del menú", "Sí" if self.datos["sonido"] else "No")
                        ] + ([("volumen", "Volumen general", f"{self.volumen} %")] if self.volumen is not None else [])

    def dibujar_controles(self):
        p, color = self.pantalla, tuple(round(c) for c in self.color)
        p.fill(FONDO)
        d, lista = self.dispositivo, self.dispositivos
        i, n = self.i_dispositivo, len(lista)
        self.cabecera(self.nombre_dispositivo(d), self.nombre_dispositivo(lista[(i - 1) % n]),
                      self.nombre_dispositivo(lista[(i + 1) % n]), color)

        filas = self.filas_controles()
        self.i_fila = min(self.i_fila, len(filas) - 1)
        inicio = self.inicio_controles(len(filas))
        corrido = round(-260 * (1 - self.entrada_vista))
        self.cursor(Y_CTL + (self.i_fila - inicio) * ALTO_CTL, 44, color)
        for k, (clave, nombre, valor) in enumerate(filas[inicio:inicio + FILAS_CTL]):
            y, elegida = Y_CTL + k * ALTO_CTL + 22, inicio + k == self.i_fila
            tono = FONDO if elegida else CREMA if clave not in ctl.ACCIONES else mezclar(CREMA, APAGADO, 0.5)
            self.escribir(nombre, 22, tono, 450, midleft=(64 + corrido, y))
            self.escribir(valor, 20, FONDO if elegida else color, 210, midright=(730 + corrido, y))
        self.barra(self.i_fila, len(filas), FILAS_CTL, Y_CTL, FILAS_CTL * ALTO_CTL, color)

        objetivo = self.captura["pendientes"][0] if self.captura else filas[self.i_fila][0]
        if isinstance(d, int):
            activas, ejes = self.entradas.teclado_activas(d), {}
        else:
            activas, ejes = d.activas(), {e: d.eje(e) for e in ("lx", "ly", "rx", "ry")}
        panel(p, 806, 140, self.aspecto_de(d), color, activas, ejes, objetivo,
              0.5 + 0.5 * math.sin(self.tiempo * 6))

        ahora = time.monotonic()
        if self.captura:
            c = self.captura
            nombres = ctl.NOMBRES_ARCADE if self.aspecto_de(d) == "arcade" else ctl.NOMBRES_MANDO
            self.escribir("Suelta todos los botones" if c["soltar"] else "Pulsa ahora:", 20, APAGADO, center=(1036, 514))
            self.escribir(nombres[objetivo], 28, CREMA, 450, center=(1036, 552))
            resto = max(0, c["limite"] - ahora) / SEGUNDOS_CAPTURA
            p.fill((34, 37, 52), (836, 584, 400, 10))
            p.fill(color, (836, 584, round(400 * resto), 10))
            que = "se salta" if c["asistente"] else "se queda como estaba"
            self.escribir(f"Si no pulsas nada, {que}", 17, APAGADO, center=(1036, 616))
            self.pie(f"Faltan {len(c['pendientes'])}     Esc: cancelar sin guardar" if c["asistente"]
                     else "Esc: cancelar")
        elif ahora < self.probando_hasta:
            self.escribir("Pulsa lo que quieras", 26, CREMA, center=(1036, 536))
            self.escribir("Se enciende en el dibujo. Para terminar,", 18, APAGADO, center=(1036, 574))
            self.escribir("no toques nada durante 5 segundos.", 18, APAGADO, center=(1036, 600))
            self.pie("Probando los botones")
        else:
            if not self.entradas.mandos:
                self.escribir("Conecta un mando o una placa arcade", 18, APAGADO, center=(1036, 544))
                self.escribir("por USB o Bluetooth y aparecerá aquí.", 18, APAGADO, center=(1036, 570))
            else:
                self.escribir("Pulsa un botón para verlo en el dibujo", 18, APAGADO, center=(1036, 556))
            self.pie("← → dispositivo     ↑ ↓ elegir     Enter: cambiar     Esc: volver a la rueda")

    def inicio_controles(self, total):
        return max(0, min(self.i_fila - FILAS_CTL // 2, total - FILAS_CTL))

    def leer_volumen(self):
        """El volumen del sistema en %, o None si no se puede cambiar."""
        try:
            r = subprocess.run(["wpctl", "get-volume", SALIDA_AUDIO], capture_output=True, text=True, timeout=1)
            self.volumen = round(float(r.stdout.split()[1]) * 100)
        except (OSError, subprocess.SubprocessError, IndexError, ValueError):
            self.volumen = None

    def subir_volumen(self):
        """De 10 en 10; después del máximo vuelve al mínimo."""
        nuevo = self.volumen // 10 * 10 + 10 if self.volumen < 100 else 10
        try:
            subprocess.run(["wpctl", "set-volume", SALIDA_AUDIO, f"{nuevo}%"], timeout=1)
            subprocess.run(["wpctl", "set-mute", SALIDA_AUDIO, "0"], timeout=1)
        except (OSError, subprocess.SubprocessError):
            pass
        self.leer_volumen()

    def elegir_fila(self):
        clave, d, cfg = self.filas_controles()[self.i_fila][0], self.dispositivo, self.entradas.config
        teclado = isinstance(d, int)
        if clave == "asistente":
            return self.empezar_captura(self.acciones_de(d), True)
        if clave in ctl.ACCIONES:
            return self.empezar_captura([clave], False)
        if clave == "caratulas":
            return self.buscar_caratulas()
        if clave == "probar":
            self.probando_hasta = time.monotonic() + 5
        elif clave == "aspecto":
            nuevo = "mando" if self.aspecto_de(d) == "arcade" else "arcade"
            if teclado:
                cfg["aspecto_teclados"][d] = nuevo
            else:
                d.perfil["aspecto"] = nuevo
            self.entradas.guardar()
        elif clave == "placa":
            cfg["teclados"][d] = dict(ctl.PLACA[d])
            cfg["aspecto_teclados"][d] = "arcade"
            self.entradas.guardar()
            self.avisar("Teclas de placa arcade cargadas. Pruébalas y cambia las que no coincidan.", 5, VERDE)
        elif clave == "reponer":
            if teclado:
                cfg["teclados"][d] = dict(ctl.TECLADO_1) if d == 0 else {}
            else:
                d.perfil.update(mapa=dict(d.automatico["mapa"]), ejes=dict(d.automatico["ejes"]))
            self.entradas.guardar()
            self.avisar("Controles restablecidos", 3, VERDE)
        elif clave == "auto":
            self.datos["caratulas_auto"] = not self.datos["caratulas_auto"]
            self.guardar()
            self.caratulas_automaticas()
        elif clave == "volumen":
            self.subir_volumen()
        elif clave == "sonido":
            self.datos["sonido"] = not self.datos["sonido"]
            self.guardar()
        self.sonar("bien")

    # ---------- captura de botones ----------
    def empezar_captura(self, acciones, asistente):
        d = self.dispositivo
        self.captura = {
            "dispositivo": d, "pendientes": list(acciones), "asistente": asistente,
            "mapa": {} if asistente else dict(self.mapa_de(d)), "soltar": True,
            "limite": time.monotonic() + SEGUNDOS_CAPTURA,
            "reposo": None if isinstance(d, int) else d.reposo()}
        self.sonar("entrar")

    def avanzar_captura(self):
        c, d = self.captura, self.captura["dispositivo"]
        if not isinstance(d, int) and d not in self.entradas.mandos:
            self.captura = None
            self.avisar("El mando se ha desconectado: no se ha cambiado nada")
            return
        ahora = time.monotonic()
        pulsados = [] if isinstance(d, int) else d.pulsados(c["reposo"])
        if c["soltar"]:
            # El botón con el que se entró no cuenta como respuesta
            if not pulsados and not self.entradas.teclas:
                c["soltar"], c["limite"] = False, ahora + SEGUNDOS_CAPTURA
                if not isinstance(d, int):
                    c["reposo"] = d.reposo()
            elif ahora > c["limite"]:
                self.captura = None
                self.avisar("Hay un botón atascado o pulsado: no se ha cambiado nada")
        elif pulsados:
            self.asignar(pulsados[0])
        elif ahora > c["limite"]:
            self.siguiente_captura()

    def tecla_captura(self, codigo):
        c = self.captura
        teclado = isinstance(c["dispositivo"], int)
        if codigo == pygame.K_ESCAPE and not (teclado and c["pendientes"][0] == "salir"):
            self.captura = None
            self.sonar("volver")
        elif teclado and not c["soltar"]:
            nombre = ctl.nombre_tecla(codigo)
            if nombre:
                self.asignar(nombre)
            else:
                self.avisar("Los emuladores no admiten esa tecla: prueba con otra", 3)
                self.sonar("error")

    def asignar(self, control):
        c = self.captura
        accion, mapa = c["pendientes"][0], c["mapa"]
        ocupada = next((a for a, v in mapa.items() if v == control and a != accion), None)
        if ocupada and c["asistente"]:
            self.avisar(f"{ctl.etiqueta(control)} ya está usado: pulsa otro", 3)
            self.sonar("error")
            c["soltar"], c["limite"] = True, time.monotonic() + SEGUNDOS_CAPTURA
            return
        if ocupada:  # se intercambian, para no dejar dos acciones en el mismo botón
            mapa[ocupada] = mapa.get(accion)
        mapa[accion] = control
        self.sonar("mover")
        self.siguiente_captura()

    def siguiente_captura(self):
        c = self.captura
        c["pendientes"].pop(0)
        if c["pendientes"]:
            c["soltar"], c["limite"] = True, time.monotonic() + SEGUNDOS_CAPTURA
            return
        self.captura, d = None, c["dispositivo"]
        if not c["mapa"]:
            self.avisar("No se ha pulsado nada: los controles siguen como estaban")
            return
        if isinstance(d, int):
            self.entradas.config["teclados"][d] = c["mapa"]
        else:
            d.perfil["mapa"] = c["mapa"]
        self.entradas.guardar()
        self.avisar("Controles guardados. Valen para el menú y para los juegos.", 4, VERDE)
        self.sonar("bien")

    # ---------- acciones ----------
    def girar(self, paso):
        n = len(self.lista_sistemas)
        self.giro_fin += paso
        self.despertar()
        self.i_sistema = round(self.giro_fin) % n
        self.sonar("mover")

    def pedir_apagado(self):
        if time.monotonic() >= self.salir_hasta:
            self.salir_hasta = time.monotonic() + 4
            self.avisar("Pulsa otra vez para apagar el ordenador", 4)
            self.sonar("volver")
            return
        self.avisar("Apagando…", 30, AZUL)
        self.dibujar()
        pygame.display.flip()
        try:
            if subprocess.run(["systemctl", "poweroff"], timeout=20).returncode:
                self.avisar("No se ha podido apagar: usa el botón del ordenador", 6)
        except (OSError, subprocess.SubprocessError):
            self.avisar("No se ha podido apagar: usa el botón del ordenador", 6)

    def cambiar_vista(self, vista):
        self.vista, self.entrada_vista, self.vuelta, self.y_cursor = vista, 0.0, 0.0, None

    def accion(self, que):
        """Recibe acciones del RetroPad, vengan del teclado o de un mando."""
        paso = 1 if que in ("derecha", "abajo") else -1
        if self.vista == "rueda":
            if que in ("izquierda", "derecha"):
                self.girar(paso)
            elif que in ("b", "start"):
                if self.sistema is self.apagar:
                    return self.pedir_apagado()
                self.sonar("entrar")
                if self.sistema is self.controles:
                    self.leer_volumen()
                    self.i_dispositivo = self.i_fila = 0
                    self.cambiar_vista("controles")
                else:
                    self.cambiar_vista("juegos")
            elif que == "salir" and self.es_maquina:
                if self.sistema is not self.apagar:  # la rueda va hasta «Apagar»
                    self.girar((len(self.lista_sistemas) - 1 - self.i_sistema + 5) % len(self.lista_sistemas) - 5)
                self.avisar("Pulsa Enter o el botón 1 para apagar", 3, AZUL)
            elif que == "salir":
                if time.monotonic() < self.salir_hasta:
                    self.abierto = False
                else:
                    self.salir_hasta = time.monotonic() + 3
                    self.avisar("Repite para cerrar el menú", 3)
            return

        if que in ("a", "salir"):
            self.sonar("volver")
            self.cambiar_vista("rueda")
        elif self.vista == "controles":
            if que in ("izquierda", "derecha"):
                self.i_dispositivo = (self.i_dispositivo + paso) % len(self.dispositivos)
                self.entrada_vista = 0.4
                self.sonar("mover")
            elif que in ("arriba", "abajo"):
                self.i_fila = (self.i_fila + paso) % len(self.filas_controles())
                self.sonar("mover")
            elif que in ("b", "start"):
                self.elegir_fila()
        elif que in ("izquierda", "derecha"):
            n = self.num_consolas  # los juegos no pasan por Controles
            self.i_sistema = (self.i_sistema + paso) % n
            self.giro = self.giro_fin = float(self.i_sistema)
            self.cambiar_vista("juegos")
            self.sonar("mover")
        elif que in ("arriba", "abajo") and self.juego:
            self.elegir_juego((self.indice + paso) % len(self.sistema["juegos"]))
        elif que == "y" and self.juego:
            favs, ident = self.datos["favoritos"], self.juego["id"]
            favs.remove(ident) if ident in favs else favs.append(ident)
            estaba = self.sistema
            self.actualizar_favoritos()
            if self.sistema is not estaba:  # era el último favorito
                self.cambiar_vista("rueda")
            self.guardar()
            self.sonar("bien")
        elif que == "x":
            self.buscar_caratulas()
        elif que in ("b", "start") and self.juego:
            self.lanzar(self.juego)

    def elegir_juego(self, indice):
        if indice != self.indice:
            self.posicion[self.sistema["nombre"]] = indice
            self.vuelta = 0.35
            self.sonar("mover")

    def lanzar(self, juego):
        comando = construir_comando(juego)
        problema = problema_para_lanzar(juego, comando)
        if problema:
            self.avisar(problema, 7)
            self.sonar("error")
            return
        ctl.escribir_configs(self.entradas, juego["ruta"].stem)
        salida = ctl.Salida(self.entradas, total=juego["sistema"].get("salida_total", False))
        self.datos["ultimo"] = self.sistema["nombre"]
        self.animacion_lanzar(juego)
        self.vigilante.en_pausa = True
        # Se cierra la pantalla para dejar el vídeo y el mando libres al emulador.
        pygame.quit()
        entorno = dict(os.environ, ARCADE_COMPLETA="1" if self.completa else "")
        entorno.update({k: v.format(base=BASE) for k, v in juego["sistema"].get("entorno", {}).items()})
        error = None
        try:
            proceso = subprocess.Popen(comando, env=entorno)
            salida.vigilar(proceso)
            codigo = proceso.wait()
            if codigo:
                error = f"{juego['nombre']} se cerró con un error (código {codigo})"
        except OSError as e:
            error = f"No se pudo abrir {juego['nombre']}: {e.strerror}"
        self.vigilante.en_pausa = False
        self.abrir_pantalla()
        pygame.event.clear(pygame.KEYDOWN)
        # El botón con el que se salió del juego puede seguir pulsado
        self.ignorar_hasta = time.monotonic() + 0.7
        if error:
            self.avisar(error, 7)
        else:
            partidas = self.datos["partidas"]
            partidas[juego["id"]] = partidas.get(juego["id"], 0) + 1
            self.guardar()

    def animacion_lanzar(self, juego):
        """La carátula gira y crece mientras se apaga el menú."""
        self.sonar("entrar")
        imagen, inicio = self.caratula(juego), time.monotonic()
        while (t := (time.monotonic() - inicio) / 0.7) < 1:
            pygame.event.pump()
            self.pantalla.fill(mezclar(FONDO, (0, 0, 0), t))
            suave = 1 - (1 - t) ** 3
            alto = imagen.get_height() * (1 + 0.15 * suave)
            ancho = imagen.get_width() * (1 + 0.15 * suave) * abs(math.cos(math.tau * suave))
            girada = pygame.transform.smoothscale(imagen, (max(2, round(ancho)), round(alto)))
            self.pantalla.blit(girada, girada.get_rect(center=(1020 - 380 * suave, 360)))
            pygame.display.flip()
            self.reloj.tick(60)

    # ---------- entrada ----------
    def raton(self, e):
        if e.type == pygame.MOUSEWHEEL and e.y:
            self.accion(("derecha" if e.y < 0 else "izquierda") if self.vista == "rueda"
                        else ("abajo" if e.y < 0 else "arriba"))
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 3 and self.vista != "rueda":
            self.accion("salir")
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            x, y = e.pos
            if self.vista == "rueda":
                self.accion("b" if abs(x - ANCHO // 2) < 160 else "derecha" if x > ANCHO // 2 else "izquierda")
            elif y < 96:
                if abs(x - ANCHO // 2) > 320:
                    self.accion("derecha" if x > ANCHO // 2 else "izquierda")
            elif self.vista == "controles" and x < 772:
                total = len(self.filas_controles())
                fila = self.inicio_controles(total) + (y - Y_CTL) // ALTO_CTL
                if y >= Y_CTL and (y - Y_CTL) // ALTO_CTL < FILAS_CTL and fila < total:
                    if fila == self.i_fila:
                        self.accion("b")
                    self.i_fila = fila
            elif self.vista == "juegos" and self.juego and x < 772:
                total = len(self.sistema["juegos"])
                inicio = max(0, min(self.indice - FILAS // 2, total - FILAS))
                fila = inicio + (y - Y_LISTA) // ALTO_FILA
                if y >= Y_LISTA and (y - Y_LISTA) // ALTO_FILA < FILAS and fila < total:
                    if fila == self.indice:
                        self.accion("b")
                    else:
                        self.elegir_juego(fila)

    def procesar_entrada(self):
        eventos = pygame.event.get()
        acciones = self.entradas.procesar(eventos)
        if eventos:
            self.despertar()
        for m in self.entradas.nuevos:
            self.avisar(f"Mando conectado: {m.nombre}. Puedes ajustarlo en Controles.", 6, VERDE)
        self.entradas.nuevos.clear()
        if acciones or self.entradas.activas():
            self.ultimo_toque = time.monotonic()

        if any(e.type == pygame.QUIT for e in eventos):
            self.abierto = False
            return
        if time.monotonic() < self.ignorar_hasta:
            return
        if self.captura:
            for e in eventos:
                if e.type == pygame.KEYDOWN and self.captura:
                    self.tecla_captura(e.key)
            return
        if time.monotonic() < self.probando_hasta:
            if any(e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE for e in eventos):
                self.probando_hasta = 0
            elif acciones or self.entradas.activas():
                self.probando_hasta = time.monotonic() + 5
            return
        for e in eventos:
            if e.type in (pygame.MOUSEWHEEL, pygame.MOUSEBUTTONDOWN):
                self.ultimo_toque = time.monotonic()
                self.raton(e)
                return
        for que in acciones:
            antes = self.reloj
            self.accion(que)
            if self.reloj is not antes or self.captura:
                return  # se ha jugado una partida: lo que quede pendiente es de antes

    def pausa_dibujo(self):
        """Segundos entre dibujos. Los botones se leen siempre 60 veces por segundo."""
        if time.monotonic() < self.despierto_hasta or self.captura:
            return 0
        return 0.5 if self.vista == "juegos" else 1 / 31  # la lista está quieta; lo demás se mueve despacio

    def ejecutar(self):
        dibujado = 0
        while self.abierto:
            dt = min(0.05, self.reloj.tick(60) / 1000)
            self.procesar_entrada()
            self.animar(dt)
            ahora = time.monotonic()
            if ahora - dibujado >= self.pausa_dibujo():
                self.dibujar()
                pygame.display.flip()
                dibujado = ahora
        pygame.quit()


if __name__ == "__main__":
    Arcade("--pantalla-completa" in sys.argv[1:], "--maquina" in sys.argv[1:]).ejecutar()
