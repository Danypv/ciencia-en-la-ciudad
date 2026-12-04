"""
Completa los artículos cosechados con datos de OpenAlex, a partir de su DOI.

OpenAlex es un catálogo abierto (licencia CC0) de la producción científica mundial. De cada
artículo que encuentra por DOI se toman:

    · el área y el tema (clasificación común para todas las revistas → tendencias comparables)
    · las instituciones de los autores, con su ciudad y país (¿quién escribe en las revistas de la ciudad?)
    · el ORCID de los autores
    · cuántas veces ha sido citado
    · si fue retractado (OpenAlex integra los datos de Retraction Watch)
    · su estado de acceso abierto

Los datos de OpenAlex se guardan aparte, en datos/openalex/, sin tocar lo cosechado de las
revistas. El índice los une al construirse.

Clave: desde el 13 de febrero de 2026 la API pide una clave gratuita
(https://openalex.org/settings/api). Se lee de la variable de entorno OPENALEX_API_KEY y
nunca se escribe en los archivos del proyecto.

Costo: se piden 50 DOI por consulta. Cada consulta filtrada cuesta US$0,0001 y la clave
gratuita da US$1 diario: 60.000 artículos ≈ 1.200 consultas ≈ US$0,12.

Si OpenAlex rechaza un lote (HTTP 400, casi siempre por un DOI mal escrito en la revista), el lote
se parte en dos hasta aislar el DOI culpable, que queda marcado como rechazado; los demás se
consultan con normalidad.

Antes de unir los datos con un artículo se comprueba que la obra de OpenAlex sea ese artículo:
que comparta el ISSN o el nombre de la revista, o que el título coincida. Así un DOI mal puesto
en la revista no trae el área, las citas o un aviso de retractación de otra obra.

Uso:  python -m cosechador.openalex [--maximo 2000]
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from . import configuracion
from .almacen import Almacen

BASE = "https://api.openalex.org"
LOTE = 50  # OpenAlex acepta hasta 50 valores por filtro
# «title» y «primary_location» (revista e ISSN) sirven para comprobar que la obra es el artículo.
CAMPOS_OBRA = ("id,doi,title,primary_location,primary_topic,authorships,cited_by_count,is_retracted,"
               "open_access,language,referenced_works_count")
RE_DOI_CONSULTABLE = re.compile(r"10\.\d{4,9}/\S{2,}")
PALABRAS_VACIAS = {"del", "los", "las", "con", "una", "uno", "por", "para", "que", "sus", "entre", "sobre",
                   "como", "desde", "hacia", "este", "esta", "estos", "estas", "the", "and", "for", "with",
                   "from", "into", "its", "their", "das", "dos", "uma", "nas", "nos"}
CAMPOS_INSTITUCION = "id,display_name,ror,country_code,geo,type"

# Municipios que cuentan como «Medellín y alrededores» al clasificar la procedencia de los autores.
MUNICIPIOS_LOCALES = {"medellin", "envigado", "itagui", "bello", "sabaneta", "caldas", "la estrella",
                      "copacabana", "girardota", "barbosa", "rionegro"}

PROCEDENCIA_LOCAL = "Medellín y alrededores"
PROCEDENCIA_NACIONAL = "Otras regiones de Colombia"
PROCEDENCIA_COLOMBIA_SIN_CIUDAD = "Colombia (ciudad sin dato)"
PROCEDENCIA_EXTERIOR = "Exterior"
PROCEDENCIA_SIN_DATO = "Sin dato de afiliación"

# Las 26 áreas de OpenAlex (y sus 4 dominios), en español.
AREAS = {
    "Agricultural and Biological Sciences": "Ciencias agrícolas y biológicas",
    "Arts and Humanities": "Artes y humanidades",
    "Biochemistry, Genetics and Molecular Biology": "Bioquímica, genética y biología molecular",
    "Business, Management and Accounting": "Negocios, administración y contabilidad",
    "Chemical Engineering": "Ingeniería química",
    "Chemistry": "Química",
    "Computer Science": "Ciencias de la computación",
    "Decision Sciences": "Ciencias de la decisión",
    "Dentistry": "Odontología",
    "Earth and Planetary Sciences": "Ciencias de la Tierra y planetarias",
    "Economics, Econometrics and Finance": "Economía, econometría y finanzas",
    "Energy": "Energía",
    "Engineering": "Ingeniería",
    "Environmental Science": "Ciencias ambientales",
    "Health Professions": "Profesiones de la salud",
    "Immunology and Microbiology": "Inmunología y microbiología",
    "Materials Science": "Ciencia de materiales",
    "Mathematics": "Matemáticas",
    "Medicine": "Medicina",
    "Multidisciplinary": "Multidisciplinar",
    "Neuroscience": "Neurociencia",
    "Nursing": "Enfermería",
    "Pharmacology, Toxicology and Pharmaceutics": "Farmacología, toxicología y farmacia",
    "Physics and Astronomy": "Física y astronomía",
    "Psychology": "Psicología",
    "Social Sciences": "Ciencias sociales",
    "Veterinary": "Veterinaria",
}
DOMINIOS = {"Health Sciences": "Ciencias de la salud", "Life Sciences": "Ciencias de la vida",
            "Physical Sciences": "Ciencias físicas", "Social Sciences": "Ciencias sociales"}


class ErrorOpenAlex(Exception):
    def __init__(self, mensaje: str, codigo: int | None = None):
        super().__init__(mensaje)
        self.codigo = codigo


def normalizar_doi(doi: str) -> str:
    doi = (doi or "").strip().lower()
    for prefijo in ("https://doi.org/", "http://doi.org/", "doi:"):
        if doi.startswith(prefijo):
            doi = doi[len(prefijo):]
    return doi


def _sin_tildes(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower().strip()


# ---------------------------------------------------------------------- cliente


class ClienteOpenAlex:
    def __init__(self, clave: str, agente: str, base: str = BASE, pausa: float = 0.2, intentos: int = 4):
        self.clave, self.agente, self.base = clave, agente, base.rstrip("/")
        self.pausa, self.intentos = pausa, intentos
        self.consultas = 0
        self._ultima = 0.0

    def _get(self, ruta: str, parametros: dict) -> dict:
        consulta = {**parametros, "api_key": self.clave}
        url = f"{self.base}{ruta}?{urllib.parse.urlencode(consulta)}"
        ultimo = "sin respuesta"
        for intento in range(1, self.intentos + 1):
            espera = self.pausa - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            try:
                peticion = urllib.request.Request(url, headers={"User-Agent": self.agente, "Accept": "application/json"})
                with urllib.request.urlopen(peticion, timeout=60) as r:
                    self._ultima = time.monotonic()
                    self.consultas += 1
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                self._ultima = time.monotonic()
                self.consultas += 1
                if e.code in (401, 403):
                    raise ErrorOpenAlex(f"OpenAlex rechazó la clave (HTTP {e.code}). Revisa OPENALEX_API_KEY.", e.code) from e
                if e.code == 404:
                    raise ErrorOpenAlex("OpenAlex no tiene ese registro (HTTP 404).", 404) from e
                if e.code == 429 or e.code >= 500:
                    ultimo = f"HTTP {e.code}"
                    if intento < self.intentos:
                        time.sleep(min(float(e.headers.get("Retry-After") or 5 * intento), 120))
                        continue
                    if e.code == 429:
                        raise ErrorOpenAlex("OpenAlex respondió 429: probablemente se agotó el cupo del día. "
                                            "Vuelve a ejecutar mañana; lo ya consultado queda guardado.", 429) from e
                    break
                raise ErrorOpenAlex(f"OpenAlex respondió HTTP {e.code}.", e.code) from e
            except (urllib.error.URLError, TimeoutError) as e:
                ultimo = str(getattr(e, "reason", e))
                if intento < self.intentos:
                    time.sleep(5 * intento)
        raise ErrorOpenAlex(f"No se pudo consultar OpenAlex ({ultimo}).")

    def clave_valida(self) -> bool | None:
        """Comprueba la clave con /rate-limit (no gasta cupo). None si no se pudo saber."""
        try:
            self._get("/rate-limit", {})
            return True
        except ErrorOpenAlex as e:
            if e.codigo in (401, 403):
                return False
            return None

    def obras_por_doi(self, dois: list[str]) -> list[dict]:
        filtro = "doi:" + "|".join(f"https://doi.org/{d}" for d in dois)
        datos = self._get("/works", {"filter": filtro, "per_page": LOTE, "select": CAMPOS_OBRA})
        return datos.get("results", [])

    def obra_por_doi(self, doi: str) -> dict | None:
        """Consulta individual (gratuita) para los DOI con caracteres que rompen el filtro (| o ,)."""
        try:
            return self._get(f"/works/doi:{urllib.parse.quote(doi, safe='/')}", {"select": CAMPOS_OBRA})
        except ErrorOpenAlex as e:
            if e.codigo == 404:
                return None
            raise

    def instituciones(self, ids: list[str]) -> list[dict]:
        filtro = "id:" + "|".join(i.rsplit("/", 1)[-1] for i in ids)
        datos = self._get("/institutions", {"filter": filtro, "per_page": LOTE, "select": CAMPOS_INSTITUCION})
        return datos.get("results", [])


# ---------------------------------------------------------------------- caché en disco


class CacheOpenAlex:
    """datos/openalex/obras.json.gz (por DOI) e instituciones.json.gz (por id)."""

    def __init__(self, carpeta_datos: Path):
        self.carpeta = Path(carpeta_datos) / "openalex"
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.obras = self._leer("obras.json.gz")
        self.instituciones = self._leer("instituciones.json.gz")

    def _leer(self, nombre: str) -> dict:
        ruta = self.carpeta / nombre
        if not ruta.exists():
            return {}
        with gzip.open(ruta, "rt", encoding="utf-8") as f:
            return json.load(f)

    def guardar(self) -> None:
        for nombre, datos in (("obras.json.gz", self.obras), ("instituciones.json.gz", self.instituciones)):
            temporal = self.carpeta / (nombre + ".tmp")
            with gzip.open(temporal, "wt", encoding="utf-8") as f:
                json.dump(datos, f, ensure_ascii=False)
            os.replace(temporal, self.carpeta / nombre)


# ---------------------------------------------------------------------- consulta


def enriquecer(carpeta_datos: Path, cliente: ClienteOpenAlex, maximo_consultas: int = 2000,
               reconsultar_dias: int = 30) -> dict:
    """Consulta en OpenAlex los DOI que faltan (y los que tienen datos de más de `reconsultar_dias`)."""
    cache = CacheOpenAlex(carpeta_datos)
    hoy = date.today()
    limite = (hoy - timedelta(days=reconsultar_dias)).isoformat()

    todos = sorted({normalizar_doi(f["doi"]) for f in Almacen(carpeta_datos).todos()
                    if f.get("doi") and not f.get("borrado")})
    dois = [d for d in todos if RE_DOI_CONSULTABLE.fullmatch(d)]
    nuevos = [d for d in dois if d not in cache.obras]
    viejos = [d for d in dois if d in cache.obras and _reconsultar(cache.obras[d], limite)]
    pendientes = nuevos + viejos  # primero lo que nunca se ha consultado
    raros = [d for d in pendientes if "|" in d or "," in d]
    normales = [d for d in pendientes if d not in raros]

    resumen = {"dois": len(todos), "invalidos": len(todos) - len(dois), "pendientes": len(pendientes),
               "consultados": 0, "encontrados": 0, "no_encontrados": 0, "rechazados": 0,
               "consultas": 0, "aviso": ""}

    def consultar_lote(lote: list[str]) -> None:
        try:
            halladas = {normalizar_doi(o.get("doi")): o for o in cliente.obras_por_doi(lote)}
        except ErrorOpenAlex as e:
            if e.codigo != 400:
                raise
            # Un DOI del lote rompe la consulta: se parte en dos hasta aislarlo.
            if len(lote) == 1:
                cache.obras[lote[0]] = {"encontrado": False, "rechazado": True, "consultado": hoy.isoformat()}
                resumen["rechazados"] += 1
                return
            mitad = len(lote) // 2
            consultar_lote(lote[:mitad])
            consultar_lote(lote[mitad:])
            return
        for doi in lote:
            _registrar(cache, doi, halladas.get(doi), hoy, resumen)

    try:
        for i in range(0, len(normales), LOTE):
            if cliente.consultas >= maximo_consultas:
                resumen["aviso"] = (f"Se alcanzó el máximo de {maximo_consultas} consultas; "
                                    "el resto se consultará en la próxima ejecución.")
                break
            consultar_lote(normales[i:i + LOTE])
            if i % (LOTE * 20) == 0:
                cache.guardar()  # guardar de vez en cuando: si algo falla, no se pierde lo consultado
        for doi in raros:
            if cliente.consultas >= maximo_consultas:
                break
            _registrar(cache, doi, cliente.obra_por_doi(doi), hoy, resumen)

        # Instituciones de los autores que aún no conocemos (para saber su ciudad).
        conocidas = set(cache.instituciones)
        por_buscar = sorted({inst["id"] for o in cache.obras.values() if o.get("encontrado")
                             for a in o["datos"].get("authorships", []) for inst in a.get("institutions", [])
                             if inst.get("id") and inst["id"] not in conocidas})
        for i in range(0, len(por_buscar), LOTE):
            if cliente.consultas >= maximo_consultas:
                break
            for inst in cliente.instituciones(por_buscar[i:i + LOTE]):
                cache.instituciones[inst["id"]] = inst
    except ErrorOpenAlex as e:
        resumen["aviso"] = str(e)
    finally:
        cache.guardar()
    resumen["consultados"] = resumen["encontrados"] + resumen["no_encontrados"] + resumen["rechazados"]
    resumen["consultas"] = cliente.consultas
    resumen["costo_estimado_usd"] = round(cliente.consultas * 0.0001, 4)
    return resumen


def _reconsultar(entrada: dict, limite: str) -> bool:
    """Datos con más días de los permitidos, u obras encontradas antes de que se pidieran el título
    y la revista (hacen falta para comprobar que la obra es el artículo)."""
    if entrada.get("consultado", "") < limite:
        return True
    return bool(entrada.get("encontrado")) and "primary_location" not in entrada.get("datos", {})


def _registrar(cache: CacheOpenAlex, doi: str, obra: dict | None, hoy: date, resumen: dict) -> None:
    if obra:
        cache.obras[doi] = {"encontrado": True, "consultado": hoy.isoformat(), "datos": obra}
        resumen["encontrados"] += 1
    else:
        cache.obras[doi] = {"encontrado": False, "consultado": hoy.isoformat()}
        resumen["no_encontrados"] += 1


# ---------------------------------------------------------------------- unión con la ficha


def procedencia(institucion: dict | None) -> str | None:
    if not institucion:
        return None
    pais = (institucion.get("country_code") or (institucion.get("geo") or {}).get("country_code") or "").upper()
    ciudad = _sin_tildes((institucion.get("geo") or {}).get("city", ""))
    if pais == "CO":
        if ciudad in MUNICIPIOS_LOCALES:
            return PROCEDENCIA_LOCAL
        return PROCEDENCIA_NACIONAL if ciudad else PROCEDENCIA_COLOMBIA_SIN_CIUDAD
    return PROCEDENCIA_EXTERIOR if pais else None


def _palabras(texto: str) -> set[str]:
    return {p for p in re.findall(r"[a-z0-9]+", _sin_tildes(texto)) if len(p) >= 3 and p not in PALABRAS_VACIAS}


def coincide(ficha: dict, obra: dict) -> bool:
    """¿La obra que OpenAlex tiene con ese DOI es este artículo?

    Basta una de tres señales: el mismo ISSN, el mismo nombre de revista o un título que comparta al
    menos el 60 % de sus palabras con alguno de los títulos del artículo. Las obras consultadas antes
    de que se pidieran título y revista no se pueden comprobar y se aceptan hasta que se reconsulten.
    """
    if "title" not in obra and "primary_location" not in obra:
        return True
    fuente = (obra.get("primary_location") or {}).get("source") or {}
    issn_oa = {i.upper() for i in (fuente.get("issn") or []) + [fuente.get("issn_l") or ""] if i}
    issn = {i.upper() for i in ficha.get("issn", []) if i}
    revista_oa, revista = _palabras(fuente.get("display_name") or ""), _palabras(ficha.get("revista", ""))
    titulo_oa = _palabras(obra.get("title") or "")
    titulos = [p for t in (ficha.get("titulo") or {}).values() if (p := _palabras(t))]

    comparables = 0
    if issn_oa and issn:
        comparables += 1
        if issn_oa & issn:
            return True
    if revista_oa and revista:
        comparables += 1
        if revista_oa == revista:
            return True
    if titulo_oa and titulos:
        comparables += 1
        if any(len(p & titulo_oa) / min(len(p), len(titulo_oa)) >= 0.6 for p in titulos):
            return True
    # Solo se descarta con evidencia: si no hubo nada que comparar, se acepta.
    return comparables == 0


def datos_para_ficha(ficha: dict, cache: CacheOpenAlex, motivos: Counter | None = None) -> dict:
    """Lo que el índice necesita de OpenAlex para una ficha. Vacío si no hay DOI, si no se encontró
    o si la obra de OpenAlex no es este artículo. En `motivos` suma por qué un artículo con DOI se
    quedó sin datos: «sin consultar», «sin registro» (OpenAlex no lo tiene) o «no coincide»."""
    if not ficha.get("doi"):
        return {}
    entrada = cache.obras.get(normalizar_doi(ficha.get("doi", "")))
    if not entrada or not entrada.get("encontrado"):
        if motivos is not None:
            motivos["sin consultar" if not entrada else "sin registro"] += 1
        return {}
    obra = entrada["datos"]
    if not coincide(ficha, obra):
        if motivos is not None:
            motivos["no coincide"] += 1
        return {}
    tema = obra.get("primary_topic") or {}
    area_en = (tema.get("field") or {}).get("display_name", "")
    dominio_en = (tema.get("domain") or {}).get("display_name", "")

    procedencias, paises, orcids = set(), set(), []
    afiliaciones = []
    for autoria in obra.get("authorships", []):
        autor = autoria.get("author") or {}
        if autor.get("orcid"):
            orcids.append(f"{autor.get('display_name', '')}|{autor['orcid'].rsplit('/', 1)[-1]}")
        instituciones = autoria.get("institutions") or []
        vinculadas = []
        for inst in instituciones:
            completa = {**inst, **cache.instituciones.get(inst.get("id"), {})}
            vinculadas.append({"openalex_id": completa.get("id") or "", "ror": completa.get("ror") or "",
                               "nombre": completa.get("display_name") or "", "pais": completa.get("country_code") or ""})
            p = procedencia(completa)
            if p:
                procedencias.add(p)
            if completa.get("country_code"):
                paises.add(completa["country_code"].upper())
        afiliaciones.append({"autor_openalex_id": autor.get("id") or "", "nombre": autor.get("display_name") or "",
                             "orcid": autor.get("orcid") or "", "instituciones": vinculadas})
        if not instituciones:
            # Sin institución identificada, OpenAlex a veces conserva al menos el país de la afiliación.
            for pais in autoria.get("countries") or []:
                paises.add(pais.upper())
                procedencias.add(PROCEDENCIA_COLOMBIA_SIN_CIUDAD if pais.upper() == "CO" else PROCEDENCIA_EXTERIOR)
    if not procedencias:
        procedencias.add(PROCEDENCIA_SIN_DATO)

    return {
        "openalex_id": obra.get("id", ""),
        "area": AREAS.get(area_en, area_en),
        "dominio": DOMINIOS.get(dominio_en, dominio_en),
        "tema": tema.get("display_name", ""),
        "subarea": (tema.get("subfield") or {}).get("display_name", ""),
        "citas": int(obra.get("cited_by_count") or 0),
        "retractado": bool(obra.get("is_retracted")),
        "acceso_abierto": (obra.get("open_access") or {}).get("oa_status", ""),
        "procedencia": sorted(procedencias),
        "paises": sorted(paises),
        "orcids": orcids,
        "afiliaciones": afiliaciones,
        "fuente_afiliaciones": "OpenAlex",
        "consultado": entrada.get("consultado", ""),
    }


# ---------------------------------------------------------------------- programa


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Completa los artículos con datos de OpenAlex.")
    p.add_argument("--maximo", type=int, default=2000, help="máximo de consultas en esta ejecución (por defecto 2000)")
    p.add_argument("--reconsultar-dias", type=int, default=30,
                   help="vuelve a consultar los datos con más de N días (las citas cambian)")
    p.add_argument("--proyecto", type=Path, help="ruta de proyecto.toml")
    args = p.parse_args(argv)

    clave = os.environ.get("OPENALEX_API_KEY", "").strip()
    if not clave:
        print("Falta la clave de OpenAlex. Créala gratis en https://openalex.org/settings/api y guárdala en la "
              "variable de entorno OPENALEX_API_KEY (el README explica cómo).", file=sys.stderr)
        return 2
    proyecto, _ = configuracion.leer(args.proyecto)
    try:
        configuracion.revisar_identificacion(proyecto)
    except configuracion.ConfiguracionIncompleta as e:
        print(e, file=sys.stderr)
        return 2
    agente, _ = configuracion.agente(proyecto)
    datos = Path(proyecto.get("cosecha", {}).get("carpeta_datos", "datos"))
    datos = datos if datos.is_absolute() else configuracion.RAIZ / datos
    base = os.environ.get("OPENALEX_BASE", BASE)  # solo para pruebas con un servidor simulado

    r = enriquecer(datos, ClienteOpenAlex(clave, agente, base), args.maximo, args.reconsultar_dias)
    print(describir(r))
    if r["aviso"]:
        print(f"Aviso: {r['aviso']}")
    return 0


def describir(r: dict) -> str:
    """Resumen de una ejecución en una línea, con lo realmente consultado (no lo previsto)."""
    texto = (f"OpenAlex: {r['dois']} DOI distintos, {r['pendientes']} por consultar, {r['consultados']} consultados: "
             f"{r['encontrados']} encontrados, {r['no_encontrados']} sin registro")
    if r.get("rechazados"):
        texto += f", {r['rechazados']} rechazados por mal escritos"
    texto += f". {r['consultas']} consultas, unos US${r['costo_estimado_usd']}."
    if r["consultados"] < r["pendientes"]:
        texto += f" Quedan {r['pendientes'] - r['consultados']} para la próxima ejecución."
    if r.get("invalidos"):
        texto += f" {r['invalidos']} DOI no tienen forma de DOI y no se consultaron."
    return texto


if __name__ == "__main__":
    sys.exit(main())
