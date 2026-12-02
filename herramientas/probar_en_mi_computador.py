"""
Prueba «La ciencia en la ciudad» con datos reales, en tu computador, paso a paso.

    python herramientas/probar_en_mi_computador.py

El asistente:

    1. revisa que Python sea 3.11 o posterior
    2. crea un entorno aislado (.venv) e instala Pagefind, si hace falta
    3. te pide el sitio y el correo con los que el cosechador se presenta ante los portales
    4. hace el diagnóstico de los portales (solo pregunta qué revistas tienen; no descarga artículos)
    5. cosecha una muestra pequeña de los portales que respondieron
    6. si tienes una clave de OpenAlex, completa esa muestra con OpenAlex
    7. construye el índice y abre la página en tu navegador (http://127.0.0.1:8000)

Si un portal tarda demasiado, Ctrl+C lo salta; Ctrl+C dos veces seguidas detiene el asistente.
Al final (o al detenerlo) deja datos/informe-prueba.md con todo lo que pasó. Ese archivo no contiene tu clave
de OpenAlex. Nada de esto se publica ni se sube a ningún sitio: todo queda en esta carpeta.

Opciones:
    --limite N        artículos por portal en la muestra (por defecto 100)
    --solo ID ...     probar solo esos portales (por ejemplo: --solo eafit udem)
    --sin-preguntas   usa las respuestas por defecto (útil si ya configuraste todo)
    --completa        cosecha TODO lo publicado (puede tardar horas; el Mac no se duerme mientras tanto)
    --openalex        no cosecha: completa con OpenAlex lo ya cosechado, rehace el índice y abre la página
    --servir          no cosecha nada: solo abre la página con el índice que ya existe
"""

from __future__ import annotations

import sys

if sys.version_info < (3, 11):
    print("Este proyecto necesita Python 3.11 o posterior. Tienes " + sys.version.split()[0] + ".\n"
          "Descárgalo de https://www.python.org/downloads/ y vuelve a ejecutar este archivo.")
    sys.exit(1)

import argparse
import functools
import getpass
import os
import platform
import re
import subprocess
import time
import venv
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VENV = RAIZ / ".venv"
PROYECTO_TOML = RAIZ / "config" / "proyecto.toml"
sys.path.insert(0, str(RAIZ))


# ---------------------------------------------------------------------- conversación


class Asistente:
    def __init__(self, sin_preguntas: bool):
        self.sin_preguntas = sin_preguntas
        self.paso = 0

    def titulo(self, texto: str) -> None:
        self.paso += 1
        print(f"\n── {self.paso}. {texto} " + "─" * max(0, 60 - len(texto)))

    @staticmethod
    def descartar_lo_escrito() -> None:
        """Borra lo que se haya escrito o pegado mientras el asistente trabajaba, para que no se tome
        como respuesta a la pregunta siguiente."""
        try:
            import termios
            if sys.stdin.isatty():
                termios.tcflush(sys.stdin, termios.TCIFLUSH)
        except (ImportError, OSError, ValueError):
            pass

    def preguntar(self, texto: str, por_defecto: str = "") -> str:
        if self.sin_preguntas:
            return por_defecto
        self.descartar_lo_escrito()
        sugerido = f" [{por_defecto}]" if por_defecto else ""
        try:
            respuesta = input(f"{texto}{sugerido}: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAsistente detenido. Lo hecho hasta aquí queda guardado.")
            sys.exit(1)
        return respuesta or por_defecto

    def preguntar_hasta(self, texto: str, valido, por_defecto: str = "", ayuda: str = "") -> str:
        """Repite la pregunta hasta tres veces si la respuesta no sirve."""
        for _ in range(3):
            respuesta = self.preguntar(texto, por_defecto)
            if valido(respuesta):
                return respuesta
            print(ayuda or "Esa respuesta no sirve; intenta de nuevo.")
        print("No pude seguir sin ese dato. Puedes escribirlo directamente en config/proyecto.toml.")
        sys.exit(2)

    def confirmar(self, texto: str, por_defecto: bool = True) -> bool:
        opciones = "S/n" if por_defecto else "s/N"
        respuesta = self.preguntar(f"{texto} ({opciones})", "").lower()
        if not respuesta:
            return por_defecto
        return respuesta in ("s", "si", "sí", "y", "yes")


# ---------------------------------------------------------------------- entorno


def python_del_venv() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def en_un_venv() -> bool:
    return sys.prefix != sys.base_prefix


