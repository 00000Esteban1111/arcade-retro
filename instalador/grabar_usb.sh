#!/bin/bash
# Graba la ISO de la arcade en un USB y comprueba que ha quedado igual. BORRA EL USB.
#   sudo bash grabar_usb.sh /dev/disk/by-id/usb-...
set -eu
ISO="$(dirname "$(readlink -f "$0")")/salida/arcade.iso"
case "${1:-}" in
    /dev/disk/by-id/usb-*-part*) echo "Indica el USB entero, no una partición."; exit 1;;
    /dev/disk/by-id/usb-*) ;;
    *) echo "Indica el USB: /dev/disk/by-id/usb-..."; exit 1;;
esac
[ "$(id -u)" = 0 ] || { echo "Hay que ejecutarlo con sudo."; exit 1; }
[ -b "$1" ] || { echo "Ese USB no está conectado."; exit 1; }
DISCO=$(readlink -f "$1")
[ "$(lsblk -dno TYPE "$DISCO")" = disk ] && [ "$(lsblk -dno TRAN "$DISCO")" = usb ] \
    || { echo "$DISCO no es un USB: no se toca."; exit 1; }
TAM=$(stat -c %s "$ISO")
[ "$(blockdev --getsize64 "$DISCO")" -ge "$TAM" ] || { echo "La ISO no cabe en ese USB."; exit 1; }

echo "Grabando en: $(lsblk -dno MODEL,SIZE "$DISCO") ($DISCO). No lo desconectes."
for p in $(lsblk -nrpo NAME "$DISCO" | tail -n +2); do
    avisado=
    while findmnt -n "$p" > /dev/null && ! umount "$p" 2> /dev/null; do
        [ -n "$avisado" ] || echo "El USB esta abierto en otro programa: cierra la ventana de Archivos. Espero..."
        avisado=1
        sleep 2
    done
done
wipefs -aq "$DISCO"
dd if="$ISO" of="$DISCO" bs=4M oflag=direct conv=fsync status=progress
sync
blockdev --flushbufs "$DISCO"
echo "Comprobando la grabacion (tarda unos minutos)..."
if cmp -n "$TAM" "$ISO" "$DISCO"; then
    echo "USB LISTO: grabado y comprobado."
else
    echo "ERROR: la grabacion no coincide. Prueba otra vez o con otro USB."
    exit 1
fi
