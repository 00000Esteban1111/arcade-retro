"""Dibujos del menú: máquinas arcade, iconos de consolas y paneles de control."""
import math
import os

import pygame

FONDO = (17, 20, 31)
CREMA = (246, 234, 208)
APAGADO = (150, 152, 168)
ROJO = (214, 64, 52)
DORADO = (232, 178, 58)
METAL = (58, 62, 80)
ANCHO_MAQ, ALTO_MAQ = 300, 480
PANTALLA_MAQ = (150, 166)  # centro de la pantalla dentro de la máquina

_fuentes, _textos = {}, {}
MAX_TEXTOS = 300


def olvidar_fuentes():
    """Las fuentes dejan de valer al cerrar pygame."""
    _fuentes.clear()
    _textos.clear()


def mezclar(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def fuente(tam):
    if tam not in _fuentes:
        ruta = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        _fuentes[tam] = pygame.font.Font(ruta if os.path.exists(ruta) else None, tam)
    return _fuentes[tam]


def texto(cadena, tam, color, ancho=None):
    """Cada texto se dibuja una vez y se reutiliza: no hay que modificar lo que devuelve."""
    clave = (cadena, tam, tuple(color), ancho)
    if clave not in _textos:
        if len(_textos) >= MAX_TEXTOS:
            _textos.clear()
        _textos[clave] = _dibujar_texto(cadena, tam, color, ancho)
    return _textos[clave]


def _dibujar_texto(cadena, tam, color, ancho):
    f = fuente(tam)
    if ancho and f.size(cadena)[0] > ancho:
        while cadena and f.size(cadena + "…")[0] > ancho:
            cadena = cadena[:-1]
        cadena = cadena.rstrip() + "…"
    return f.render(cadena, True, color)


def texto_ajustado(cadena, tam, color, ancho):
    """Reduce la letra hasta que quepa."""
    while tam > 10 and fuente(tam).size(cadena)[0] > ancho:
        tam -= 1
    return texto(cadena, tam, color, ancho)


def lineas(cadena, tam, ancho):
    f, salida = fuente(tam), [""]
    for palabra in cadena.split():
        prueba = f"{salida[-1]} {palabra}".strip()
        if salida[-1] and f.size(prueba)[0] > ancho:
            salida.append(palabra)
        else:
            salida[-1] = prueba
    return salida


class Lienzo:
    """Dibuja al triple de tamaño y reduce, para que los bordes salgan suaves."""
    K = 3

    def __init__(self, w, h):
        self.tam = (w, h)
        self.s = pygame.Surface((w * self.K, h * self.K), pygame.SRCALPHA)

    def rect(self, color, x, y, w, h, r=0):
        k = self.K
        pygame.draw.rect(self.s, color, (x * k, y * k, w * k, h * k), border_radius=int(r * k))

    def circ(self, color, x, y, r):
        k = self.K
        pygame.draw.circle(self.s, color, (x * k, y * k), r * k)

    def poli(self, color, puntos):
        pygame.draw.polygon(self.s, color, [(x * self.K, y * self.K) for x, y in puntos])

    def linea(self, color, a, b, grosor):
        k = self.K
        pygame.draw.line(self.s, color, (a[0] * k, a[1] * k), (b[0] * k, b[1] * k), int(grosor * k))

    def cruz(self, color, x, y, r, g):
        self.rect(color, x - r, y - g / 2, 2 * r, g, 1.5)
        self.rect(color, x - g / 2, y - r, g, 2 * r, 1.5)

    def listo(self):
        return pygame.transform.smoothscale(self.s, self.tam)


# ---------- iconos (180 x 130) ----------
def icono(tipo, c):
    li, B, N = Lienzo(180, 130), CREMA, FONDO
    if tipo == "demo":
        for x, y in ((20, 80), (44, 80), (68, 80), (68, 56), (68, 32), (92, 32), (116, 32)):
            li.rect(B if (x, y) == (116, 32) else c, x, y, 21, 21, 3)
        li.circ(ROJO, 127, 91, 11)
    elif tipo == "nes":
        li.rect(B, 12, 32, 156, 68, 6)
        li.rect(N, 22, 46, 136, 44, 3)
        li.cruz(B, 48, 68, 15, 10)
        li.rect(B, 76, 70, 13, 5, 2)
        li.rect(B, 93, 70, 13, 5, 2)
        li.circ(c, 123, 72, 9)
        li.circ(c, 145, 72, 9)
    elif tipo == "snes":
        li.circ(B, 46, 66, 36)
        li.circ(B, 134, 66, 36)
        li.rect(B, 46, 34, 88, 50)
        li.cruz(N, 46, 66, 16, 10)
        li.rect(N, 76, 66, 12, 5, 2)
        li.rect(N, 93, 66, 12, 5, 2)
        for dx, dy, col in ((0, -15, (70, 144, 200)), (0, 15, DORADO), (-15, 0, (74, 168, 120)), (15, 0, ROJO)):
            li.circ(col, 134 + dx, 66 + dy, 7.5)
    elif tipo == "megadrive":
        li.circ(B, 46, 70, 38)
        li.circ(B, 134, 70, 38)
        li.rect(B, 40, 32, 100, 58, 22)
        li.circ(N, 46, 68, 23)
        li.cruz(B, 46, 68, 15, 9)
        li.rect(c, 82, 46, 18, 6, 3)
        for x, y in ((110, 80), (130, 70), (150, 60)):
            li.circ(N, x, y, 9)
            li.circ(c, x, y, 5.5)
    elif tipo == "gameboy":
        li.rect(B, 52, 3, 76, 124, 8)
        li.rect(N, 60, 11, 60, 48, 4)
        li.rect(c, 68, 17, 44, 36)
        li.cruz(N, 74, 82, 11, 8)
        li.circ(ROJO, 100, 86, 6.5)
        li.circ(ROJO, 115, 79, 6.5)
        li.rect(APAGADO, 76, 106, 11, 4, 2)
        li.rect(APAGADO, 91, 106, 11, 4, 2)
    elif tipo == "gba":
        li.rect(B, 8, 28, 164, 76, 28)
        li.rect(N, 48, 36, 84, 58, 5)
        li.rect(c, 56, 42, 68, 46)
        li.cruz(N, 29, 60, 12, 8)
        li.circ(ROJO, 146, 66, 7)
        li.circ(ROJO, 159, 54, 7)
    elif tipo == "n64":
        li.rect(B, 14, 22, 152, 46, 23)
        for x in (18, 75, 132):
            li.rect(B, x, 34, 30, 88 if x == 75 else 74, 15)
        li.cruz(N, 36, 46, 12, 8)
        li.circ(N, 90, 66, 12)
        li.circ(APAGADO, 90, 66, 7)
        li.circ(ROJO, 90, 36, 5)
        li.circ((70, 144, 200), 124, 56, 6.5)
        li.circ((74, 168, 120), 113, 43, 6.5)
        for dx, dy in ((0, -8), (0, 8), (-8, 0), (8, 0)):
            li.circ(DORADO, 148 + dx, 42 + dy, 4.5)
    elif tipo == "gamecube":
        li.circ(B, 42, 50, 32)
        li.circ(B, 138, 50, 32)
        li.rect(B, 42, 24, 96, 46, 16)
        li.poli(B, [(12, 56), (52, 78), (42, 118), (26, 122), (14, 104)])
        li.poli(B, [(168, 56), (128, 78), (138, 118), (154, 122), (166, 104)])
        li.circ(B, 66, 82, 17)
        li.circ(B, 114, 82, 17)
        li.circ(N, 42, 50, 17)
        li.circ(APAGADO, 42, 50, 11)
        li.cruz(N, 66, 82, 10, 7)
        li.circ(DORADO, 114, 82, 9)
        li.circ(APAGADO, 90, 48, 4)
        li.circ((74, 168, 120), 138, 50, 11)
        li.circ(ROJO, 121, 58, 5.5)
        li.rect(c, 153, 40, 7, 20, 3.5)
        li.rect(c, 127, 29, 20, 7, 3.5)
    elif tipo in ("ps1", "ps2"):
        li.rect(B, 26, 26, 128, 50, 22)
        li.poli(B, [(22, 48), (62, 70), (44, 112), (24, 116), (12, 104)])
        li.poli(B, [(158, 48), (118, 70), (136, 112), (156, 116), (168, 104)])
        li.circ(N, 48, 51, 20)
        li.cruz(B, 48, 51, 14, 8)
        li.circ(N, 132, 51, 20)
        li.circ((74, 168, 120), 132, 39, 5)
        li.circ((70, 144, 200), 132, 63, 5)
        li.circ((206, 120, 160), 120, 51, 5)
        li.circ(ROJO, 144, 51, 5)
        li.rect(APAGADO, 80, 50, 8, 5)
        li.poli(APAGADO, [(93, 48), (102, 52.5), (93, 57)])
        if tipo == "ps2":  # con los dos sticks
            for x in (70, 110):
                li.circ(B, x, 78, 18)
                li.circ(N, x, 78, 14)
                li.circ(c, x, 78, 9)
    elif tipo == "favoritos":
        puntos = []
        for i in range(10):
            r, a = (58 if i % 2 == 0 else 25), math.pi * i / 5 - math.pi / 2
            puntos.append((90 + r * math.cos(a), 68 + r * math.sin(a)))
        li.poli(c, puntos)
    elif tipo == "apagar":
        li.circ(B, 90, 70, 48)
        li.circ((0, 0, 0, 0), 90, 70, 34)
        li.rect((0, 0, 0, 0), 76, 10, 28, 46)
        li.rect(ROJO, 83, 12, 14, 52, 7)
    elif tipo == "controles":
        for i in range(8):
            a = math.pi * i / 4
            p, q = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
            li.poli(B, [(90 + p[0] * d + q[0] * t, 65 + p[1] * d + q[1] * t)
                        for d, t in ((38, -13), (60, -9), (60, 9), (38, 13))])
        li.circ(B, 90, 65, 45)
        li.circ(N, 90, 65, 29)
        li.cruz(c, 90, 65, 19, 12)
    else:  # palanca y botones: «arcade» y cualquier sistema que añadas
        li.rect(B, 14, 86, 152, 34, 8)
        li.linea(APAGADO, (54, 90), (66, 42), 8)
        li.circ(c, 68, 34, 20)
        li.circ(N, 108, 103, 10)
        li.circ(N, 138, 103, 10)
        li.circ(ROJO, 108, 101, 8)
        li.circ(DORADO, 138, 101, 8)
    return li.listo()


# ---------- máquina arcade ----------
def maquina(nombre, color, vacia=False):
    li = Lienzo(ANCHO_MAQ, ALTO_MAQ)
    oscuro, lado = mezclar(color, FONDO, 0.55), (34, 37, 52)
    li.rect(lado, 22, 8, 256, 460, 8)
    li.rect(mezclar(lado, color, 0.5), 22, 60, 8, 405)
    li.rect(mezclar(lado, color, 0.5), 270, 60, 8, 405)
    li.rect(oscuro, 14, 0, 272, 70, 9)  # marquesina
    li.rect(mezclar(color, CREMA, 0.12), 20, 6, 260, 58, 5)
    li.rect((8, 9, 15), 38, 78, 224, 178, 8)  # marco y pantalla
    li.rect(mezclar((24, 28, 44), color, 0.10), 50, 92, 200, 148, 12)
    li.poli(METAL, [(30, 262), (270, 262), (294, 316), (6, 316)])  # panel de control
    li.poli(oscuro, [(6, 316), (294, 316), (290, 332), (10, 332)])
    li.linea(APAGADO, (74, 296), (70, 272), 6)
    li.circ((16, 18, 28), 74, 297, 13)
    li.linea(APAGADO, (74, 296), (70, 270), 6)
    li.circ(color, 70, 264, 13)
    for x, y, c in ((138, 284, ROJO), (170, 278, DORADO), (202, 278, CREMA),
                    (144, 304, color), (178, 299, ROJO), (212, 299, DORADO)):
        li.circ((16, 18, 28), x, y + 2, 10)
        li.circ(c, x, y, 8.5)
    for k in range(3):  # franjas del frontal
        y = 372 + k * 26
        li.poli(mezclar(color, lado, k * 0.28), [(30, y + 44), (270, y - 34), (270, y - 8), (30, y + 70)])
    li.rect(lado, 22, 464, 256, 6)
    li.rect((12, 14, 22), 116, 366, 68, 84, 5)  # puerta de monedas
    for x in (130, 156):
        li.rect(METAL, x, 378, 14, 24, 3)
        li.rect(ROJO if not vacia else METAL, x + 5, 382, 4, 14)
    li.rect(METAL, 130, 416, 40, 22, 3)
    li.rect((10, 12, 18), 30, 466, 240, 14, 3)
    s = li.listo()
    rotulo = texto_ajustado(nombre, 30, FONDO, 238)
    s.blit(rotulo, rotulo.get_rect(center=(150, 35)))
    return s


# ---------- panel de control en vivo ----------
def _boton(p, color, pos, r, encendido, objetivo, etiqueta=None, latido=0.0):
    pygame.draw.circle(p, (8, 9, 15), (pos[0], pos[1] + 4), r + 3)
    if objetivo:
        pygame.draw.circle(p, CREMA, pos, r + 6 + round(4 * latido), 4)
    relleno = mezclar(color, (255, 255, 255), 0.45) if encendido else mezclar(color, FONDO, 0.45)
    pygame.draw.circle(p, relleno, pos, r)
    if etiqueta:
        t = texto_ajustado(etiqueta, 17, FONDO if encendido else CREMA, 2 * r - 4)
        p.blit(t, t.get_rect(center=pos))


def _tecla(p, rect, encendido, objetivo, etiqueta, color, latido):
    rect = pygame.Rect(rect)
    if objetivo:
        pygame.draw.rect(p, CREMA, rect.inflate(12 + 6 * latido, 12 + 6 * latido), 4, 12)
    pygame.draw.rect(p, mezclar(color, (255, 255, 255), 0.45) if encendido else METAL, rect, border_radius=7)
    t = texto_ajustado(etiqueta, 14, FONDO if encendido else CREMA, rect.w - 6)
    p.blit(t, t.get_rect(center=rect.center))


def panel(p, x, y, aspecto, color, activas, ejes, objetivo, latido):
    """Dibuja el dispositivo (460 x 330) con lo que se está pulsando encendido."""
    dx = ("derecha" in activas) - ("izquierda" in activas)
    dy = ("abajo" in activas) - ("arriba" in activas)
    caras = {"b": (70, 144, 200), "a": ROJO, "y": (206, 120, 160), "x": (74, 168, 120)}

    def es(a):
        return a in activas, a == objetivo

    def flechas(cx, cy, d):
        for a, ux, uy in (("arriba", 0, -1), ("abajo", 0, 1), ("izquierda", -1, 0), ("derecha", 1, 0)):
            on, obj = es(a)
            px, py = cx + ux * d, cy + uy * d
            tam = 12 + (4 * latido if obj else 0)
            puntos = [(px + ux * tam, py + uy * tam),
                      (px - ux * tam * .6 + uy * tam, py - uy * tam * .6 + ux * tam),
                      (px - ux * tam * .6 - uy * tam, py - uy * tam * .6 - ux * tam)]
            pygame.draw.polygon(p, CREMA if obj or on else METAL, puntos)

    if aspecto == "arcade":
        pygame.draw.polygon(p, (34, 37, 52), [(x + 20, y + 50), (x + 440, y + 50), (x + 460, y + 320), (x, y + 320)])
        pygame.draw.polygon(p, mezclar(color, FONDO, 0.3), [(x, y + 320), (x + 460, y + 320), (x + 456, y + 336), (x + 4, y + 336)])
        _tecla(p, (x + 46, y + 70, 88, 34), *es("select"), "Moneda", color, latido)
        _tecla(p, (x + 186, y + 70, 88, 34), *es("start"), "Start", color, latido)
        _tecla(p, (x + 326, y + 70, 88, 34), *es("salir"), "Salir", color, latido)
        cx, cy = x + 92, y + 212
        pygame.draw.circle(p, (14, 16, 25), (cx, cy), 44)
        flechas(cx, cy, 62)
        fin = (cx + dx * 22, cy - 14 + dy * 22)
        pygame.draw.line(p, APAGADO, (cx, cy), fin, 12)
        pygame.draw.circle(p, (8, 9, 15), (fin[0], fin[1] + 4), 27)
        pygame.draw.circle(p, mezclar(color, (255, 255, 255), 0.35 if dx or dy else 0), fin, 26)
        for i, a in enumerate(("y", "x", "l", "l2", "b", "a", "r", "r2")):
            col, fila = i % 4, i // 4
            pos = (x + 204 + col * 68 - fila * 8, y + 178 + fila * 74 - (0, 14, 14, 6)[col])
            _boton(p, (ROJO, DORADO)[fila], pos, 25, *es(a), str(i + 1), latido)
        return

    cuerpo = (34, 37, 52)
    for a, rx in (("l2", 70), ("r2", 310)):
        _tecla(p, (x + rx, y + 8, 80, 30), *es(a), a.upper(), color, latido)
    for a, rx in (("l", 58), ("r", 298)):
        _tecla(p, (x + rx, y + 46, 104, 28), *es(a), a.upper() + "1", color, latido)
    pygame.draw.rect(p, cuerpo, (x + 40, y + 70, 380, 160), border_radius=70)
    for lado in (-1, 1):
        c = x + 230
        pygame.draw.polygon(p, cuerpo, [(c + lado * 186, y + 130), (c + lado * 96, y + 224),
                                        (c + lado * 142, y + 318), (c + lado * 196, y + 318), (c + lado * 222, y + 290)])
        pygame.draw.circle(p, cuerpo, (c + lado * 180, y + 290), 41)
    cx, cy = x + 112, y + 146
    pygame.draw.rect(p, METAL, (cx - 40, cy - 13, 80, 26), border_radius=5)
    pygame.draw.rect(p, METAL, (cx - 13, cy - 40, 26, 80), border_radius=5)
    for a, ux, uy in (("arriba", 0, -1), ("abajo", 0, 1), ("izquierda", -1, 0), ("derecha", 1, 0)):
        on, obj = es(a)
        r = pygame.Rect(0, 0, 24, 24)
        r.center = (cx + ux * 27, cy + uy * 27)
        if on:
            pygame.draw.rect(p, mezclar(color, (255, 255, 255), 0.45), r, border_radius=4)
        if obj:
            pygame.draw.rect(p, CREMA, r.inflate(8 + 6 * latido, 8 + 6 * latido), 4, 6)
    for a, ux, uy, t in (("x", 0, -1, "△"), ("b", 0, 1, "✕"), ("y", -1, 0, "□"), ("a", 1, 0, "○")):
        _boton(p, caras[a], (x + 348 + ux * 36, y + 146 + uy * 36), 18, *es(a), t, latido)
    _tecla(p, (x + 170, y + 112, 54, 24), *es("select"), "Select", color, latido)
    _tecla(p, (x + 236, y + 112, 54, 24), *es("start"), "Start", color, latido)
    _tecla(p, (x + 186, y + 150, 88, 26), *es("salir"), "Salir", color, latido)
    for nombre, sx in (("l", 172), ("r", 288)):
        ex, ey = ejes.get(nombre + "x", 0), ejes.get(nombre + "y", 0)
        pygame.draw.circle(p, (14, 16, 25), (x + sx, y + 222), 32)
        movido = abs(ex) > 0.25 or abs(ey) > 0.25
        pygame.draw.circle(p, mezclar(color, (255, 255, 255), 0.4) if movido else METAL,
                           (x + sx + round(ex * 13), y + 222 + round(ey * 13)), 22)
