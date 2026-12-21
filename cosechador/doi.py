"""Recuperación auxiliar. Solo se aceptan coincidencias bibliográficas únicas."""
import hashlib
import json
import re
import time
import unicodedata
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from urllib import request, parse, error, robotparser

from .normalizar import limpiar_doi


def texto(s):
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", s.casefold())
                               .encode("ascii", "ignore").decode()))


def identificador(s):
    s = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", s.strip().lower())
    return s if s and limpiar_doi(s) == s else ""


def firma(f):
    valores = [f.get(k) for k in ("titulo", "autores", "anio", "url", "issn", "revista")]
    return hashlib.sha256(json.dumps(valores, sort_keys=True).encode()).hexdigest()


def clave(f):
    return f["portal"] + "|" + f["id"]


def leer(carpeta):
    ruta = carpeta / "doi_aux.json"
    return json.loads(ruta.read_text(encoding="utf8")) if ruta.exists() else {}


def aplicar(fichas, cache):
    # Evitar que la deduplicación del índice oculte dos fichas por un DOI auxiliar.
    ocupados = {f["doi"].lower() for f in fichas if f.get("doi") and not f.get("borrado")}
    candidatos = []
    for f in fichas:
        if f.get("doi") or f.get("borrado"):
            continue
        r = cache.get(clave(f))
        if r and r.get("doi") and r["firma"] == firma(f):
            candidatos.append((f, r))
    frecuencias = Counter(r["doi"] for _, r in candidatos)
    for f, r in candidatos:
        if r["doi"] not in ocupados and frecuencias[r["doi"]] == 1:
            f.update(doi=r["doi"], doi_fuente=r["fuente"], doi_consulta=r["fecha"])
    return fichas