def preparar_entorno(a: Asistente) -> None:
    """Si no estamos en un entorno aislado, lo crea y vuelve a ejecutar este archivo dentro de él."""
    a.titulo("Entorno de Python")
    print(f"Python {platform.python_version()} en {platform.system()} {platform.release()}.")
    if not en_un_venv():
        if not python_del_venv().exists():
            print("Se creará un entorno aislado en la carpeta .venv del proyecto, para no tocar el resto "
                  "de tu computador.")
            if not a.confirmar("¿Lo creo?"):
                print("Sin entorno aislado no sigo. Puedes crearlo tú con «python -m venv .venv».")
                sys.exit(1)
            venv.create(VENV, with_pip=True)
        print("Continúo dentro del entorno .venv…")
        proceso = subprocess.Popen([str(python_del_venv()), str(Path(__file__).resolve()), *sys.argv[1:]])
        while True:
            try:
                sys.exit(proceso.wait())
            except KeyboardInterrupt:
                continue  # Ctrl+C lo atiende el asistente que corre dentro del entorno

    try:
        import pagefind  # noqa: F401
        print("Pagefind ya está instalado.")
    except ImportError:
        print("Falta Pagefind, la herramienta que construye el índice de búsqueda.")
        if not a.confirmar("¿Lo instalo ahora con pip? (descarga unos 30 MB)"):
            sys.exit(1)
        orden = [sys.executable, "-m", "pip", "install", "-r", str(RAIZ / "requirements.txt")]
        if subprocess.run(orden).returncode != 0:
            print("No se pudo instalar. Revisa tu conexión y vuelve a intentarlo.")
            sys.exit(1)


# ---------------------------------------------------------------------- configuración


def _toml(texto: str) -> str:
    return '"' + texto.replace("\\", "\\\\").replace('"', '\\"') + '"'


def cambiar_valor(contenido: str, clave: str, valor: str) -> str:
    """Reemplaza la primera línea «clave = "…"» del archivo, conservando los comentarios."""
    patron = re.compile(rf'^{clave}\s*=\s*".*"\s*$', re.MULTILINE)
    if not patron.search(contenido):
        raise ValueError(f"No encontré «{clave}» en config/proyecto.toml")
    return patron.sub(lambda _: f"{clave} = {_toml(valor)}", contenido, count=1)


def configurar(a: Asistente) -> dict:
    from cosechador import configuracion

    a.titulo("Identificación del cosechador")
    proyecto, _ = configuracion.leer()
    datos = proyecto["proyecto"]
    try:
        configuracion.revisar_identificacion(proyecto)
        print(f"Sitio: {datos['sitio']}\nContacto: {datos['contacto']}")
        if not a.confirmar("¿Los dejo así?"):
            raise configuracion.ConfiguracionIncompleta("")
    except configuracion.ConfiguracionIncompleta:
        if a.sin_preguntas:
            print("Falta el sitio o el correo en config/proyecto.toml. Ejecuta sin --sin-preguntas.")
            sys.exit(2)
        print("El cosechador se presenta ante cada portal con una dirección web y un correo, para que "
              "quien administre el portal sepa quién consulta y pueda escribir si algo le molesta.")
        sitio = a.preguntar_hasta(
            "Dirección web del proyecto", lambda r: re.match(r"^https?://[^\s/]+\.[^\s]+$", r),
            "https://somosdemas.com/", "Escribe una dirección completa, que empiece por https://")
        contacto = a.preguntar_hasta(
            "Correo de contacto",
            lambda r: re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", r) and not any(v in r for v in configuracion.VALORES_DE_EJEMPLO),
            ayuda="Escribe un correo real; los portales lo ven en cada consulta.")
        responsable = a.preguntar("Responsable, como aparecerá en «Cómo citar» (Apellido, Nombre)",
                                  datos.get("responsable", ""))
        texto = PROYECTO_TOML.read_text(encoding="utf-8")
        for clave, valor in (("sitio", sitio), ("contacto", contacto), ("responsable", responsable)):
            texto = cambiar_valor(texto, clave, valor)
        PROYECTO_TOML.write_text(texto, encoding="utf-8")
        print("Guardado en config/proyecto.toml.")
        proyecto, _ = configuracion.leer()
    return proyecto


# ---------------------------------------------------------------------- pasos


