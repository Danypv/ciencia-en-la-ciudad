"""
Convierte un registro OAI-PMH en Dublin Core (oai_dc) en una ficha común.

Cada portal escribe sus metadatos un poco distinto. Esta ficha es la forma única
con la que trabajan el índice de búsqueda y el análisis de tendencias:

    id, portal, institucion, municipio, revista_ruta, revista, seccion,
    titulo{idioma: texto}, autores[], resumen{idioma: texto},
    palabras_clave{idioma: [..]}, fecha, anio, tipo[], idioma,
    doi, url, archivos[], issn[], fuente, volumen, numero, paginas, licencia,
    actualizado, borrado, cosechado, normalizador

«normalizador» es la versión de estas reglas con la que se leyó el registro. Cuando las reglas
cambian (NORMALIZADOR sube), el cosechador vuelve a pedir completas las revistas leídas con la
versión anterior.

Historia de NORMALIZADOR:
    1  versión inicial
    2  el DOI se toma solo de dc:identifier (algunos portales ponen en dc:relation las referencias
       bibliográficas, con «/*ref*/» delante, y su DOI se tomaba como el del artículo); además se
       limpian los DOI mal escritos (doble barra, prefijo repetido, restos de una URL)
"""

from __future__ import annotations

import html
import re
from urllib.parse import urlsplit, urlunsplit
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

NORMALIZADOR = 2

OAI = "{http://www.openarchives.org/OAI/2.0/}"
OAI_DC = "{http://www.openarchives.org/OAI/2.0/oai_dc/}"
DC = "{http://purl.org/dc/elements/1.1/}"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

# Caracteres que Crossref recomienda para los DOI (cubren casi todos los registrados). Lo que sigue
# fuera de este juego, como «?casa_token=…» o una letra pegada, no es parte del DOI.
RE_DOI = re.compile(r"10\.\d{4,9}/+[-._;()/:a-z0-9]+", re.IGNORECASE)
RE_ISSN = re.compile(r"\b\d{4}-\d{3}[\dXx]\b")
# Solo lo que parece una etiqueta HTML (<p>, </em>, <br/>): así no se pierde texto como «p<0.05 y p>0.01».
RE_ETIQUETA = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>]*)?/?>")
RE_ESPACIOS = re.compile(r"\s+")

# OJS escribe en dc:source «Revista; Vol. 21 Núm. 40 (2024): Título del número; 15-30».
# De ahí salen volumen, número y páginas, que hacen falta para citar.
RE_VOLUMEN = re.compile(r"\b(?:Vol(?:umen|ume)?\.?|v\.)\s*(\d+[A-Za-z]?)", re.IGNORECASE)
RE_NUMERO = re.compile(r"\b(?:N[úu]m(?:ero)?\.?|No\.?|N\.?\s?º|Nro\.?|Issue|n\.)\s*(\d+(?:[-/]\d+)?[A-Za-z]?)",
                       re.IGNORECASE)
RE_PAGINAS = re.compile(r"^(?:p{1,2}\.\s*)?([eE]?\d+)\s*(?:[-–—]\s*([eE]?\d+))?$")

# Códigos de idioma que usan los OJS (es, es-ES, es_ES, spa...) llevados a dos letras.
IDIOMAS = {"spa": "es", "esp": "es", "eng": "en", "por": "pt", "fra": "fr", "fre": "fr",
           "ita": "it", "deu": "de", "ger": "de"}


def limpiar(texto: str | None) -> str:
    """Quita etiquetas HTML y entidades, y deja un solo espacio entre palabras."""
    if not texto:
        return ""
    texto = html.unescape(RE_ETIQUETA.sub(" ", texto))
    return RE_ESPACIOS.sub(" ", texto).strip()


def idioma_corto(codigo: str | None) -> str:
    if not codigo:
        return ""
    codigo = codigo.strip().lower().replace("_", "-")
    if codigo in IDIOMAS:
        return IDIOMAS[codigo]
    return codigo.split("-")[0][:2]


def _valores(dc: ET.Element, campo: str) -> list[tuple[str, str]]:
    """Pares (idioma, texto limpio) de un campo Dublin Core, sin vacíos."""
    salida = []
    for nodo in dc.findall(DC + campo):
        texto = limpiar(nodo.text)
        if texto:
            salida.append((idioma_corto(nodo.get(XML_LANG)), texto))
    return salida


