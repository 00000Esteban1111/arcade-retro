#!/usr/bin/env python3
"""Crea la ISO que instala la arcade como único sistema de un ordenador.

    python3 crear_iso.py               con tus juegos y BIOS dentro (solo para ti)
    python3 crear_iso.py --sin-juegos  solo el programa y los juegos de prueba

No necesita permisos de administrador ni cambia nada de este ordenador: lo que
descarga queda en instalador/cache y la ISO en instalador/salida.
"""
import argparse
import getpass
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ARCADE, CACHE, SISTEMA, SALIDA = AQUI.parent, AQUI / "cache", AQUI / "sistema", AQUI / "salida"
NOMBRE_BASE = "ubuntu-26.04.1-live-server-amd64.iso"
URL_BASE = f"https://releases.ubuntu.com/26.04/{NOMBRE_BASE}"
SHA_BASE = "cc8a95cde20f6ced61a322420de00f10cc3c90ced545daa46cb9c1a117f1d927"
VERSION = "resolute"
FUENTES = f"""Types: deb
URIs: http://archive.ubuntu.com/ubuntu
Suites: {VERSION} {VERSION}-updates {VERSION}-security
Components: main universe restricted multiverse
Architectures: amd64
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
"""
XORRISO = ["xorriso", "libisoburn1t64", "libburn4t64", "libisofs6t64"]
NO_COPIAR = {"instalador", "__pycache__", "docs", ".git", ".gitignore", "README.md", "LICENSE", "logs", "cache", "Cache", "pulse",
             "textures", "TimePlayed.ini"}
COMPRIMIDOS = {".7z", ".rar", ".parte", ".part", ".crdownload"}


def ejecutar(*orden, **opciones):
    return subprocess.run([str(x) for x in orden], check=True, **opciones)


def huella(ruta, tipo="sha256"):
    with open(ruta, "rb") as f:
        return hashlib.file_digest(f, tipo).hexdigest()


def bajar_base():
    iso = CACHE / NOMBRE_BASE
    if not iso.exists():
        print("Descargando Ubuntu (2,7 GB)…", flush=True)
        parcial = iso.with_suffix(".parte")
        ejecutar("curl", "-fSL", "-C", "-", "-o", parcial, URL_BASE)
        parcial.replace(iso)
    if huella(iso) != SHA_BASE:
        sys.exit(f"La imagen de Ubuntu está dañada. Borra {iso} y vuelve a empezar.")
    return iso


class Xorriso:
    """El programa que monta la ISO, sacado de su paquete sin instalarlo."""

    def __init__(self):
        raiz = CACHE / "xorriso"
        if not (raiz / "usr/bin/xorriso").exists():
            debs = CACHE / "xorriso-debs"
            debs.mkdir(parents=True, exist_ok=True)
            ejecutar("apt-get", "download", *XORRISO, cwd=debs, stdout=subprocess.DEVNULL)
            for d in debs.glob("*.deb"):
                ejecutar("dpkg-deb", "-x", d, raiz)
        self.programa = raiz / "usr/bin/xorriso"
        self.entorno = dict(os.environ, LD_LIBRARY_PATH=str(raiz / "usr/lib/x86_64-linux-gnu"))

    def __call__(self, *orden):
        ejecutar(self.programa, "-report_about", "WARNING", *orden, env=self.entorno)


def estado_base(iso, xorriso):
    """La lista de paquetes que ya trae la base, para bajar solo los que faltan."""
    estado = CACHE / "base/estado-dpkg"
    if not estado.exists():
        estado.parent.mkdir(parents=True, exist_ok=True)
        imagen, carpeta = CACHE / "base/sistema.squashfs", CACHE / "base/raiz"
        xorriso("-osirrox", "on", "-indev", iso, "-extract",
                "/casper/ubuntu-server-minimal.squashfs", imagen)
        ejecutar("unsquashfs", "-no-xattrs", "-f", "-d", carpeta, imagen, "var/lib/dpkg/status",
                 stdout=subprocess.DEVNULL)
        shutil.copy(carpeta / "var/lib/dpkg/status", estado)
        imagen.chmod(0o644)
        imagen.unlink()
        shutil.rmtree(carpeta)
    return estado


