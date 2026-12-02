"""
Servidor OAI-PMH simulado, para probar el cosechador sin salir a internet.

Imita lo que hace un portal OJS 3: Identify, ListSets (una revista = un conjunto, una
sección = «revista:SECCION»), ListRecords en oai_dc con resumptionToken, registros
borrados y errores del protocolo. Los registros son ficticios y lo dicen en su título.

Portales simulados (cada uno vive en /<nombre>/index.php/index/oai):
    normal      dos revistas, 14 registros (uno borrado), páginas de 4
    copia       una revista con un artículo que repite el DOI de «normal» (para probar duplicados)
    vacio       sin revistas ni registros
    antibots    responde una página HTML, como los filtros anti-bots
    inestable   la primera petición de cada verbo responde 503 con Retry-After

Y los defectos que aparecieron en la cosecha real de noviembre de 2026:
    sucio       un título con un carácter de control y un resumen con &nbsp; (XML inválido, reparable)
    roto        un registro con una etiqueta sin cerrar: la página no se puede leer entera
    cortado     la segunda página de rev-b llega cortada a la mitad, siempre
    pasajero    la primera petición de registros responde una página anti-bots; la siguiente, bien
    mitad       rev-a responde bien; rev-b responde siempre una página anti-bots
    referencias sin DOI en dc:identifier, con referencias bibliográficas «/*ref*/» en dc:relation
"""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
from xml.sax.saxutils import escape

# Nombres inventados: «Ficticia» e «Inventado» van en el apellido para que nadie los confunda con personas reales.
APELLIDOS = ["Restrepo", "Gómez", "Ochoa", "Zapata", "Arango", "Vélez", "Mejía", "Londoño"]
NOMBRES = ["Ana María", "Luis Fernando", "Catalina", "Juan Pablo", "Sara", "Andrés", "Manuela", "Esteban"]

TEMAS = [
    ("Calidad del aire y salud respiratoria en el Valle de Aburrá", "Air quality and respiratory health in the Aburrá Valley",
     ["calidad del aire", "salud respiratoria", "Valle de Aburrá"], 2019),
    ("Movilidad cotidiana y metrocable en las laderas de Medellín", "Daily mobility and cable cars on Medellín's hillsides",
     ["movilidad", "metrocable", "urbanismo"], 2020),
    ("Quebradas urbanas y gestión del riesgo en la comuna 8", "Urban streams and risk management in district 8",
     ["quebradas", "gestión del riesgo", "agua"], 2021),
    ("Salud mental de estudiantes universitarios después de la pandemia", "University students' mental health after the pandemic",
     ["salud mental", "estudiantes", "pandemia"], 2022),
    ("Memoria y conflicto en la comuna 13: una lectura desde el grafiti", "Memory and conflict in district 13: reading graffiti",
     ["memoria", "conflicto armado", "arte urbano"], 2018),
    ("Islas de calor y arbolado urbano en Medellín", "Heat islands and urban trees in Medellín",
     ["islas de calor", "arbolado urbano", "cambio climático"], 2023),
    ("Economía informal y espacio público en el centro de la ciudad", "Informal economy and public space downtown",
     ["economía informal", "espacio público"], 2017),
    ("Calidad del agua del río Medellín: una serie de diez años", "Water quality of the Medellín River: a ten-year series",
     ["calidad del agua", "río Medellín", "agua"], 2024),
    ("Ética de la inteligencia artificial en la administración pública local", "AI ethics in local public administration",
     ["inteligencia artificial", "ética", "gobierno local"], 2024),
    ("Huertas urbanas y seguridad alimentaria en Santa Elena", "Urban gardens and food security in Santa Elena",
     ["huertas urbanas", "seguridad alimentaria"], 2022),
    ("Contaminación acústica en corredores viales", "Noise pollution on road corridors",
     ["ruido", "movilidad", "salud pública"], 2021),
    ("Bibliotecas públicas como lugares de encuentro", "Public libraries as meeting places",
     ["bibliotecas", "cultura ciudadana"], 2019),
    ("Material particulado PM2.5 durante los episodios críticos de 2016", "PM2.5 during the 2016 critical episodes",
     ["calidad del aire", "material particulado"], 2016),
    ("Registro retirado", "Withdrawn record", [], 2020),
]