class Cabecera(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.activa = False

    def handle_starttag(self, tag, attrs):
        if tag in ("head", "body"):
            self.activa = tag == "head"
        if self.activa and tag == "meta":
            a = dict(attrs)
            nombre = (a.get("name") or "").lower()
            self.meta.setdefault(nombre, []).append(a.get("content") or "")

    def handle_endtag(self, tag):
        if tag == "head":
            self.activa = False


def coincide(f, titulos, anio, autor, issn, revistas):
    comunes = set(map(texto, titulos)) & set(map(texto, f["titulo"].values()))
    if not any(len(t) >= 20 for t in comunes) or str(anio) != str(f["anio"]):
        return False
    apellido = texto(autor.split(",")[0])
    nombre = texto(f["autores"][0].split(",")[0])
    if not apellido or not nombre or not (
            apellido == nombre or nombre.endswith(" " + apellido) or apellido.endswith(" " + nombre)):
        return False
    if issn and f.get("issn"):
        return bool(set(issn) & set(f["issn"]))
    return bool(f.get("revista") and texto(f["revista"]) in map(texto, revistas))


def desde_html(f, contenido):
    parser = Cabecera()
    parser.feed(contenido)
    m = parser.meta
    ids = {identificador(s) for k in ("citation_doi", "dc.identifier.doi", "dc.identifier")
           for s in m.get(k, [])} - {""}
    if len(ids) > 1:
        return "", "conflicto"
    if not ids:
        return "", ""
    fecha = (m.get("citation_publication_date") or m.get("citation_date") or [""])[0]
    if coincide(f, m.get("citation_title", []), fecha[:4], m.get("citation_author", [""])[0],
                m.get("citation_issn", []), m.get("citation_journal_title", [])):
        return ids.pop(), "editorial"
    return "", "revisar"


def desde_crossref(f, obras):
    ids = set()
    for o in obras:
        if o.get("type") != "journal-article":
            continue
        anio = o.get("published", {}).get("date-parts", [[None]])[0][0]
        autor = (o.get("author") or [{}])[0].get("family", "")
        if coincide(f, o.get("title", []), anio, autor, o.get("ISSN", []), o.get("container-title", [])):
            doi = identificador(o.get("DOI", ""))
            if doi:
                ids.add(doi)
    if len(ids) == 1:
        return ids.pop(), "crossref"
    return "", "conflicto" if ids else "sin_coincidencia"


class SinRedireccion(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Cliente:
    def __init__(self, agente, contacto, pausa):
        self.agente, self.contacto, self.pausa = agente, contacto, pausa
        self.http = request.build_opener(SinRedireccion)
        self.robots, self.ultima, self.suspendidos = {}, {}, set()

    def descargar(self, url):
        host = parse.urlsplit(url).hostname
        if host in self.suspendidos:
            raise OSError("pausa")
        pausa = 1.1 if host == "api.crossref.org" else self.pausa
        time.sleep(max(0, self.ultima.get(host, 0) + pausa - time.monotonic()))
        self.ultima[host] = time.monotonic()
        try:
            req = request.Request(url, headers={"User-Agent": self.agente})
            with self.http.open(req, timeout=8) as r:
                return r.read(1500000).decode("utf8", "replace")
        except error.HTTPError as exc:
            if exc.code in (403, 429, 503):
                self.suspendidos.add(host)
            if exc.code == 404 and url.endswith("/robots.txt"):
                return ""
            raise

    def buscar(self, f, host):
        url = f.get("url", "")
        if host and url.startswith("https://" + host + "/") and "/article/view/" in url:
            try:
                if host not in self.robots:
                    reglas = robotparser.RobotFileParser()
                    reglas.parse(self.descargar("https://" + host + "/robots.txt").splitlines())
                    self.robots[host] = reglas
                if self.robots[host].can_fetch(self.agente, url):
                    doi, estado = desde_html(f, self.descargar(url))
                    if estado:
                        return doi, estado
            except OSError:
                pass
        titulo = f["titulo"].get("es") or next(iter(f["titulo"].values()))
        query = parse.urlencode({"query.bibliographic": titulo[:300], "rows": 5,
                                 "mailto": self.contacto})
        datos = json.loads(self.descargar("https://api.crossref.org/works?" + query))
        return desde_crossref(f, datos["message"]["items"])


def guardar_cache(carpeta, cache):
    ruta = carpeta / "doi_aux.json"
    temporal = ruta.with_suffix(".tmp")
    temporal.write_text(json.dumps(cache, sort_keys=True, ensure_ascii=False, indent=1), encoding="utf8")
    temporal.replace(ruta)


def completar(almacen, portales, cliente, limite, segundos=600):
    if limite <= 0:
        return "Desactivado"
    hosts = {p["id"]: parse.urlsplit(p["oai"]).hostname for p in portales if p["activo"]}
    cache = leer(almacen.carpeta)
    hoy = date.today()
    pendientes = []
    for f in almacen.todos(crudos=True):
        if (f["portal"] not in hosts or f.get("borrado") or f.get("doi") or not f.get("anio")
                or not f.get("autores") or not f.get("titulo") or not f.get("revista")
                or max(map(len, f["titulo"].values())) < 20):
            continue
        r = cache.get(clave(f))
        if r and r["firma"] == firma(f):
            espera = 2 if r.get("fuente") == "error" else 90
            if r.get("doi") or (hoy - date.fromisoformat(r["fecha"])).days < espera:
                continue
        pendientes.append(((r or {}).get("fecha", ""), hashlib.sha256(clave(f).encode()).digest(), f))
    fin = time.monotonic() + segundos
    cuenta = Counter()
    motivo = ""
    for _, _, f in sorted(pendientes, key=lambda t: t[:2])[:limite]:
        if time.monotonic() >= fin:
            motivo = " Límite de tiempo alcanzado."
            break
        if isinstance(cliente, Cliente) and "api.crossref.org" in cliente.suspendidos:
            motivo = " Crossref suspendido por respuesta del servidor; pendientes intactos."
            break
        try:
            doi, fuente = cliente.buscar(f, hosts[f["portal"]])
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            doi, fuente = "", "error"
        cuenta[fuente] += 1
        cache[clave(f)] = dict(doi=doi, fuente=fuente, fecha=hoy.isoformat(), firma=firma(f))
        if sum(cuenta.values()) % 25 == 0:
            guardar_cache(almacen.carpeta, cache)
    guardar_cache(almacen.carpeta, cache)
    return f"Evaluadas {sum(cuenta.values())} de {len(pendientes)} pendientes. Resultados {dict(cuenta)}{motivo}"


def main():
    """Procesa un lote en una copia de investigación sin publicar el sitio."""
    import argparse
    from pathlib import Path
    from . import configuracion
    from .almacen import Almacen

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("carpeta", type=Path)
    parser.add_argument("--limite", type=int, default=250)
    parser.add_argument("--segundos", type=int, default=600)
    args = parser.parse_args()
    if not (args.carpeta / "registros").is_dir():
        parser.error("Falta la carpeta registros de la cosecha")
    proyecto, portales = configuracion.leer()
    configuracion.revisar_identificacion(proyecto)
    cliente = Cliente(configuracion.agente(proyecto)[0], proyecto["proyecto"]["contacto"],
                      proyecto["cosecha"]["pausa_segundos"])
    print(completar(Almacen(args.carpeta), portales, cliente, args.limite, args.segundos))


if __name__ == "__main__":
    main()
