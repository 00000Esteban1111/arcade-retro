#!/bin/bash
# Se ejecuta dentro del sistema recién instalado y lo convierte en una máquina arcade.
set -eux
ORIGEN=/mnt/arcade
SIS=$ORIGEN/sistema
export DEBIAN_FRONTEND=noninteractive

# ---------- programas, solo desde la ISO ----------
LISTA=$(mktemp -d)
echo "deb [trusted=yes] file:$ORIGEN/paquetes ./" > "$LISTA/arcade.list"
APT="apt-get -o Dir::Etc::sourcelist=/dev/null -o Dir::Etc::sourceparts=$LISTA -o APT::Sandbox::User=root"
$APT update
$APT install -y --no-install-recommends $(grep -v '^#' "$SIS/paquetes.txt")
rm -rf "$LISTA"
rm -f /var/lib/apt/lists/*arcade*

# ---------- usuario y menú ----------
echo arcade > /etc/hostname
grep -q '127.0.1.1 arcade' /etc/hosts || echo '127.0.1.1 arcade' >> /etc/hosts
useradd --create-home --shell /bin/bash --password "$(cat "$SIS/clave")" arcade
for g in sudo audio video input render plugdev; do
    if getent group $g > /dev/null; then usermod -aG $g arcade; fi
done
cp -r --no-preserve=mode,ownership "$ORIGEN/Arcade" /home/arcade/Arcade
install -m 644 "$SIS/perfil.sh" /home/arcade/.bash_profile
chown -R arcade:arcade /home/arcade
install -m 755 "$SIS/arcade-sesion" /usr/local/bin/arcade-sesion
install -D -m 644 "$SIS/openbox.xml" /etc/arcade/openbox.xml

# ---------- encender y entrar directamente en el menú ----------
mkdir -p /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/arcade.conf <<'FIN'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin arcade --skip-login --nonewline --noissue --noclear %I linux
Type=simple
TTYVTDisallocate=no
FIN
touch /home/arcade/.hushlogin
systemctl set-default multi-user.target
cat > /etc/default/keyboard <<'FIN'
XKBMODEL="pc105"
XKBLAYOUT="es"
XKBVARIANT=""
XKBOPTIONS=""
BACKSPACE="guess"
FIN

ln -sf /usr/share/zoneinfo/Europe/Madrid /etc/localtime

# Red por cable automática, sin esperarla al encender
rm -f /etc/netplan/*.yaml
cat > /etc/netplan/10-arcade.yaml <<'FIN'
network:
  version: 2
  ethernets:
    cable:
      match: {name: "e*"}
      dhcp4: true
      optional: true
FIN
chmod 600 /etc/netplan/10-arcade.yaml

# Lo que un servidor necesita y una arcade no
touch /etc/cloud/cloud-init.disabled
for s in systemd-networkd-wait-online.service multipathd.service multipathd.socket \
         snapd.service snapd.socket snapd.seeded.service snapd.apparmor.service \
         networkd-dispatcher.service ModemManager.service; do
    systemctl mask "$s" || true
done

# ---------- arranque limpio ----------
install -D -m 644 -t /usr/share/plymouth/themes/arcade "$SIS"/plymouth/*
plymouth-set-default-theme arcade || update-alternatives --install \
    /usr/share/plymouth/themes/default.plymouth default.plymouth \
    /usr/share/plymouth/themes/arcade/arcade.plymouth 300
mkdir -p /etc/default/grub.d
rm -f /etc/default/grub.d/kdump*
cat > /etc/default/grub.d/99-arcade.cfg <<'FIN'
GRUB_TIMEOUT=0
GRUB_TIMEOUT_STYLE=hidden
GRUB_RECORDFAIL_TIMEOUT=0
GRUB_DISABLE_OS_PROBER=true
GRUB_DISTRIBUTOR="Arcade"
GRUB_CMDLINE_LINUX_DEFAULT="quiet splash loglevel=3 vt.global_cursor_default=0"
FIN
update-initramfs -u -k all || dracut --regenerate-all --force
update-grub
echo "ARCADE: preparado"
