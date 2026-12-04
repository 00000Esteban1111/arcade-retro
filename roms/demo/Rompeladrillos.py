"""Rompeladrillos: juego de prueba. Flechas o joystick; Esc o Select+Start para volver."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import controles  # los mismos controles que el menú
import pygame

pygame.init()
completa = pygame.FULLSCREEN if os.environ.get("ARCADE_COMPLETA") else 0
p = pygame.display.set_mode((960, 720), pygame.SCALED | completa)
pygame.display.set_caption("Rompeladrillos")
fuente, reloj = pygame.font.Font(None, 48), pygame.time.Clock()
COLORES = [(214, 64, 52), (226, 122, 48), (232, 178, 58), (74, 168, 120), (70, 134, 190)]
entradas = controles.Entradas()


def nueva():
    muro = [(pygame.Rect(20 + x * 92, 80 + y * 36, 86, 30), COLORES[y])
            for y in range(5) for x in range(10)]
    return muro, pygame.Rect(410, 670, 140, 16), 3


def saque():
    return pygame.Rect(472, 440, 16, 16), [4, 6]


muro, pala, vidas = nueva()
bola, vel = saque()
abierto = True
while abierto:
    reloj.tick(60)
    fin = vidas == 0 or not muro
    eventos = pygame.event.get()
    if any(e.type == pygame.QUIT for e in eventos):
        abierto = False
    for accion in entradas.procesar(eventos):
        if accion == "salir":
            abierto = False
        if fin and accion in ("start", "a", "b"):
            muro, pala, vidas = nueva()
            bola, vel = saque()
            fin = False

    activas = entradas.activas()
    mover = ("derecha" in activas) - ("izquierda" in activas)
    for m in entradas.mandos:
        if abs(m.eje("lx")) > 0.25:
            mover = m.eje("lx")  # con stick, la pala va más o menos rápido
    pala.x = max(0, min(960 - pala.w, pala.x + round(mover * 11)))

    if not fin:
        for eje in (0, 1):
            bola[eje] += vel[eje]
            toque = bola.collidelist([r for r, _ in muro])
            if toque >= 0:
                muro.pop(toque)
                vel[eje] = -vel[eje]
        if bola.left < 0 or bola.right > 960:
            vel[0] = abs(vel[0]) if bola.left < 0 else -abs(vel[0])
        if bola.top < 0:
            vel[1] = abs(vel[1])
        if bola.colliderect(pala) and vel[1] > 0:
            vel = [round((bola.centerx - pala.centerx) / 10) or 1, -abs(vel[1])]
        if bola.top > 720:
            vidas -= 1
            bola, vel = saque()

    p.fill((17, 20, 31))
    for r, color in muro:
        p.fill(color, r)
    p.fill((246, 234, 208), pala)
    p.fill((246, 234, 208), bola)
    p.blit(fuente.render(f"Vidas {vidas}", True, (246, 234, 208)), (20, 20))
    if fin:
        texto = "¡Ganaste!" if not muro else "Fin."
        r = fuente.render(texto + " Enter o un botón para repetir", True, (246, 234, 208))
        p.blit(r, r.get_rect(center=(480, 440)))
    pygame.display.flip()
pygame.quit()
