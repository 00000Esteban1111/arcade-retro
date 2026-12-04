"""Crea el logotipo de encendido con las mismas máquinas del menú."""
import os
import sys
from pathlib import Path
os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pygame  # noqa: E402
from dibujo import PANTALLA_MAQ, icono, maquina  # noqa: E402

pygame.init()
pygame.display.set_mode((10, 10))
s = maquina("ARCADE", (226, 122, 48))
i = icono("arcade", (226, 122, 48))
s.blit(i, i.get_rect(center=PANTALLA_MAQ))
pygame.image.save(s, str(Path(__file__).parent / "sistema/plymouth/logo.png"))