def _registros(host: str, portal: str, revistas: tuple[str, str]) -> list[dict]:
    salida = []
    for n, (es, en, palabras, anio) in enumerate(TEMAS, start=1):
        revista = revistas[n % 2]
        salida.append({
            "id": f"oai:{portal}.prueba:article/{n}",
            "n": n,
            "revista": revista,
            "seccion": "ART" if n % 3 else "REV",
            "datestamp": f"{anio}-06-{(n % 27) + 1:02d}T10:00:00Z",
            "titulo_es": f"[Prueba] {es}",
            "titulo_en": f"[Test] {en}",
            "autores": [f"Ficticia {APELLIDOS[n % len(APELLIDOS)]}, {NOMBRES[n % len(NOMBRES)]}",
                        f"Inventado {APELLIDOS[(n + 3) % len(APELLIDOS)]}, {NOMBRES[(n + 5) % len(NOMBRES)]}"],
            "resumen_es": f"<p>Resumen ficticio para probar el cosechador. Trata sobre {es.lower()}.</p>",
            "resumen_en": f"<p>Fictitious abstract used to test the harvester. It is about {en.lower()}.</p>",
            "palabras_es": palabras,
            "fecha": f"{anio}-06-30",
            "doi": f"10.99999/prueba.{n}",
            "url": f"http://{host}/{portal}/index.php/{revista}/article/view/{n}",
            "borrado": n == len(TEMAS),
        })
    return salida


def _xml_registro(r: dict, nombre_revista: str, dano: str | None = None, referencias: bool = False) -> str:
    if r["borrado"]:
        return (f'<record><header status="deleted"><identifier>{r["id"]}</identifier>'
                f'<datestamp>{r["datestamp"]}</datestamp><setSpec>{r["revista"]}:{r["seccion"]}</setSpec>'
                '</header></record>')
    e = escape
    palabras = "".join(f'<dc:subject xml:lang="es-ES">{e(p)}</dc:subject>' for p in r["palabras_es"])
    autores = "".join(f"<dc:creator>{e(a)}</dc:creator>" for a in r["autores"])
    titulo, resumen = e(r["titulo_es"]), e(r["resumen_es"])
    if dano == "control":
        titulo = titulo.replace(" ", " \x0b", 1)  # tabulador vertical pegado desde Word
    elif dano == "entidad":
        resumen = resumen.replace(" ", "&nbsp;", 1)  # entidad de HTML que XML no conoce
    elif dano == "roto":
        titulo += " <i>sin cerrar"
    if referencias:
        identificador_doi = ""
        relaciones = (f"<dc:relation>{e(r['url'])}/10</dc:relation>"
                      f"<dc:relation>/*ref*/Ficticia, A. (2019). Obra citada. Revista Inventada, 3(1), 1-9. "
                      f"https://doi.org/10.1016/j.inventada.{r['n']}</dc:relation>")
    else:
        identificador_doi = f"<dc:identifier>{r['doi']}</dc:identifier>"
        relaciones = f"<dc:relation>{e(r['url'])}/10</dc:relation>"
    return f"""<record>
<header><identifier>{r["id"]}</identifier><datestamp>{r["datestamp"]}</datestamp>
<setSpec>{r["revista"]}:{r["seccion"]}</setSpec></header>
<metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/"
 xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<dc:title xml:lang="es-ES">{titulo}</dc:title>
<dc:title xml:lang="en-US">{e(r["titulo_en"])}</dc:title>
{autores}{palabras}
<dc:description xml:lang="es-ES">{resumen}</dc:description>
<dc:description xml:lang="en-US">{e(r["resumen_en"])}</dc:description>
<dc:publisher xml:lang="es-ES">Universidad de Prueba</dc:publisher>
<dc:date>{r["fecha"]}</dc:date>
<dc:type>info:eu-repo/semantics/article</dc:type>
<dc:type>info:eu-repo/semantics/publishedVersion</dc:type>
<dc:type xml:lang="es-ES">Artículo evaluado por pares</dc:type>
<dc:format>application/pdf</dc:format>
<dc:identifier>{e(r["url"])}</dc:identifier>
{identificador_doi}
<dc:source xml:lang="es-ES">{e(nombre_revista)}; Vol. {int(r["fecha"][:4]) - 2010} Núm. {(r["n"] % 3) + 1} ({r["fecha"][:4]}); {r["n"] * 10}-{r["n"] * 10 + 14}</dc:source>
<dc:source>1234-5679</dc:source>
<dc:language>spa</dc:language>
{relaciones}
<dc:rights xml:lang="es-ES">Derechos de autor {r["fecha"][:4]} Revista de Prueba</dc:rights>
<dc:rights xml:lang="es-ES">https://creativecommons.org/licenses/by-nc-sa/4.0</dc:rights>
</oai_dc:dc></metadata></record>"""