def _por_idioma(pares: list[tuple[str, str]]) -> dict[str, str]:
    """Primer texto de cada idioma. Si un texto no dice su idioma, va con la clave «xx»."""
    salida: dict[str, str] = {}
    for idioma, texto in pares:
        salida.setdefault(idioma or "xx", texto)
    return salida


def _sin_repetir(valores: list[str]) -> list[str]:
    vistos, salida = set(), []
    for v in valores:
        clave = v.casefold()
        if clave not in vistos:
            vistos.add(clave)
            salida.append(v)
    return salida


def _palabras_clave(pares: list[tuple[str, str]]) -> dict[str, list[str]]:
    """Agrupa las palabras clave por idioma. Algunos OJS las juntan en un solo campo con «;»."""
    salida: dict[str, list[str]] = {}
    for idioma, texto in pares:
        for palabra in re.split(r"\s*;\s*", texto):
            palabra = palabra.strip(" .")
            if palabra:
                salida.setdefault(idioma or "xx", []).append(palabra)
    return {k: _sin_repetir(v) for k, v in salida.items()}


def limpiar_doi(texto: str) -> str:
    """El DOI que hay en un texto, limpio y en minúsculas; vacío si no hay uno utilizable.

    Corrige errores de digitación frecuentes en los portales: «10.17230//ecos.1» (doble barra),
    «10.17230/10.17230/map.1» (prefijo repetido) y restos pegados al final (puntuación, parámetros
    de una URL, una letra fuera del juego de caracteres de los DOI).
    """
    hallado = RE_DOI.search(texto or "")
    if not hallado:
        return ""
    doi = hallado.group(0).lower()
    prefijo, _, sufijo = doi.partition("/")
    sufijo = sufijo.lstrip("/")
    while sufijo.startswith(prefijo + "/"):
        sufijo = sufijo[len(prefijo) + 1:].lstrip("/")
    sufijo = sufijo.rstrip(".,;:")
    while sufijo.endswith(")") and sufijo.count(")") > sufijo.count("("):
        sufijo = sufijo[:-1].rstrip(".,;:")
    # Un sufijo de una sola letra («10.1016/j») es un DOI cortado, no uno real.
    return f"{prefijo}/{sufijo}" if len(sufijo) >= 2 else ""


def _doi(identificadores: list[str]) -> str:
    """DOI del artículo. Solo se busca en dc:identifier: en dc:relation algunos portales ponen las
    referencias bibliográficas, y el DOI de una obra citada no es el del artículo."""
    for t in identificadores:
        doi = limpiar_doi(t)
        if doi:
            return doi
    return ""


def enlace_contexto_ojs(url: str, revista_ruta: str) -> str:
    """Restituye el contexto de revista indicado por el set OAI, sin cambiar el ID."""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", revista_ruta or "") or revista_ruta == "index":
        return url
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return url
    ruta = re.sub(r"(/index\\.php/)index(/(?:[A-Za-z]{2,3}(?:[_-][A-Za-z]{2,4})?/)?article/view/[^/]+)", lambda m: m[1]+revista_ruta+m[2], u.path, count=1)
    return urlunsplit((u.scheme,u.netloc,ruta,u.query,u.fragment))


def _url_articulo(identificadores: list[str]) -> str:
    """Dirección de la página del artículo en su revista (no la del DOI)."""
    enlaces = [i for i in identificadores if i.startswith(("http://", "https://")) and "doi.org/" not in i]
    for enlace in enlaces:
        if "/article/view/" in enlace:
            return enlace
    return enlaces[0] if enlaces else ""


def datos_de_fuente(texto: str) -> dict[str, str]:
    """Volumen, número y páginas a partir de «Revista; Vol. 5 Núm. 2 (2024); 15-30»."""
    partes = [p.strip() for p in (texto or "").split(";")]
    numero_del_fasciculo = partes[1] if len(partes) > 1 else ""
    volumen = RE_VOLUMEN.search(numero_del_fasciculo)
    numero = RE_NUMERO.search(numero_del_fasciculo)
    paginas = ""
    for parte in partes[2:]:
        hallado = RE_PAGINAS.match(parte)
        if hallado:
            paginas = "-".join(g for g in hallado.groups() if g)
            break
    return {"volumen": volumen.group(1) if volumen else "",
            "numero": numero.group(1) if numero else "",
            "paginas": paginas}