def carpetas(proyecto: dict) -> tuple[Path, Path]:
    datos = Path(proyecto.get("cosecha", {}).get("carpeta_datos", "datos"))
    sitio = Path(proyecto.get("sitio", {}).get("carpeta", "sitio"))
    return (datos if datos.is_absolute() else RAIZ / datos), (sitio if sitio.is_absolute() else RAIZ / sitio)


def saltar_o_salir(prueba: "Prueba") -> None:
    """Tras un Ctrl+C: da tres segundos para un segundo Ctrl+C, que detiene todo."""
    print("\n  ↷ Saltado. Pulsa Ctrl+C otra vez en los próximos 3 segundos para detener el asistente.",
          flush=True)
    try:
        time.sleep(3)
    except KeyboardInterrupt:
        raise Detener()


class Detener(Exception):
    pass


def puntos(_url: str) -> None:
    """Un punto por cada petición: así se ve que el asistente sigue trabajando."""
    print(".", end="", flush=True)


def diagnostico(a: Asistente, prueba: "Prueba", portales: list[dict]) -> list[dict]:
    from cosechador import cosechar

    a.titulo("Diagnóstico de los portales")
    print("Para cada portal se piden dos cosas pequeñas: quién es (Identify) y qué revistas tiene (ListSets).\n"
          "Cada punto es una consulta. Un portal que no responde se descarta en uno o dos minutos;\n"
          "si quieres saltarlo antes, pulsa Ctrl+C.\n")
    for n, portal in enumerate(portales, 1):
        print(f"  {n:>2}/{len(portales)} {portal['id']:<14}", end="", flush=True)
        try:
            r = cosechar.diagnosticar(portal, prueba.proyecto, al_pedir=puntos)
        except KeyboardInterrupt:
            r = {"id": portal["id"], "estado": "saltado", "detalle": "Saltado a mano durante la prueba.",
                 "revistas": [], "avisos": []}
            prueba.diagnosticos.append(r)
            prueba.guardar()
            saltar_o_salir(prueba)
            continue
        prueba.diagnosticos.append(r)
        prueba.guardar()
        n_rev = len(r["revistas"])
        if r["estado"] == "ok":
            print(f" ok · {n_rev} {'revista' if n_rev == 1 else 'revistas'}")
        else:
            print(f" {r['estado']} · {r['detalle'][:90]}")
    return prueba.diagnosticos


def cosecha_de_prueba(a: Asistente, prueba: "Prueba", portales: list[dict], limite: int) -> list[dict]:
    from cosechador import configuracion, cosechar
    from cosechador.almacen import Almacen

    a.titulo("Cosecha de una muestra" if limite else "Cosecha completa")
    if not portales:
        print("Ningún portal respondió, así que no hay qué cosechar. Revisa el diagnóstico.")
        return []
    if limite:
        print(f"Se descargarán hasta {limite} artículos de cada uno de estos portales: "
              + ", ".join(p["id"] for p in portales) + ".")
        print("Es solo una muestra: la cosecha completa se hace con la opción --completa.\n"
              "Ctrl+C salta el portal que se esté cosechando.")
    else:
        print("Se cosechará TODO lo publicado en estos portales: " + ", ".join(p["id"] for p in portales) + ".\n"
              "Con las pausas de cortesía puede tardar varias horas. Puedes dejarlo trabajando: el Mac no se\n"
              "dormirá mientras tanto (la pantalla sí puede apagarse). Ctrl+C salta el portal en curso.")
    if not a.confirmar("¿Empiezo?"):
        return []
    datos, _ = carpetas(prueba.proyecto)
    almacen = Almacen(datos)
    estado = almacen.estado()
    agente, _ = configuracion.agente(prueba.proyecto)
    for portal in portales:
        print(f"\n{portal['id']} ({portal['institucion']})", flush=True)
        try:
            r = cosechar.cosechar_portal(portal, prueba.proyecto, almacen, estado, limite=limite)
        except KeyboardInterrupt:
            prueba.cosechas.append({"id": portal["id"], "estado": "saltado", "revistas": 0, "nuevos": 0,
                                    "actualizados": 0, "borrados": 0, "total": 0,
                                    "avisos": ["Saltado a mano durante la prueba."], "errores": []})
            prueba.guardar()
            saltar_o_salir(prueba)
            continue
        print(f"  → {r['estado']}: {r['total']} {'artículo guardado' if r['total'] == 1 else 'artículos guardados'}",
              flush=True)
        prueba.cosechas.append(r)
        almacen.guardar_estado(estado)
        prueba.guardar()
    almacen.guardar_informe(cosechar.informe_cosecha(prueba.cosechas, agente))
    return prueba.cosechas


