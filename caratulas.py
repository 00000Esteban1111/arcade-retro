"""Busca carátulas en la colección pública de Libretro (github.com/libretro-thumbnails).

Solo descarga la lista de carátulas de cada consola y las imágenes que faltan.
Nunca reemplaza una que ya exista.
"""
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
EXTENSIONES = (".png", ".jpg", ".jpeg", ".webp")
LISTA = "https://api.github.com/repos/libretro-thumbnails/{}/git/trees/master:Named_Boxarts"
IMAGEN = "https://raw.githubusercontent.com/libretro-thumbnails/{}/master/Named_Boxarts/{}"
PNG = b"\x89PNG\r\n\x1a\n"
MAXIMO = 8 * 2**20
REGIONES = {"U": "USA", "E": "Europe", "J": "Japan", "W": "World"}


def ruta_caratula(juego):
    """La carátula que ya tiene el juego, o None."""
    carpeta = BASE / "roms" / juego["sistema"]["carpeta"] / "caratulas"
    for ext in EXTENSIONES:
        ruta = carpeta / (juego["ruta"].stem + ext)
        if ruta.exists():
            return ruta
    return None


def normalizar(nombre):
    """«Legend of Zelda, The (USA)» y «The Legend of Zelda» quedan iguales."""
    nombre = re.sub(r"[(\[].*?[)\]]", "", nombre).lower().replace("_", " ")
    nombre = re.sub(r"^(.*?), (the|a|an)\b", r"\2 \1", nombre.strip())
    return "".join(p for p in re.findall(r"\w+", nombre) if p != "and")


def elegir(nombre, disponibles):
    """El nombre de la colección que mejor corresponde al juego, o None."""
    if nombre in disponibles:
        return nombre
    clave = normalizar(nombre)
    iguales = [d for d in disponibles if clave and normalizar(d) == clave]
    etiquetas = re.findall(r"\(([^)]*)\)", nombre)
    region = next((REGIONES.get(e, e) for e in etiquetas), "USA")
    orden = [region, "USA", "World", "Europe"]

    def puntos(d):
        lugar = next((i for i, r in enumerate(orden) if f"({r}" in d or f", {r}" in d), len(orden))
        rara = bool(re.search(r"\((Beta|Demo|Proto|Sample|Hack|Pirate|Unl)", d))
        return rara, lugar, len(d), d

    return min(iguales, key=puntos, default=None)


def pedir(url):
    peticion = urllib.request.Request(url, headers={"User-Agent": "menu-arcade"})
    with urllib.request.urlopen(peticion, timeout=20) as r:
        datos = r.read(MAXIMO + 1)
    if len(datos) > MAXIMO:
        raise ValueError("archivo demasiado grande")
    return datos


def bajar(repo, nombre):
    datos = pedir(IMAGEN.format(repo, urllib.parse.quote(nombre + ".png")))
    if not datos.startswith(PNG) and len(datos) < 300:
        # Algunas entradas son enlaces: su contenido es el nombre de otra carátula
        otro = datos.decode("utf-8", "replace").strip().split("/")[-1]
        datos = pedir(IMAGEN.format(repo, urllib.parse.quote(otro)))
    if not datos.startswith(PNG):
        raise ValueError("no es una imagen PNG")
    return datos


class Busqueda(threading.Thread):
    """Trabaja en segundo plano para que el menú no se pare."""

    def __init__(self, sistemas, omitir=(), discreta=False):
        super().__init__(daemon=True)
        self.discreta = discreta  # automática: solo avisa si encuentra algo
        self.pendientes = [(s, [j for j in s["juegos"] if not ruta_caratula(j)
                                and j["id"] not in omitir])
                           for s in sistemas if s.get("caratulas")]
        self.total = sum(len(js) for _, js in self.pendientes)
        self.hechos, self.encontradas, self.sin_caratula = 0, 0, []
        self.estado, self.error = "Buscando carátulas…", None

    def run(self):
        try:
            for sistema, juegos in self.pendientes:
                if juegos:
                    self.buscar_sistema(sistema, juegos)
        except urllib.error.HTTPError as e:
            self.error = ("GitHub pide esperar una hora antes de seguir buscando" if e.code in (403, 429)
                          else f"La colección de carátulas no responde (error {e.code})")
        except (OSError, ValueError) as e:
            sin_red = isinstance(e, urllib.error.URLError)
            self.error = "No hay conexión a internet" if sin_red else f"No se pudieron guardar: {e}"

    def buscar_sistema(self, sistema, juegos):
        listas = []
        for repo in sistema["caratulas"]:
            self.estado = f"Buscando carátulas de {sistema['nombre']}…"
            arbol = json.loads(pedir(LISTA.format(repo)))["tree"]
            listas.append((repo, {x["path"][:-4] for x in arbol if x["path"].endswith(".png")}))
        for juego in juegos:
            self.hechos += 1
            self.estado = f"Carátula {self.hechos} de {self.total}: {juego['nombre']}"
            repo, nombre = next(((r, n) for r, l in listas if (n := elegir(juego["ruta"].stem, l))),
                                (None, None))
            if not nombre:
                self.sin_caratula.append(juego)
                continue
            datos = bajar(repo, nombre)
            destino = BASE / "roms" / sistema["carpeta"] / "caratulas" / (juego["ruta"].stem + ".png")
            destino.parent.mkdir(exist_ok=True)
            temporal = destino.with_name(destino.name + ".tmp")
            temporal.write_bytes(datos)
            temporal.replace(destino)
            self.encontradas += 1

    def resumen(self):
        """(mensaje, ha ido bien)"""
        n = self.encontradas
        puestas = (f"{n} {'carátula añadida' if n == 1 else 'carátulas añadidas'}" if n
                   else "No hay carátulas nuevas")
        if self.error:
            return (f"{puestas}. {self.error}" if n else self.error), False
        if not self.total:
            return "Todos los juegos tienen ya su carátula", True
        if self.sin_caratula:
            return f"{puestas}. Sin encontrar: {', '.join(j['nombre'] for j in self.sin_caratula)}", bool(n)
        return puestas, True
