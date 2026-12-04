#!/usr/bin/env python3
"""Pregunta, en español, en qué disco se instala la arcade. Sin un «BORRAR» escrito no toca nada."""
import json
import subprocess
import sys
from pathlib import Path

CONFIG = Path("/autoinstall.yaml")
ARCADE = Path("/cdrom/arcade/Arcade")
# El sistema y los emuladores (unos 9 GB), los juegos y sitio para partidas y actualizaciones
MINIMO = 16 * 10**9 + sum(f.stat().st_size for f in ARCADE.rglob("*") if f.is_file())
NARANJA, ROJO, NORMAL = "\033[1;33m", "\033[1;31m", "\033[0m"


def salida(*orden):
    return subprocess.run(orden, capture_output=True, text=True).stdout


def tamano(n):
    return f"{n / 1e12:.1f} TB" if n >= 1e12 else f"{n / 1e9:.0f} GB"


def dentro_de(d):
    """El disco con todas sus particiones, a cualquier nivel."""
    return [d] + [x for hijo in d.get("children", []) for x in dentro_de(hijo)]


def buscar_discos():
    """Los discos donde cabe, sin contar el USB desde el que se está instalando."""
    usb = set(salida("lsblk", "-nrso", "KNAME", salida("findmnt", "-nvo", "SOURCE", "/cdrom").strip()).split())
    discos = []
    campos = "NAME,KNAME,PATH,TYPE,SIZE,MODEL,TRAN,RO,LABEL,FSTYPE"
    for d in json.loads(salida("lsblk", "-Jbo", campos))["blockdevices"]:
        if d["type"] != "disk" or d["ro"] or d["kname"] in usb or int(d["size"]) < MINIMO:
            continue
        if d["kname"].startswith(("zram", "ram", "loop", "fd")):
            continue
        partes = dentro_de(d)
        tipos = {p.get("fstype") for p in partes}
        nombres = [p["label"] for p in partes if p.get("label")]
        d["dentro"] = ("Windows o datos de Windows" if tipos & {"ntfs", "BitLocker"}
                       else "otro sistema Linux" if tipos & {"ext4", "btrfs", "xfs", "LVM2_member", "crypto_LUKS"}
                       else "archivos" if tipos - {None} or len(partes) > 1 else "nada reconocible")
        if nombres:
            d["dentro"] += f" ({', '.join(nombres)})"
        discos.append(d)
    return discos


def cancelar():
    print("\n  Cancelado: no se ha borrado nada. El ordenador se va a apagar.")
    subprocess.run(["sleep", "4"])
    subprocess.run(["systemctl", "poweroff", "--force"])
    subprocess.run(["sleep", "60"])
    sys.exit(1)


def main():
    while True:
        discos = buscar_discos()
        print(f"\033[2J\033[H\n  {NARANJA}INSTALAR LA ARCADE{NORMAL}\n")
        if not discos:
            print(f"  No hay ningún disco de al menos {tamano(MINIMO)} donde instalarla.")
            input("  Pulsa Enter para apagar. ")
            cancelar()
        print("  Elige el disco. La arcade lo ocupará entero y será el único sistema.\n")
        for i, d in enumerate(discos, 1):
            externo = "  [USB externo]" if d["tran"] == "usb" else ""
            print(f"    {i}.  {tamano(int(d['size'])):>8}   {(d['model'] or 'Disco').strip()}{externo}")
            print(f"                   Ahora contiene: {d['dentro']}\n")
        r = input("  Escribe el número del disco y pulsa Enter (0 para cancelar): ").strip()
        if r == "0":
            cancelar()
        if not r.isdigit() or not 1 <= int(r) <= len(discos):
            continue
        d = discos[int(r) - 1]
        print(f"\n  {ROJO}SE BORRARÁ TODO lo que hay en: {tamano(int(d['size']))} {(d['model'] or '').strip()}{NORMAL}")
        print("  No se puede deshacer.\n")
        if input("  Escribe BORRAR para empezar, u otra cosa para volver: ").strip().upper() == "BORRAR":
            break
    texto = CONFIG.read_text()
    if texto.count("DISCO_ELEGIDO") != 1:
        sys.exit("El archivo de instalación no es el esperado")
    CONFIG.write_text(texto.replace("DISCO_ELEGIDO", d["path"]))
    print("\033[2J\033[H\n  Instalando. Tarda unos minutos y al final el ordenador se apaga solo.\n")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        cancelar()