def pedir_clave(a: Asistente, cliente_para) -> str | None:
    """Pide la clave de OpenAlex (sin mostrarla) y la comprueba. Hasta tres intentos."""
    for intento in range(3):
        a.descartar_lo_escrito()
        clave = getpass.getpass("Pega tu clave y pulsa Enter (no se verá al pegarla; Enter solo para saltar): ")
        clave = "".join(clave.split())  # quita espacios y saltos de línea que se cuelan al copiar
        if not clave:
            return None
        print(f"  Recibí una clave de {len(clave)} caracteres. La compruebo…", flush=True)
        valida = cliente_para(clave).clave_valida()
        if valida is not False:
            print("  OpenAlex la aceptó." if valida else "  No pude comprobarla; sigo de todos modos.")
            return clave
        print("  OpenAlex no aceptó esa clave. Cópiala otra vez con el botón «Copy» de "
              "openalex.org/settings/api y pégala aquí.")
    print("  Tres intentos sin éxito: salto este paso.")
    return None


def completar_con_openalex(a: Asistente, proyecto: dict, maximo: int) -> dict | None:
    from cosechador import configuracion, openalex

    a.titulo("Completar con OpenAlex (opcional)")
    agente, _ = configuracion.agente(proyecto)
    datos, _ = carpetas(proyecto)
    base = os.environ.get("OPENALEX_BASE", openalex.BASE)
    cliente_para = lambda clave: openalex.ClienteOpenAlex(clave, agente, base)
    clave = os.environ.get("OPENALEX_API_KEY", "").strip()
    if clave:
        print("Uso la clave que está en la variable OPENALEX_API_KEY.")
    elif a.sin_preguntas:
        print("No hay clave de OpenAlex en OPENALEX_API_KEY: salto este paso.")
        return None
    else:
        print("OpenAlex añade el área de cada artículo, sus citas, la procedencia de los autores y los avisos de "
              "retractación. Necesita una clave gratuita: https://openalex.org/settings/api\n"
              "La clave no se guarda en ningún archivo; solo se usa mientras corre este asistente.")
        clave = pedir_clave(a, cliente_para)
        if not clave:
            print("Salto este paso. Puedes hacerlo después con «--openalex» (ver el README).")
            return None
    r = openalex.enriquecer(datos, cliente_para(clave), maximo_consultas=maximo)
    print(f"  → {openalex.describir(r).removeprefix('OpenAlex: ')}")
    if r["aviso"]:
        print(f"  Aviso: {r['aviso']}")
    return r


def construir(a: Asistente, proyecto: dict) -> dict | None:
    from cosechador.construir_indice import construir as construir_indice

    a.titulo("Índice de búsqueda")
    datos, sitio = carpetas(proyecto)
    if not any((datos / "registros").glob("*.jsonl.gz")):
        print("Todavía no hay artículos cosechados.")
        return None
    resumen = construir_indice(datos, sitio, proyecto)
    print(f"  → {resumen['publicaciones']} publicaciones de {resumen['revistas']} revistas "
          f"y {resumen['instituciones']} instituciones.")
    if resumen.get("en_openalex"):
        print(f"  → {resumen['en_openalex']} con datos de OpenAlex.")
    for clave, texto in (("revistas_sin_registros", "Revistas sin ningún artículo por OAI"),
                         ("revistas_fuera_del_indice", "Revistas con solo material preliminar o duplicados")):
        if resumen.get(clave):
            print(f"  → {texto}: {'; '.join(resumen[clave])}.")
    if resumen.get("indexacion"):
        ix = resumen["indexacion"]
        print(f"  → {resumen['revistas_en_publindex']} revistas en Publindex ({ix['publindex'] or 'sin lista'}) "
              f"y {resumen['revistas_en_scopus']} en Scopus ({ix['scopus'] or 'sin lista'}).")
    return resumen


