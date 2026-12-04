"""Serpiente: juego de prueba. Flechas o joystick; Esc o Select+Start para volver."""
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import controles  # los mismos controles que el menú
import pygame

pygame.init()
completa = pygame.FULLSCREEN if os.environ.get("ARCADE_COMPLETA") else 0
p = pygame.display.set_mode((960, 720), pygame.SCALED | completa)
pygame.display.set_caption("Serpiente")
fuente, reloj = pygame.font.Font(None, 48), pygame.time.Clock()
C, COLS, FILAS = 40, 24, 18
entradas = controles.Entradas()
RUMBOS = {"arriba": (0, -1), "abajo": (0, 1), "izquierda": (-1, 0), "derecha": (1, 0)}


def nueva():
    return [(8, 9), (7, 9), (6, 9)], (1, 0), (16, 9)


cuerpo, rumbo, fruta = nueva()
giros, muerto, t, abierto = [], False, 0, True
while abierto:
    t += reloj.tick(60)
    eventos = pygame.event.get()
    if any(e.type == pygame.QUIT for e in eventos):
        abierto = False
    for accion in entradas.procesar(eventos):
        giro = RUMBOS.get(accion)
        if accion == "salir":
            abierto = False
        if muerto and accion in ("start", "a", "b"):
            cuerpo, rumbo, fruta = nueva()
            giros, muerto = [], False
        elif giro and len(giros) < 2:
            previo = giros[-1] if giros else rumbo
            if giro != previo and giro != (-previo[0], -previo[1]):
                giros.append(giro)

    if not muerto and t > max(60, 130 - 2 * len(cuerpo)):
        t = 0
        if giros:
            rumbo = giros.pop(0)
        cabeza = cuerpo[0][0] + rumbo[0], cuerpo[0][1] + rumbo[1]
        come = cabeza == fruta
        resto = cuerpo if come else cuerpo[:-1]
        if cabeza in resto or not (0 <= cabeza[0] < COLS and 0 <= cabeza[1] < FILAS):
            muerto = True
        else:
            cuerpo = [cabeza] + resto
            if come:
                fruta = random.choice([(x, y) for x in range(COLS) for y in range(FILAS)
                                       if (x, y) not in cuerpo])

    p.fill((17, 20, 31))
    p.fill((214, 64, 52), (fruta[0] * C + 6, fruta[1] * C + 6, C - 12, C - 12))
    for i, (x, y) in enumerate(cuerpo):
        p.fill((246, 234, 208) if i == 0 else (74, 168, 120), (x * C + 2, y * C + 2, C - 4, C - 4))
    p.blit(fuente.render(str(len(cuerpo) - 3), True, (246, 234, 208)), (20, 16))
    if muerto:
        r = fuente.render("Fin. Enter o un botón para repetir", True, (246, 234, 208))
        p.blit(r, r.get_rect(center=(480, 360)))
    pygame.display.flip()
pygame.quit()