def bajar_paquetes(estado):
    """Descarga los programas y todo lo que necesitan, y prepara su índice."""
    apt, debs = CACHE / "apt", CACHE / "paquetes"
    for c in ("lists/partial", "etc/sources.list.d", "etc/preferences.d", "etc/apt.conf.d", "estado"):
        (apt / c).mkdir(parents=True, exist_ok=True)
    (debs / "partial").mkdir(parents=True, exist_ok=True)
    shutil.copy(estado, apt / "estado/status")
    (apt / "etc/sources.list.d/ubuntu.sources").write_text(FUENTES)
    for viejo in (apt / "etc/sources.list.d").glob("*"):
        if viejo.name != "ubuntu.sources":
            viejo.unlink()
    opciones = []
    for clave, valor in {
            "Dir::State": apt / "estado", "Dir::State::status": apt / "estado/status",
            "Dir::State::lists": apt / "lists", "Dir::Cache": apt, "Dir::Cache::archives": debs,
            "Dir::Etc": apt / "etc", "Dir::Etc::sourcelist": "/dev/null",
            "Dir::Etc::sourceparts": apt / "etc/sources.list.d", "Debug::NoLocking": 1,
            "Acquire::Languages": "none", "APT::Architecture": "amd64",
            "APT::Architectures::": "amd64"}.items():
        opciones += ["-o", f"{clave}={valor}"]
    nombres = " ".join(x for x in (SISTEMA / "paquetes.txt").read_text().splitlines()
                       if not x.startswith("#")).split()
    print("Descargando los emuladores (unos 700 MB la primera vez)…", flush=True)
    ejecutar("apt-get", *opciones, "-qq", "update")
    orden = ["apt-get", *opciones, "-y", "--no-install-recommends", "install", *nombres]
    uris = ejecutar(*orden, "--print-uris", capture_output=True, text=True).stdout
    quiero = {x.split()[1] for x in uris.splitlines() if x.startswith("'")}
    ejecutar(*orden, "-qq", "--download-only", stdout=subprocess.DEVNULL)
    # --print-uris no nombra los que ya estaban descargados: se calcula la lista completa aparte
    simulacion = ejecutar("apt-get", *opciones, "-s", "--no-install-recommends", "install", *nombres,
                          capture_output=True, text=True).stdout
    necesarios = {x.split()[1].split(":")[0] for x in simulacion.splitlines() if x.startswith("Inst ")}
    indice, vistos = [], {}
    for deb in sorted(debs.glob("*.deb"), key=lambda d: d.stat().st_mtime):
        ficha = ejecutar("dpkg-deb", "-f", deb, capture_output=True, text=True).stdout.strip()
        nombre = next(x[9:] for x in ficha.splitlines() if x.startswith("Package: "))
        if nombre not in necesarios:
            deb.unlink()  # de una versión anterior de la lista
            continue
        if nombre in vistos and deb.name not in quiero:
            deb.unlink()
            continue
        if nombre in vistos:
            vistos[nombre].unlink()
            indice = [x for x in indice if not x.startswith(f"Package: {nombre}\n")]
        vistos[nombre] = deb
        indice.append(f"{ficha}\nFilename: ./{deb.name}\nSize: {deb.stat().st_size}\nSHA256: {huella(deb)}\n")
    if falta := necesarios - set(vistos):
        sys.exit(f"Faltan paquetes por descargar: {', '.join(sorted(falta))}")
    (debs / "Packages").write_text("\n".join(indice) + "\n")
    print(f"{len(vistos)} paquetes listos", flush=True)
    return debs