class Prueba:
    """Lo que va pasando en la prueba. Se guarda en datos/informe-prueba.md después de cada paso."""

    def __init__(self, proyecto: dict):
        self.proyecto = proyecto
        self.diagnosticos: list[dict] = []
        self.cosechas: list[dict] = []
        self.oa: dict | None = None
        self.resumen: dict | None = None
        self.nota = ""
        self.anterior = ""  # informe previo, cuando solo se rehace OpenAlex y el índice

    def guardar(self) -> Path:
        from cosechador import configuracion, cosechar

        agente, _ = configuracion.agente(self.proyecto)
        datos, _ = carpetas(self.proyecto)
        bajar = lambda texto: re.sub(r"^# ", "## ", texto, flags=re.MULTILINE)
        partes = [
            f"# Prueba con datos reales — {configuracion.marca_de_hora()}",
            "",
            f"- Versión del proyecto: {self.proyecto['proyecto'].get('version', '?')}",
            f"- Python {platform.python_version()} · {platform.system()} {platform.release()}",
            f"- Cosechador: `{agente}`",
            *([f"- {self.nota}"] if self.nota else []),
            "",
        ]
        if self.anterior:
            # Se conserva el diagnóstico y la cosecha de la prueba anterior; OpenAlex e índice se rehacen.
            # Con «--indice» se conserva también lo de OpenAlex, que no se volvió a consultar.
            corte = r"^## (?:OpenAlex|Índice)\s*$" if self.oa else r"^## Índice\s*$"
            previo = re.split(corte, self.anterior, maxsplit=1, flags=re.MULTILINE)[0]
            rehecho = "OpenAlex e índice rehechos" if self.oa else "Índice rehecho"
            partes = [previo.rstrip(), "", f"_{rehecho} el {configuracion.marca_de_hora()}._", ""]
        if self.diagnosticos:
            partes.append(bajar(cosechar.informe_diagnostico(self.diagnosticos, agente)))
        cosechas = self.cosechas
        if cosechas:
            partes.append(bajar(cosechar.informe_cosecha(cosechas, agente)))
        oa = self.oa
        if oa:
            partes += ["## OpenAlex", "",
                       f"- DOI distintos: {oa['dois']} · por consultar: {oa['pendientes']} · consultados: "
                       f"{oa['consultados']} · encontrados: {oa['encontrados']} · sin registro: {oa['no_encontrados']}"
                       f" · rechazados por mal escritos: {oa.get('rechazados', 0)}",
                       *([f"- Quedan {oa['pendientes'] - oa['consultados']} DOI para la próxima ejecución "
                          "(«--openalex» los consulta sin volver a cosechar)."]
                         if oa["consultados"] < oa["pendientes"] else []),
                       f"- Consultas: {oa['consultas']} (unos US${oa['costo_estimado_usd']})",
                       *([f"- Aviso: {oa['aviso']}"] if oa["aviso"] else []), ""]
        if self.resumen:
            como_texto = lambda v: ("; ".join(v) or "ninguna") if isinstance(v, list) else v
            partes += ["## Índice", "", *[f"- {k}: {como_texto(v)}" for k, v in self.resumen.items()], ""]
        ruta = datos / "informe-prueba.md"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("\n".join(partes), encoding="utf-8")
        return ruta


def mantener_despierto() -> None:
    """En Mac, impide que el computador se duerma mientras corre el asistente (caffeinate)."""
    if platform.system() == "Darwin":
        try:
            subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