def _anio(fecha: str) -> int | None:
    hallado = re.match(r"(\d{4})", fecha or "")
    if not hallado:
        return None
    anio = int(hallado.group(1))
    return anio if 1800 <= anio <= datetime.now().year + 1 else None


class RegistroIncompleto(ValueError):
    """Respuesta OAI insuficiente; no constituye una eliminación."""


def ficha(registro: ET.Element, portal: dict, nombres_conjuntos: dict[str, str]) -> dict:
    """Ficha común a partir de un <record> OAI. `portal` es la entrada de fuentes.toml."""
    cabecera = registro.find(OAI + "header")
    if cabecera is None:
        raise RegistroIncompleto("Registro OAI sin cabecera.")
    identificador = (cabecera.findtext(OAI + "identifier") or "").strip()
    if not identificador:
        raise RegistroIncompleto("Registro OAI sin identificador.")
    actualizado = (cabecera.findtext(OAI + "datestamp") or "").strip()
    conjuntos = [(s.text or "").strip() for s in cabecera.findall(OAI + "setSpec") if s.text]

    # En OJS el conjunto del registro es «revista:SECCION».
    revista_ruta, seccion = "", ""
    for spec in conjuntos:
        if ":" in spec:
            revista_ruta, seccion = spec.split(":", 1)
            break
    if not revista_ruta and conjuntos:
        revista_ruta = conjuntos[0]

    base = {
        "id": identificador,
        "portal": portal["id"],
        "institucion": portal["institucion"],
        "municipio": portal["municipio"],
        "revista_ruta": revista_ruta,
        "actualizado": actualizado,
        "cosechado": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "normalizador": NORMALIZADOR,
    }

    if cabecera.get("status") == "deleted":
        return {**base, "borrado": True}

    dc = registro.find(f"{OAI}metadata/{OAI_DC}dc")
    if dc is None:
        raise RegistroIncompleto("Registro sin metadatos oai_dc.")
    if not _valores(dc, "title"):
        raise RegistroIncompleto("Registro sin título recuperable.")

    identificadores = [t for _, t in _valores(dc, "identifier")]
    relaciones = [t for _, t in _valores(dc, "relation")]
    fuentes = [t for _, t in _valores(dc, "source")]
    derechos = [t for _, t in _valores(dc, "rights")]
    fechas = [t for _, t in _valores(dc, "date")]
    fecha = fechas[0] if fechas else ""

    # El nombre de la revista: primero el que da ListSets; si no, el comienzo de dc:source.
    nombre_revista = nombres_conjuntos.get(revista_ruta, "")
    texto_fuente = next((f for f in fuentes if not RE_ISSN.fullmatch(f)), "")
    if not nombre_revista and texto_fuente:
        nombre_revista = texto_fuente.split(";")[0].strip()
    nombre_seccion = nombres_conjuntos.get(f"{revista_ruta}:{seccion}", seccion) if seccion else ""

    licencia = next((d for d in derechos if "creativecommons.org" in d), derechos[-1] if derechos else "")

    return {
        **base,
        "borrado": False,
        "revista": nombre_revista,
        "seccion": nombre_seccion,
        "titulo": _por_idioma(_valores(dc, "title")),
        "autores": _sin_repetir([t for _, t in _valores(dc, "creator")]),
        "resumen": _por_idioma(_valores(dc, "description")),
        "palabras_clave": _palabras_clave(_valores(dc, "subject")),
        "fecha": fecha,
        "anio": _anio(fecha),
        "tipo": _sin_repetir([t for _, t in _valores(dc, "type")]),
        "idioma": idioma_corto(next((t for _, t in _valores(dc, "language")), "")),
        "doi": _doi(identificadores),
        "url": enlace_contexto_ojs(_url_articulo(identificadores), revista_ruta),
        "archivos": [r for r in relaciones if r.startswith(("http://", "https://")) and "/article/" in r],
        "issn": _sin_repetir([m for f in fuentes for m in RE_ISSN.findall(f)]),
        "fuente": texto_fuente,
        **datos_de_fuente(texto_fuente),
        "licencia": licencia[:300],
    }