PAGINA_ANTIBOTS = "<!DOCTYPE html><html><head><title>Un momento…</title></head><body>Comprobando que eres humano…</body></html>"


class _Manejador(BaseHTTPRequestHandler):
    servidor_datos: dict = {}

    def log_message(self, *args):  # silencio en las pruebas
        pass

    def _enviar(self, codigo: int, cuerpo: str, tipo: str = "text/xml; charset=utf-8", cabeceras=None):
        datos = cuerpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        for k, v in (cabeceras or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(datos)

    def do_GET(self):
        d = self.server.datos
        partes = urlsplit(self.path)
        d["peticiones"].append((self.headers.get("User-Agent"), self.path))
        if partes.path == "/robots.txt":
            return self._enviar(200, d["robots"], "text/plain")
        trozos = partes.path.strip("/").split("/")
        if len(trozos) != 4 or trozos[1:] != ["index.php", "index", "oai"] or trozos[0] not in d["portales"]:
            return self._enviar(404, "no encontrado", "text/plain")
        portal = d["portales"][trozos[0]]
        if portal["tipo"] == "html":
            return self._enviar(200, "<html><body>Comprobando que eres humano…</body></html>", "text/html")
        q = {k: v[0] for k, v in parse_qs(partes.query).items()}
        verbo = q.get("verb", "")
        if portal.get("falla_primero") and verbo not in portal["ya_fallo"]:
            portal["ya_fallo"].add(verbo)
            return self._enviar(503, "ocupado", "text/plain", {"Retry-After": "0"})
        if verbo == "ListRecords":
            conjunto = q.get("set") or q.get("resumptionToken", "").split("|")[0]
            if portal.get("antibots_en") == conjunto:
                return self._enviar(200, PAGINA_ANTIBOTS, "text/html")
            if portal.get("antibots_una_vez") and verbo not in portal["ya_fallo"]:
                portal["ya_fallo"].add(verbo)
                return self._enviar(200, PAGINA_ANTIBOTS, "text/html")
        respuesta = self._oai(trozos[0], portal, verbo, q)
        corte = portal.get("cortar")  # (conjunto, inicio de la página que llega cortada)
        if corte and verbo == "ListRecords" and q.get("resumptionToken", "").startswith(f"{corte[0]}|"):
            if q["resumptionToken"].endswith(f"|{corte[1]}"):
                respuesta = respuesta[: len(respuesta) * 3 // 5]
        self._enviar(200, respuesta)

    def _oai(self, nombre: str, portal: dict, verbo: str, q: dict) -> str:
        cabeza = ('<?xml version="1.0" encoding="UTF-8"?>\n<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
                  f"<responseDate>2026-11-27T12:00:00Z</responseDate><request>http://simulado/{nombre}</request>")
        pie = "</OAI-PMH>"
        error = lambda codigo, texto: f'{cabeza}<error code="{codigo}">{texto}</error>{pie}'
        revistas = portal["revistas"]

        if verbo == "Identify":
            return (f"{cabeza}<Identify><repositoryName>Portal simulado {nombre}</repositoryName>"
                    f"<baseURL>http://simulado/{nombre}</baseURL><protocolVersion>2.0</protocolVersion>"
                    "<earliestDatestamp>2015-01-01T00:00:00Z</earliestDatestamp>"
                    f"<granularity>YYYY-MM-DDThh:mm:ssZ</granularity></Identify>{pie}")
        if verbo == "ListSets":
            if not revistas:
                return error("noSetHierarchy", "Este portal no tiene conjuntos.")
            conjuntos = "".join(
                f"<set><setSpec>{ruta}</setSpec><setName>{escape(n)}</setName></set>"
                f"<set><setSpec>{ruta}:ART</setSpec><setName>Artículos</setName></set>"
                f"<set><setSpec>{ruta}:REV</setSpec><setName>Revisiones</setName></set>"
                for ruta, n in revistas.items())
            return f"{cabeza}<ListSets>{conjuntos}</ListSets>{pie}"
        if verbo != "ListRecords":
            return error("badVerb", "Verbo no válido.")

        if "resumptionToken" in q:
            try:
                conjunto, desde, inicio = q["resumptionToken"].split("|")
                inicio = int(inicio)
            except ValueError:
                return error("badResumptionToken", "Token no válido.")
        else:
            if q.get("metadataPrefix") != "oai_dc":
                return error("cannotDisseminateFormat", "Solo oai_dc.")
            conjunto, desde, inicio = q.get("set", ""), q.get("from", ""), 0

        seleccion = [r for r in portal["registros"]
                     if (not conjunto or r["revista"] == conjunto or f"{r['revista']}:{r['seccion']}" == conjunto)
                     and (not desde or r["datestamp"][:10] >= desde)]
        if not seleccion:
            return error("noRecordsMatch", "No hay registros.")
        tamano = portal["pagina"]
        pagina = seleccion[inicio:inicio + tamano]
        danos, referencias = portal.get("danos", {}), portal.get("referencias", False)
        cuerpo = "".join(_xml_registro(r, revistas.get(r["revista"], r["revista"]), danos.get(r["n"]), referencias)
                         for r in pagina)
        siguiente = inicio + tamano
        token = (f'<resumptionToken completeListSize="{len(seleccion)}" cursor="{inicio}">'
                 f"{conjunto}|{desde}|{siguiente}</resumptionToken>" if siguiente < len(seleccion)
                 else f'<resumptionToken completeListSize="{len(seleccion)}" cursor="{inicio}"/>')
        return f"{cabeza}<ListRecords>{cuerpo}{token}</ListRecords>{pie}"


def iniciar(robots: str = "User-agent: *\nAllow: /\n", puerto: int = 0):
    """Arranca el servidor en un hilo. Devuelve (servidor, dirección base, datos compartidos)."""
    servidor = ThreadingHTTPServer(("127.0.0.1", puerto), _Manejador)
    host = f"127.0.0.1:{servidor.server_address[1]}"
    revistas = {"rev-a": "Revista de Prueba A", "rev-b": "Revista de Prueba B"}
    normal = _registros(host, "normal", ("rev-a", "rev-b"))
    copia = [dict(normal[0], id="oai:copia.prueba:article/1", revista="rev-c",
                  url=f"http://{host}/copia/index.php/rev-c/article/view/1")]
    como = lambda nombre, **extra: {"tipo": "ojs", "revistas": revistas, "pagina": 4, "ya_fallo": set(),
                                    "registros": _registros(host, nombre, ("rev-a", "rev-b")), **extra}
    servidor.datos = {
        "robots": robots,
        "peticiones": [],
        "portales": {
            "normal": {"tipo": "ojs", "revistas": revistas, "registros": normal, "pagina": 4},
            "copia": {"tipo": "ojs", "revistas": {"rev-c": "Revista de Prueba C"}, "registros": copia, "pagina": 4},
            "vacio": {"tipo": "ojs", "revistas": {}, "registros": [], "pagina": 4},
            # Anuncia una tercera revista que no entrega ningún artículo por OAI.
            "convacia": como("convacia", revistas={**revistas, "rev-vacia": "Revista Vacía"}),
            "antibots": {"tipo": "html"},
            "inestable": {"tipo": "ojs", "revistas": revistas, "registros": normal[:3], "pagina": 2,
                          "falla_primero": True, "ya_fallo": set()},
            "sucio": como("sucio", danos={2: "control", 5: "entidad"}),
            "roto": como("roto", danos={6: "roto"}),
            "cortado": como("cortado", cortar=("rev-b", 4)),
            "pasajero": como("pasajero", antibots_una_vez=True),
            "mitad": como("mitad", antibots_en="rev-b"),
            "referencias": como("referencias", referencias=True),
        },
    }
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    return servidor, f"http://{host}", servidor.datos
