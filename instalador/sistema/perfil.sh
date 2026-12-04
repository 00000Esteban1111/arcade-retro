# En la pantalla principal se abre el menú. En las demás (Ctrl+Alt+F2) queda la terminal.
if [ -z "$DISPLAY" ] && [ "$(tty)" = /dev/tty1 ]; then
    startx /usr/local/bin/arcade-sesion -- -nolisten tcp -nocursor vt1 > "$HOME/arcade.log" 2>&1
    sleep 2  # si la pantalla no arranca, no reintentar sin parar
    exit
fi
[ -f ~/.bashrc ] && . ~/.bashrc