class _Silencioso(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def servir(proyecto: dict) -> None:
    _, sitio = carpetas(proyecto)
    if not (sitio / "pagefind" / "pagefind.js").exists():
        print("No hay índice todavía: primero cosecha una muestra.")
        return
    manejador = functools.partial(_Silencioso, directory=str(sitio))
    for puerto in (8000, 8001, 8002, 8080, 0):
        try:
            http = ThreadingHTTPServer(("127.0.0.1", puerto), manejador)
            break
        except OSError:
            continue
    url = f"http://127.0.0.1:{http.server_address[1]}/"
    print(f"\nLa página está en {url}  (solo en tu computador; Ctrl+C para cerrarla)")
    print(f"La página de método: {url}metodo.html")
    webbrowser.open(url)
    try:
        http.serve_forever()
    except KeyboardInterrupt:
        print("\nPágina cerrada.")
    finally:
        http.server_close()


# ---------------------------------------------------------------------- programa


def main() -> int:
    p = argparse.ArgumentParser(description="Prueba el buscador con datos reales en tu computador.")
    p.add_argument("--limite", type=int, default=100, help="artículos por portal en la muestra (por defecto 100)")
    p.add_argument("--solo", nargs="+", metavar="ID", help="probar solo estos portales")
    p.add_argument("--maximo-openalex", type=int, default=200, help="máximo de consultas a OpenAlex (por defecto 200)")
    p.add_argument("--sin-preguntas", action="store_true", help="usar las respuestas por defecto")
    p.add_argument("--servir", action="store_true", help="solo abrir la página con el índice que ya existe")
    p.add_argument("--completa", action="store_true",
                   help="cosechar todo lo publicado (varias horas), completar con OpenAlex y construir el índice")
    p.add_argument("--openalex", action="store_true",
                   help="sin cosechar: completar con OpenAlex lo ya cosechado, rehacer el índice y abrir la página")
    p.add_argument("--indice", action="store_true",
                   help="sin cosechar ni consultar OpenAlex: solo rehacer el índice (p. ej. tras cambiar las listas "
                        "de indexación) y abrir la página")
    args = p.parse_args()
    a = Asistente(args.sin_preguntas)

    print("La ciencia en la ciudad · prueba con datos reales\n"
          "Todo queda en esta carpeta; nada se publica.")
    preparar_entorno(a)

    from cosechador import configuracion

    if args.servir:
        proyecto, _ = configuracion.leer()
        servir(proyecto)
        return 0

    if args.openalex or args.indice:
        proyecto, _ = configuracion.leer()
        prueba = Prueba(proyecto)
        anterior = carpetas(proyecto)[0] / "informe-prueba.md"
        if anterior.exists():
            prueba.anterior = anterior.read_text(encoding="utf-8")
        if args.openalex:
            # Sin cosecha de por medio se consulta todo lo pendiente (2000 consultas ≈ US$0,20 como máximo).
            prueba.oa = completar_con_openalex(a, proyecto, max(args.maximo_openalex, 2000))
        prueba.resumen = construir(a, proyecto)
        ruta = prueba.guardar()
        print(f"\nInforme actualizado en {ruta.relative_to(RAIZ)}.")
        if prueba.resumen and not a.sin_preguntas and a.confirmar("¿Abro la página en tu navegador?"):
            servir(proyecto)
        return 0

    proyecto = configurar(a)
    _, portales = configuracion.leer()
    limite = None if args.completa else args.limite
    maximo_openalex = max(args.maximo_openalex, 2000) if args.completa else args.maximo_openalex
    if args.completa:
        mantener_despierto()
        # La clave se pide al principio, para no tener que esperar horas frente a la pantalla.
        if not os.environ.get("OPENALEX_API_KEY") and not a.sin_preguntas:
            from cosechador import openalex
            a.titulo("Clave de OpenAlex (opcional)")
            print("Al final se completarán los artículos con OpenAlex. Si quieres, pega la clave ahora; se guarda\n"
                  "solo en la memoria de este asistente mientras trabaja, nunca en un archivo.")
            agente, _ = configuracion.agente(proyecto)
            base = os.environ.get("OPENALEX_BASE", openalex.BASE)
            clave = pedir_clave(a, lambda c: openalex.ClienteOpenAlex(c, agente, base))
            if clave:
                os.environ["OPENALEX_API_KEY"] = clave
    if args.solo:
        desconocidos = set(args.solo) - {x["id"] for x in portales}
        if desconocidos:
            print(f"No hay portales con id: {', '.join(sorted(desconocidos))}")
            return 2
        portales = [x for x in portales if x["id"] in args.solo]
    else:
        portales = [x for x in portales if x["activo"]]

    prueba = Prueba(proyecto)
    try:
        diagnostico(a, prueba, portales)
        responden = [x for x, d in zip(portales, prueba.diagnosticos) if d["estado"] == "ok"]
        cosecha_de_prueba(a, prueba, responden, limite)
        if prueba.cosechas:
            prueba.oa = completar_con_openalex(a, proyecto, maximo_openalex)
        prueba.resumen = construir(a, proyecto)
    except (Detener, KeyboardInterrupt):
        prueba.nota = "La prueba se detuvo a mano antes de terminar."
        ruta = prueba.guardar()
        print(f"\n\nAsistente detenido. Lo hecho hasta aquí quedó en {ruta.relative_to(RAIZ)}.")
        return 130
    ruta = prueba.guardar()

    a.titulo("Listo")
    print(f"El informe de la prueba quedó en {ruta.relative_to(RAIZ)}.\n"
          "Envíalo para revisar juntos qué portales respondieron y qué ajustar. No contiene tu clave de OpenAlex, "
          "pero sí el correo de contacto que configuraste.")
    if prueba.resumen and not a.sin_preguntas and a.confirmar("¿Abro la página en tu navegador?"):
        servir(proyecto)
    return 0


if __name__ == "__main__":
    sys.exit(main())
