# Arcade

Un sistema para montar tu propia máquina recreativa: un menú giratorio hecho en Python que
lanza emuladores de consolas clásicas, y un instalador que convierte cualquier PC en una
arcade que enciende directamente en el menú.

![Rueda de consolas](docs/rueda.png)

## Qué hace

- **Rueda de máquinas arcade** animada, dibujada por código con pygame, sin imágenes.
- **Una sola configuración de controles para todos los emuladores.** Configuras el teclado,
  el mando o la palanca una vez, y el menú escribe los archivos de RetroArch, Mupen64Plus,
  Dolphin y PCSX2.
- **Salida universal:** el mismo botón cierra cualquier juego y vuelve al menú.
- **Juegos y carátulas automáticos:** al copiar un juego aparece solo y busca su carátula.
- **Instalador propio:** genera una ISO que instala Ubuntu sin escritorio, los emuladores y el
  menú, sin necesitar internet durante la instalación.

| Juegos | Controles |
|---|---|
| ![Lista de juegos](docs/juegos.png) | ![Controles](docs/controles.png) |

## Consolas

| Consola | Emulador |
|---|---|
| NES, Super Nintendo, Mega Drive, Game Boy, Game Boy Advance, PlayStation | RetroArch |
| Nintendo 64 | Mupen64Plus |
| GameCube | Dolphin |
| PlayStation 2 | PCSX2 |
| Recreativas | MAME |

Las consolas se definen en [`sistemas.json`](sistemas.json): se pueden añadir más sin tocar el código.

## Probarlo

Necesita Ubuntu 26.04. La carpeta tiene que llamarse `Arcade` y estar en tu carpeta personal.

```bash
sudo apt install python3-pygame
python3 ~/Arcade/arcade.py --pantalla-completa
```

Trae dos juegos propios, Serpiente y Rompeladrillos. Si falta un emulador, el menú dice qué
paquete hay que instalar.

**Teclas:** flechas para moverse, Enter para entrar, Esc para volver, F para favoritos.

## Instalarlo en un ordenador

```bash
python3 ~/Arcade/instalador/crear_iso.py --sin-juegos
```

Crea la ISO sin permisos de administrador. **Al instalarla se borra el disco que elijas.**
Los pasos están en [`instalador/LEEME.md`](instalador/LEEME.md).

## Cómo está organizado

| Archivo | Para qué sirve |
|---|---|
| `arcade.py` | El menú: vistas, animaciones y lanzamiento de juegos |
| `controles.py` | Mandos y teclado, configuración de cada emulador y salida universal |
| `dibujo.py` | Máquinas, iconos y paneles de control |
| `caratulas.py` | Búsqueda de carátulas en la colección de Libretro |
| `instalador/` | Creación de la ISO y preparación del sistema |

## Estado

La instalación está probada en máquina virtual, en modo UEFI y BIOS. Falta probarla en más
ordenadores reales y con más mandos y placas arcade.

## Juegos y BIOS

Este proyecto **no incluye juegos comerciales ni BIOS**, y no ayuda a conseguirlos. Usa solo
copias de juegos y consolas que sean tuyos. Las marcas mencionadas son de sus propietarios.

## Licencia

El código tiene licencia [MIT](LICENSE): puedes usarlo y modificarlo si mantienes el aviso de
autoría. Los emuladores y Ubuntu tienen sus propias licencias.
