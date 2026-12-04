# Instalar la arcade en un ordenador

**Borra por completo el disco que elijas.** Saca antes lo que quieras conservar.

1. Graba `salida/arcade.iso` en un USB de 16 GB o más (el USB también se borra).
   En Ubuntu: aplicación **Discos** → elige el USB → menú ⋮ → **Restaurar imagen de disco**.
   En Windows: **Rufus**, en modo «imagen DD».
2. Conecta el USB al ordenador arcade, enciéndelo y abre el menú de arranque
   (suele ser F12, F11, F9 o Esc). Elige el USB. Para instalar hace falta un teclado.
3. Elige **Instalar ARCADE**, escribe el número del disco y después `BORRAR`.
4. Tarda más o menos con la velocidad del USB. Al terminar se apaga solo: quita el USB y enciende.

## Después

- Para apagar: máquina **Apagar** de la rueda, o Esc en la rueda y Enter dos veces.
- El volumen está en **Controles → Volumen general**.
- Terminal de mantenimiento: Ctrl+Alt+F2, usuario `arcade`, contraseña `arcade`
  (cámbiala con `passwd`). Para volver al menú: Ctrl+Alt+F1.
- Internet solo por cable y solo para las carátulas. Para jugar no hace falta.

## Rehacer la ISO (si cambias juegos o el programa)

    python3 ~/Arcade/instalador/crear_iso.py               con tus juegos y BIOS
    python3 ~/Arcade/instalador/crear_iso.py --sin-juegos  sin ellos, para compartir

La ISO con juegos y BIOS es solo para ti: no la compartas.

`cache/` guarda lo descargado (unos 4 GB) para no bajarlo otra vez. Se puede borrar.