def copiar_arcade(destino, con_juegos):
    """Prepara la carpeta Arcade de la máquina. Enlaza los archivos para no duplicar los juegos."""
    def saltar(carpeta, nombres):
        dentro = Path(carpeta).relative_to(ARCADE).parts
        fuera = {n for n in nombres if n in NO_COPIAR}
        if dentro[:1] == ("roms",) and dentro[1:2] != ("arcade",):
            fuera |= {n for n in nombres if Path(n).suffix.lower() in COMPRIMIDOS}
        if not con_juegos:
            if dentro == ("roms",):
                fuera |= set(nombres) - {"demo"}
            if not dentro:
                fuera |= {"bios", "config", "datos.json"}
        return fuera

    def enlazar(a, b):
        try:
            os.link(a, b)
        except OSError:
            shutil.copy2(a, b)

    shutil.copytree(ARCADE, destino, ignore=saltar, copy_function=enlazar)
    (destino / "bios").mkdir(exist_ok=True)


def main():
    p = argparse.ArgumentParser(description="Crea la ISO de instalación de la arcade.")
    p.add_argument("--sin-juegos", action="store_true", help="no incluir tus juegos ni BIOS")
    p.add_argument("--pedir-clave", action="store_true",
                   help="elegir la contraseña de mantenimiento (si no, es «arcade»)")
    args = p.parse_args()
    clave = getpass.getpass("Contraseña de mantenimiento: ") if args.pedir_clave else "arcade"
    CACHE.mkdir(exist_ok=True)
    SALIDA.mkdir(exist_ok=True)

    xorriso, iso = Xorriso(), bajar_base()
    debs = bajar_paquetes(estado_base(iso, xorriso))
    ejecutar(sys.executable, AQUI / "logo.py", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    obra = CACHE / "obra"
    shutil.rmtree(obra, ignore_errors=True)
    shutil.copytree(SISTEMA, obra / "sistema")
    cifrada = ejecutar("openssl", "passwd", "-6", "-stdin", input=clave, capture_output=True, text=True).stdout
    (obra / "sistema/clave").write_text(cifrada.strip())
    nube = obra / "sistema/nube"
    nube.mkdir()
    shutil.move(obra / "sistema/autoinstall.yaml", nube / "user-data")
    (nube / "meta-data").write_text("")
    copiar_arcade(obra / "Arcade", not args.sin_juegos)

    # La comprobación de la ISO al arrancar tiene que conocer el menú nuevo
    sumas = obra / "md5sum.txt"
    xorriso("-osirrox", "on", "-indev", iso, "-extract", "/md5sum.txt", sumas)
    sumas.chmod(0o644)
    grub = obra / "sistema/grub.cfg"
    sumas.write_text("".join(f"{huella(grub, 'md5')}  ./boot/grub/grub.cfg\n" if "./boot/grub/grub.cfg" in x else x
                             for x in sumas.read_text().splitlines(True)))

    final = SALIDA / ("arcade-sin-juegos.iso" if args.sin_juegos else "arcade.iso")
    parcial = final.with_suffix(".parte")
    parcial.unlink(missing_ok=True)
    print("Montando la ISO…", flush=True)
    xorriso("-indev", iso, "-outdev", parcial, "-volid", "ARCADE",
            "-map", grub, "/boot/grub/grub.cfg", "-map", sumas, "/md5sum.txt",
            "-map", obra / "sistema", "/arcade/sistema", "-map", obra / "Arcade", "/arcade/Arcade",
            "-map", debs, "/arcade/paquetes", "-rm_r", "/arcade/paquetes/partial", "--",
            "-boot_image", "any", "replay", "-commit")
    parcial.replace(final)
    shutil.rmtree(obra)
    print(f"Lista: {final}  ({final.stat().st_size / 1e9:.1f} GB)")
    if not args.sin_juegos:
        print("Lleva dentro tus juegos y BIOS: es solo para ti, no la compartas.")


if __name__ == "__main__":
    main()
