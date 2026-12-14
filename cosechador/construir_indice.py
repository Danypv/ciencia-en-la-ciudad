"""
Construye lo que necesita la página de búsqueda a partir de los registros cosechados.

    sitio/pagefind/              índice de búsqueda estático: el navegador descarga solo
                                 los pedazos que necesita, así que sirve en GitHub Pages
    sitio/datos/resumen.json     cifras generales (publicaciones, revistas, fecha)
    sitio/datos/revistas.json    revistas incluidas, con su institución y su número de registros
    sitio/datos/tendencias.json  conteos por año, institución, revista, palabras clave y,
                                 si se consultó OpenAlex, por área y procedencia de los autores

Si existe datos/openalex/ (python -m cosechador.openalex), cada artículo con DOI se completa con
su área, sus citas, la procedencia de sus autores y el aviso de retractación. Sin esa carpeta,
el índice se construye igual, solo con lo que publican las revistas.

Uso:  python -m cosechador.construir_indice
"""

from __future__ import annotations

import argparse
import asyncio
import gzip
import hashlib
import json
import re
import shutil
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from . import configuracion
from . import editorial
from . import sobre
from .almacen import Almacen
from . import indexacion as indexacion_revistas
from . import subareas as subareas_mod
from .openalex import CacheOpenAlex, datos_para_ficha

MAX_RESUMEN = 4000  # caracteres del resumen que van al índice
MAX_PALABRAS_POR_ANIO = 25

# Páginas de un número que no son textos para leer ni citar. Quedan fuera del índice cuando el título
# completo es uno de estos (sin tildes ni mayúsculas). Editoriales, presentaciones y reseñas sí entran.
MATERIAL_PRELIMINAR = {
    "creditos", "creditos del numero", "pagina legal", "paginas legales", "preliminares", "paginas preliminares",
    "tabla de contenido", "tabla de contenidos", "contenido", "indice", "indice general", "numero completo",
    "revista completa", "edicion completa", "portada", "contraportada", "portada y contraportada", "caratula",
    "comite editorial", "comite cientifico", "directorio", "como publicar", "normas para autores",
    "normas para la presentacion de articulos", "instrucciones para autores", "instrucciones para los autores",
    "pautas para autores", "evaluadores", "pares evaluadores", "autores", "colaboradores",
    "front matter", "table of contents", "full issue", "credits", "editorial board", "preliminary",
    "instructions for authors", "guidelines for authors", "about the electronic journal",
}
# Secciones que solo contienen ese material (p. ej. «Revista completa» o «Evaluadores» en algunos OJS).
SECCIONES_PRELIMINARES = {
    "revista completa", "numero completo", "edicion completa", "creditos", "evaluadores", "pares evaluadores",
    "preliminares", "paginas preliminares", "front matter", "full issue", "portada", "tabla de contenido", "indice",
}


def _clave_titulo(texto: str) -> str:
    """Título sin tildes, mayúsculas ni signos, para detectar duplicados sin DOI."""
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


def titulo_principal(ficha: dict) -> str:
    t = ficha.get("titulo", {})
    return t.get("es") or t.get("xx") or next(iter(t.values()), "") or "(sin título)"


def es_preliminar(ficha: dict) -> bool:
    return (_clave_titulo(titulo_principal(ficha)) in MATERIAL_PRELIMINAR
            or _clave_titulo(ficha.get("seccion", "")) in SECCIONES_PRELIMINARES)


def publicables(fichas: list[dict], cuenta: Counter | None = None) -> list[dict]:
    """Quita borrados, material preliminar y duplicados.

    Duplicado es el mismo DOI, o el mismo texto registrado dos veces: misma revista, mismo título,
    mismo primer autor y misma fecha, volumen y número. Así, el «Editorial» de cada número cuenta
    como un texto distinto, y dos artículos de títulos iguales en números distintos también.
    `cuenta`, si se da, suma cuántos se quitaron por cada motivo.
    """
    cuenta = cuenta if cuenta is not None else Counter()
    vistos_doi, vistas, salida = set(), set(), []
    for f in sorted(fichas, key=lambda x: (x.get("portal", ""), x.get("id", ""))):
        if f.get("borrado"):
            continue
        if es_preliminar(f):
            cuenta["preliminares"] += 1
            continue
        doi = (f.get("doi") or "").lower()
        autores = f.get("autores") or [""]
        clave = (f.get("revista", "").lower(), _clave_titulo(titulo_principal(f)), _clave_titulo(autores[0]),
                 f.get("fecha", ""), f.get("volumen", ""), f.get("numero", ""))
        if (doi and doi in vistos_doi) or clave in vistas:
            cuenta["duplicados"] += 1
            continue
        if doi:
            vistos_doi.add(doi)
        vistas.add(clave)
        salida.append(f)
    return salida


def clave_de_fecha(ficha: dict) -> int | None:
    """AAAAMMDD a partir de la fecha de publicación, para ordenar por fecha; None si no hay año."""
    if not ficha.get("anio"):
        return None
    m = re.match(r"(\d{4})-?(\d{2})?-?(\d{2})?", ficha.get("fecha", ""))
    if m and int(m.group(1)) == ficha["anio"]:
        return int(m.group(1)) * 10000 + int(m.group(2) or 0) * 100 + int(m.group(3) or 0)
    return ficha["anio"] * 10000


def titulo_para_citar(ficha: dict) -> str:
    """En una referencia el título va en el idioma en que se publicó el artículo."""
    t = ficha.get("titulo", {})
    return t.get(ficha.get("idioma", "")) or titulo_principal(ficha)


def enlace(ficha: dict) -> str:
    if ficha.get("url"):
        from cosechador.normalizar import enlace_contexto_ojs
        return enlace_contexto_ojs(ficha["url"], ficha.get("revista_ruta", ""))
    if ficha.get("doi"):
        return f"https://doi.org/{ficha['doi']}"
    return ""


def texto_buscable(ficha: dict) -> str:
    """Todo lo que la búsqueda debe encontrar: títulos y resúmenes en todos los idiomas,
    autores, palabras clave y revista."""
    partes = [*ficha.get("titulo", {}).values(), *ficha.get("resumen", {}).values()]
    partes += [", ".join(p) for p in ficha.get("palabras_clave", {}).values()]
    partes += [", ".join(ficha.get("autores", [])), ficha.get("revista", ""), ficha.get("institucion", "")]
    return "\n".join(p for p in partes if p)


def resumen_principal(ficha: dict) -> str:
    """Resumen en español si lo hay; si no, el primero disponible. Va a las exportaciones."""
    r = ficha.get("resumen", {})
    return (r.get("es") or r.get("xx") or next(iter(r.values()), ""))[:MAX_RESUMEN]


def clave_ficha(f: dict) -> str:
    """Identificador único de un registro en todo el corpus: portal + identificador OAI.

    El identificador OAI solo es único dentro de un portal. Dos portales instalados con la misma
    configuración por defecto repiten identificadores (pasa entre la UCO y UNAULA, con 319
    registros): sin el portal, los datos de OpenAlex o la indexación de uno irían a parar al otro.
    """
    return f"{f.get('portal', '')}/{f.get('id', '')}"


def datos_openalex(carpeta_datos: Path, fichas: list[dict], motivos: Counter | None = None) -> dict[str, dict]:
    """Datos de OpenAlex por clave de ficha (ver clave_ficha). Vacío si nunca se ha consultado OpenAlex.
    En `motivos` suma las obras que OpenAlex tiene con el DOI del artículo pero que no son ese artículo."""
    if not (Path(carpeta_datos) / "openalex").exists():
        return {}
    cache = CacheOpenAlex(carpeta_datos)
    return {clave_ficha(f): d for f in fichas if (d := datos_para_ficha(f, cache, motivos))}


COBERTURA_SI, COBERTURA_NO = "Con datos de OpenAlex", "Sin datos de OpenAlex"


def _sin_pausa_en_pagefind() -> None:
    """Quita la pausa de 0,1 s que el cliente de Python de Pagefind 1.x hace antes de leer cada respuesta.

    Con esa pausa, añadir cada registro cuesta al menos 0,1 s: casi dos horas para 67 000. Leer la
    respuesta ya espera por sí solo a que llegue, así que la pausa sobra; sin ella el índice completo
    tarda minutos. Solo cambia `asyncio.sleep` dentro del módulo del servicio de Pagefind. Si una
    versión futura del paquete ya no tiene esa forma, no se toca nada y todo funciona igual, más lento.
    """
    import types

    try:
        import pagefind.service as servicio
    except ImportError:
        return
    original = getattr(servicio, "asyncio", None)
    if original is not asyncio:  # ya ajustado, o el módulo cambió
        return
    sin_pausa = types.SimpleNamespace(**{k: getattr(asyncio, k) for k in dir(asyncio) if not k.startswith("__")})
    sin_pausa.sleep = lambda *_args, **_kwargs: asyncio.sleep(0)
    servicio.asyncio = sin_pausa


# Si el programa de Pagefind se cae (por ejemplo, por falta de memoria: con 67 000 registros usa
# unos 5,5 GB al escribir), su cliente de Python espera la respuesta para siempre. Con estos
# límites, la construcción falla con un mensaje claro en lugar de quedarse colgada.
ESPERA_POR_REGISTRO = 300      # segundos; lo normal es una fracción de segundo
ESPERA_ESCRITURA = 60 * 60     # segundos; lo normal son pocos minutos


async def _a_tiempo(tarea, segundos: float, caida: list):
    try:
        return await asyncio.wait_for(tarea, segundos)
    except asyncio.TimeoutError:
        caida.append(RuntimeError(
            f"Pagefind no respondió en {segundos:.0f} s. Lo más probable es que se haya quedado sin memoria: "
            "el índice completo necesita unos 6 GB libres."))
        raise caida[-1] from None


async def escribir_indice(fichas: list[dict], salida: Path, openalex: dict[str, dict] | None = None,
                          claves_orden: dict | None = None, indexaciones: dict[str, dict] | None = None,
                          areas: dict[str, subareas_mod.Clasificacion] | None = None) -> None:
    """Escribe el índice de Pagefind. Si se da `claves_orden`, guarda en él, por dirección de registro,
    la fecha (AAAAMMDD) y las citas, que luego van a facetas.json."""
    from pagefind.index import IndexConfig, PagefindIndex  # se importa aquí: solo esta parte lo necesita

    _sin_pausa_en_pagefind()

    if salida.exists():
        shutil.rmtree(salida)
    if not fichas:
        salida.mkdir(parents=True, exist_ok=True)
        (salida / 'pagefind.js').write_text('export async function options(){}; export async function filters(){return {}}; export async function search(){return {results:[],unfilteredResultCount:0}}; export const debouncedSearch=search;')
        return
    config = IndexConfig(output_path=str(salida))
    caida: list[RuntimeError] = []
    try:
        async with PagefindIndex(config=config) as indice:
            openalex = openalex or {}
            for f in fichas:
                anio = str(f["anio"]) if f.get("anio") else ""
                oa = openalex.get(clave_ficha(f), {})
                ix = (indexaciones or {}).get(clave_ficha(f), {})
                # Área y subárea: de OpenAlex o, sin datos de OpenAlex, de la revista (ver subareas.py).
                clas = (areas or {}).get(clave_ficha(f)) or subareas_mod.Clasificacion(
                    oa.get("area", ""), "", subareas_mod.ORIGEN_OPENALEX if oa.get("area") else "")
                publindex, scopus = ix.get("publindex") or {}, ix.get("scopus") or {}
                titulo, resumen = titulo_principal(f), resumen_principal(f)
                titulo_en = f.get("titulo", {}).get("en", "")
                resumen_en = f.get("resumen", {}).get("en", "")[:MAX_RESUMEN]
                meta = {
                    "title": titulo,
                    "conexion_id": __import__("hashlib").sha256(clave_ficha(f).encode("utf-8")).hexdigest(),
                    # Para la opción de ver títulos y resúmenes en inglés (solo si difieren de los principales).
                    "titulo_en": titulo_en if titulo_en != titulo else "",
                    "resumen_en": resumen_en if resumen_en != resumen else "",
                    "titulo_cita": titulo_para_citar(f),
                    "enlace": enlace(f),
                    "autores": "; ".join(f.get("autores", [])),
                    "resumen": resumen,
                    "revista": f.get("revista", ""),
                    "institucion": f.get("institucion", ""),
                    "anio": anio,
                    "fecha": f.get("fecha", ""),
                    "volumen": f.get("volumen", ""),
                    "numero": f.get("numero", ""),
                    "paginas": f.get("paginas", ""),
                    "issn": "; ".join(f.get("issn", [])),
                    "doi": f.get("doi", ""),
                    "doi_fuente": f.get("doi_fuente", "OAI" if f.get("doi") else ""),
                    "doi_consulta": f.get("doi_consulta", ""),
                    "fuente": f.get("fuente", ""),
                    "idioma": f.get("idioma", ""),
                    "licencia": f.get("licencia", ""),
                    "palabras": "; ".join(next(iter(f.get("palabras_clave", {}).values()), [])),
                    # De OpenAlex (vacíos si el artículo no tiene DOI o no está en OpenAlex)
                    "area": clas.area,
                    "subarea": clas.subarea,
                    "area_origen": clas.origen if clas.origen == subareas_mod.ORIGEN_REVISTA else "",
                    "tema": oa.get("tema", ""),
                    "citas": str(oa["citas"]) if oa else "",
                    "retractado": "sí" if oa.get("retractado") else "",
                    "procedencia": "; ".join(oa.get("procedencia", [])),
                    "orcid": "; ".join(oa.get("orcids", [])),
                    "openalex": oa.get("openalex_id", ""),
                    "openalex_fecha": oa.get("consultado", ""),
                    # Indexación de la revista según las listas de config/indexacion (vacíos si no está en ellas).
                    "publindex": publindex.get("categoria", ""),
                    "publindex_anio": publindex.get("etiqueta", ""),
                    "publindex_fuente": publindex.get("fuente", ""),
                    "scopus": (scopus.get("cuartil") or "sí") if scopus else "",
                    "scopus_edicion": scopus.get("edicion", ""),
                    "scopus_fuente": scopus.get("fuente", ""),
                    "scopus_cobertura": scopus.get("cobertura", ""),
                    "scopus_desde": str(scopus.get("desde") or ""),
                    "scopus_al_publicarse": {True: "sí", False: "no"}.get(scopus.get("al_publicarse"), ""),
                }
                filtros = {
                    "institucion": [f.get("institucion", "")],
                    "revista": [f.get("revista", "")],
                    "municipio": [f.get("municipio", "")],
                    "anio": [anio] if anio else [],
                    "idioma": [f["idioma"]] if f.get("idioma") else [],
                    "area": [clas.area] if clas.area else [],
                    "subarea": [clas.subarea] if clas.subarea else [],
                    "procedencia": oa.get("procedencia", []),
                    "cobertura": [COBERTURA_SI if oa else COBERTURA_NO],
                    # Solo si hay listas de indexación: sin ellas, «Sin Publindex ni Scopus» no diría nada.
                    "indexacion": indexacion_revistas.filtros(ix) if indexaciones else [],
                }
                # Pagefind deja fuera de un orden los registros sin ese dato. Por eso todos llevan valor:
                # los que no tienen fecha van al final de «más recientes» y de «más antiguas», y los que no
                # tienen datos de OpenAlex, con -1, al final de «más citadas».
                fecha = clave_de_fecha(f)
                orden = {
                    "reciente": str(fecha) if fecha else "0",
                    "antigua": str(fecha) if fecha else "99999999",
                    "citas": str(oa["citas"]) if oa else "-1",
                }
                # Pagefind pide una dirección por registro; la del artículo va en meta «enlace».
                direccion = f"/registro/{f['portal']}/{hashlib.sha1(f['id'].encode()).hexdigest()[:16]}"
                if claves_orden is not None:
                    claves_orden[direccion] = (fecha or 0, oa["citas"] if oa else -1)
                await _a_tiempo(indice.add_custom_record(
                    url=direccion,
                    content=texto_buscable(f),
                    # Todo se indexa como español: Pagefind separa los índices por idioma y,
                    # si no, un artículo en inglés no aparecería en una página en español.
                    language="es",
                    meta={k: v for k, v in meta.items() if v},
                    filters={k: [x for x in v if x] for k, v in filtros.items() if any(v)},
                    sort=orden,
                ), ESPERA_POR_REGISTRO, caida)
            await _a_tiempo(indice.write_files(output_path=str(salida)), ESPERA_ESCRITURA, caida)
    except BaseException:
        # Al cerrarse, el cliente de Pagefind lanza otros errores que taparían el motivo real.
        if caida:
            raise caida[0] from None
        raise


FACETAS = ("anio", "institucion", "revista", "area", "subarea", "procedencia", "cobertura", "indexacion")
FACETAS_MULTIPLES = ("procedencia", "indexacion")  # un registro puede tener varios valores


def facetas(carpeta_pagefind: Path, claves_orden: dict[str, tuple[int, int]]) -> dict:
    """Datos de cada registro del índice para filtrar, ordenar y contar en el navegador (sitio/booleana.js).

    Pagefind sabe filtrar y contar, pero con el índice completo es lento: si se cargan sus filtros,
    cada búsqueda tarda de 5 a 20 segundos en contar todos los valores. Por eso la página solo le
    pide a Pagefind las palabras y hace lo demás con esta tabla: año, institución, revista, área,
    procedencia, indexación y claves de orden de cada registro, sin descargar su ficha. Se leen de
    los fragmentos que escribió Pagefind, cuyo nombre es el id que devuelve la búsqueda.
    Columnas: ids, fecha, citas y un índice por faceta (-1 si no hay dato; procedencia e indexación son listas).
    """
    valores: dict[str, dict[str, int]] = {c: {} for c in FACETAS}
    columnas: dict[str, list] = {"ids": [], "fecha": [], "citas": [], **{c: [] for c in FACETAS}}
    for ruta in sorted(Path(carpeta_pagefind, "fragment").glob("*.pf_fragment")):
        crudo = gzip.decompress(ruta.read_bytes())
        datos = json.loads(crudo.removeprefix(b"pagefind_dcd"))
        fecha, citas = claves_orden.get(datos.get("url", ""), (0, -1))
        columnas["ids"].append(ruta.name.removesuffix(".pf_fragment"))
        columnas["fecha"].append(fecha)
        columnas["citas"].append(citas)
        filtros = datos.get("filters", {})
        for campo in FACETAS:
            indices = [valores[campo].setdefault(v, len(valores[campo])) for v in filtros.get(campo, [])]
            columnas[campo].append(indices if campo in FACETAS_MULTIPLES else (indices[0] if indices else -1))
    return {"version": 1, **columnas, "valores": {c: list(v) for c, v in valores.items()}}


def tendencias(fichas: list[dict], openalex: dict[str, dict] | None = None,
               areas: dict[str, subareas_mod.Clasificacion] | None = None) -> dict:
    openalex = openalex or {}
    subareas_por_anio = defaultdict(lambda: defaultdict(Counter))
    origen_subarea = Counter()
    por_anio = Counter()
    por_institucion = defaultdict(Counter)
    por_revista = Counter()
    palabras_por_anio = defaultdict(Counter)
    idiomas = Counter()
    por_area = Counter()
    por_area_y_anio = defaultdict(Counter)
    procedencia = Counter()
    solo_locales = retractados = 0
    for f in fichas:
        anio = f.get("anio")
        oa = openalex.get(clave_ficha(f), {})
        clas = (areas or {}).get(clave_ficha(f))
        if clas and clas.subarea:
            origen_subarea[clas.origen] += 1
            subareas_por_anio[clas.area][clas.subarea][anio or "sin año"] += 1
        por_revista[f.get("revista", "")] += 1
        idiomas[f.get("idioma") or "sin dato"] += 1
        if oa:
            if oa.get("area"):
                por_area[oa["area"]] += 1
                if anio:
                    por_area_y_anio[oa["area"]][anio] += 1
            procedencia.update(oa.get("procedencia", []))
            solo_locales += oa.get("procedencia") == ["Medellín y alrededores"]
            retractados += bool(oa.get("retractado"))
        if not anio:
            continue
        por_anio[anio] += 1
        por_institucion[f.get("institucion", "")][anio] += 1
        for lista in f.get("palabras_clave", {}).values():
            for palabra in lista:
                palabras_por_anio[anio][palabra.lower()] += 1
    salida = {
        "nota": "Conteos de lo publicado en las revistas incluidas, según los metadatos que cada revista declara. "
                "Las palabras clave no están normalizadas entre revistas.",
        "por_anio": dict(sorted(por_anio.items())),
        "por_institucion_y_anio": {i: dict(sorted(c.items())) for i, c in sorted(por_institucion.items())},
        "por_revista": dict(por_revista.most_common()),
        "idiomas": dict(idiomas.most_common()),
        "palabras_clave_por_anio": {a: c.most_common(MAX_PALABRAS_POR_ANIO)
                                     for a, c in sorted(palabras_por_anio.items())},
    }
    if subareas_por_anio:
        salida["subareas"] = {
            "nota": "Subáreas de un área (config/subareas.toml): según el subcampo y el tema de OpenAlex y, para "
                    "los artículos sin datos de OpenAlex, según la revista cuando es de un solo tema.",
            "segun_openalex": origen_subarea[subareas_mod.ORIGEN_OPENALEX],
            "segun_la_revista": origen_subarea[subareas_mod.ORIGEN_REVISTA],
            "por_subarea_y_anio": {a: {s: dict(sorted(c.items(), key=lambda x: str(x[0]))) for s, c in sorted(d.items())}
                                   for a, d in sorted(subareas_por_anio.items())},
        }
    if openalex:
        salida["openalex"] = {
            "nota": "Solo cuenta los artículos con DOI que están en OpenAlex. El área es la del tema principal que "
                    "OpenAlex asigna con un clasificador automático; la procedencia sale de las afiliaciones de los "
                    "autores. Un artículo con autores de varias procedencias cuenta en cada una.",
            "articulos": len(openalex),
            "por_area": dict(por_area.most_common()),
            "por_area_y_anio": {a: dict(sorted(c.items())) for a, c in sorted(por_area_y_anio.items())},
            "procedencia_de_autores": dict(procedencia.most_common()),
            "solo_autores_de_medellin_y_alrededores": solo_locales,
            "retractados": retractados,
        }
    return salida


def revistas_sin_publicaciones(estado: dict, cosechadas: list[dict], fichas: list[dict]) -> dict[str, list[str]]:
    """Revistas que no aportan nada al índice, como «portal/ruta (nombre)».

    sin_registros: se pidieron al portal (están en estado.json) pero no entregaron ningún artículo.
    fuera_del_indice: tienen registros, pero todos son material preliminar o duplicados.
    """
    clave = lambda f: f"{f.get('portal', '')}/{f.get('revista_ruta', '')}"
    nombres = {clave(f): f.get("revista", "") for f in cosechadas if f.get("revista")}
    nombres |= {f"{p}/{ruta}": datos.get("nombre", "") for p, e in estado.items() if isinstance(e, dict)
                for ruta, datos in (e.get("revistas") or {}).items() if isinstance(datos, dict) and datos.get("nombre")}
    con_registros = {clave(f) for f in cosechadas if not f.get("borrado")}
    en_indice = {clave(f) for f in fichas}
    pedidas = {f"{p}/{ruta}" for p, e in estado.items() if isinstance(e, dict)
               for ruta in (e.get("revistas") or {}) if ruta}
    describir = lambda claves: [f"{c} ({nombres[c]})" if nombres.get(c) else c for c in sorted(claves)]
    return {"sin_registros": describir(pedidas - con_registros),
            "fuera_del_indice": describir(con_registros - en_indice)}


def construir(carpeta_datos: Path, carpeta_sitio: Path, proyecto: dict | None = None,
              carpeta_indexacion: Path | None = None, ruta_subareas: Path | None = None, portales: list | None = None, reglas_editoriales: dict | None = None) -> dict:
    descartes, motivos_openalex = Counter(), Counter()
    almacen = Almacen(carpeta_datos)
    cosechadas = almacen.todos()
    reglas_editoriales = reglas_editoriales or {}
    seleccionadas = editorial.seleccionar(cosechadas, portales, reglas_editoriales) if portales is not None else cosechadas
    fichas = publicables(seleccionadas, descartes)
    sobre.render(carpeta_sitio)
    editorial.actualizar_textos(carpeta_sitio, reglas_editoriales)
    vacias = revistas_sin_publicaciones({} if portales is not None else almacen.estado(), seleccionadas, fichas)
    openalex = datos_openalex(carpeta_datos, fichas, motivos_openalex)
    listas = indexacion_revistas.cargar(carpeta_indexacion or configuracion.RAIZ / "config" / "indexacion")
    indexaciones = {clave_ficha(f): listas.de_ficha(f) for f in fichas} if listas else {}
    reglas = subareas_mod.cargar(ruta_subareas or configuracion.RAIZ / "config" / "subareas.toml")
    areas = {clave_ficha(f): reglas.clasificar(openalex.get(clave_ficha(f), {}), f.get("revista", "")) for f in fichas}
    datos = carpeta_sitio / "datos"
    datos.mkdir(parents=True, exist_ok=True)

    claves_orden: dict[str, tuple[int, int]] = {}
    asyncio.run(escribir_indice(fichas, carpeta_sitio / "pagefind", openalex, claves_orden, indexaciones, areas))
    (datos / "facetas.json").write_text(
        json.dumps(facetas(carpeta_sitio / "pagefind", claves_orden), ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")

    revistas = defaultdict(lambda: {"institucion": "", "municipio": "", "registros": 0, "con_doi": 0,
                                    "en_openalex": 0, "desde": None, "hasta": None,
                                    "publindex": "", "scopus": "", "scopus_cobertura": ""})
    for f in fichas:
        r = revistas[f.get("revista", "")]
        r.update(institucion=f.get("institucion", ""), municipio=f.get("municipio", ""))
        ix = indexaciones.get(clave_ficha(f), {})
        if ix.get("publindex"):
            r["publindex"] = ix["publindex"]["categoria"]
        if ix.get("scopus"):
            r.update(scopus=ix["scopus"]["cuartil"] or "sí", scopus_cobertura=ix["scopus"]["cobertura"])
        r["registros"] += 1
        r["con_doi"] += bool(f.get("doi"))
        r["en_openalex"] += clave_ficha(f) in openalex
        if f.get("anio"):
            r["desde"] = min(r["desde"] or f["anio"], f["anio"])
            r["hasta"] = max(r["hasta"] or f["anio"], f["anio"])
    lista_revistas = [{"revista": k, **v} for k, v in sorted(revistas.items())]

    datos_proyecto = (proyecto or {}).get("proyecto", {})
    resumen = {
        # Para «Cómo citar este buscador» y para el registro de cada búsqueda.
        "nombre": datos_proyecto.get("nombre", "La ciencia en la ciudad"),
        "responsable": datos_proyecto.get("responsable", ""),
        "sitio": datos_proyecto.get("sitio", ""),
        # Para «Pedir una inclusión o una corrección» en la página de método.
        "contacto": datos_proyecto.get("contacto", "") if "@" in datos_proyecto.get("contacto", "")
                    and "ejemplo" not in datos_proyecto.get("contacto", "") else "",
        "version": datos_proyecto.get("version", ""),
        "publicaciones": len(fichas),
        "revistas": len(lista_revistas),
        "instituciones": len({f.get("institucion") for f in fichas}),
        "actualizado": configuracion.ahora().strftime("%Y-%m-%d"),
        "con_doi": sum(bool(f.get("doi")) for f in fichas),
        "doi_editorial": sum(f.get("doi_fuente") == "editorial" for f in fichas),
        "doi_crossref": sum(f.get("doi_fuente") == "crossref" for f in fichas),
        "en_openalex": len(openalex),
        # Áreas y subáreas (config/subareas.toml): cuántos artículos la toman de su revista por no
        # tener datos de OpenAlex, y el orden en que la página ofrece las subáreas de cada área.
        "con_area_segun_la_revista": sum(c.origen == subareas_mod.ORIGEN_REVISTA for c in areas.values()),
        "subareas": {area: reglas.orden(area) for area in reglas.areas},
        "openalex_consultado": max((d.get("consultado", "") for d in openalex.values()), default=""),
        # Para el informe: lo que se quitó y por qué.
        "fuera_por_duplicado": descartes["duplicados"],
        "fuera_por_material_preliminar": descartes["preliminares"],
        "doi_que_en_openalex_son_otra_obra": motivos_openalex["no coincide"],
        "doi_sin_registro_en_openalex": motivos_openalex["sin registro"],
        "doi_sin_consultar_en_openalex": motivos_openalex["sin consultar"],
        "revistas_sin_registros": vacias["sin_registros"],
        "revistas_fuera_del_indice": vacias["fuera_del_indice"],
        # Listas de indexación con que se marcaron las revistas (vacío si no hay).
        "indexacion": {"publindex": listas.fuente_publindex, "publindex_anio": listas.etiqueta_publindex,
                       "scopus": listas.fuente_scimago, "scopus_edicion": listas.edicion_scimago} if listas else {},
        "revistas_en_publindex": sum(bool(r["publindex"]) for r in lista_revistas),
        "revistas_en_scopus": sum(bool(r["scopus"]) for r in lista_revistas),
    }
    escribir = lambda nombre, contenido: (datos / nombre).write_text(
        json.dumps(contenido, ensure_ascii=False, indent=1), encoding="utf-8")
    from observatorio.versionado import versionar, huella
    version = versionar(fichas, openalex, portales or [], reglas_editoriales)
    version["facetas_sha256"] = hashlib.sha256((datos / "facetas.json").read_bytes()).hexdigest()
    version["indice_sha256"] = huella([
        (str(p.relative_to(carpeta_sitio / "pagefind")), hashlib.sha256(p.read_bytes()).hexdigest())
        for p in sorted((carpeta_sitio / "pagefind").rglob("*")) if p.is_file()
    ])
    resumen["version_documental"] = version
    from observatorio.indicadores import construir_indicadores
    indicadores = construir_indicadores(fichas)
    from observatorio.campos import construir_campos
    indicadores["campos"] = construir_campos(fichas, areas)
    indicadores["version_documental"] = version
    escribir("observatorio.json", indicadores)
    from observatorio.conceptos import construir_conceptos
    conceptos = construir_conceptos(fichas)
    conceptos["version_documental"] = version
    escribir("conceptos.json", conceptos)
    escribir("resumen.json", resumen)
    escribir("revistas.json", lista_revistas)
    escribir("tendencias.json", tendencias(fichas, openalex, areas))
    from observatorio.validar import validar
    escribir("estado-observatorio.json", validar(datos))
    # Activación explícita mientras se valida el coste del cálculo completo.
    import os
    if os.environ.get("DEMAS_CONEXIONES_COMPLETAS") == "1":
        from observatorio.conexiones_compactas import generar_compacto
        from observatorio.validar_conexiones import validar as validar_redes
        destino = datos / "conexiones"
        temporal = datos / "conexiones-temporal"
        shutil.rmtree(destino, ignore_errors=True)
        shutil.rmtree(temporal, ignore_errors=True)
        try:
            generar_compacto(fichas, temporal, version["version_sha256"], limite_documentos=None, disperso=True)
            validar_redes(temporal)
            temporal.rename(destino)
        except Exception as exc:
            shutil.rmtree(temporal, ignore_errors=True)
            print(f"Conexiones no disponibles para esta versión: {exc}")
    else:
        shutil.rmtree(datos / "conexiones", ignore_errors=True)
    return resumen


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Construye el índice de búsqueda y las tendencias.")
    p.add_argument("--proyecto", type=Path, help="ruta de proyecto.toml")
    args = p.parse_args(argv)
    proyecto, portales = configuracion.leer(args.proyecto)
    raiz = configuracion.RAIZ
    datos = Path(proyecto.get("cosecha", {}).get("carpeta_datos", "datos"))
    sitio = Path(proyecto.get("sitio", {}).get("carpeta", "sitio"))
    datos = datos if datos.is_absolute() else raiz / datos
    sitio = sitio if sitio.is_absolute() else raiz / sitio
    resumen = construir(datos, sitio, proyecto, portales=portales, reglas_editoriales=editorial.cargar(args.proyecto))
    print(f"Índice listo: {resumen['publicaciones']} publicaciones de {resumen['revistas']} revistas "
          f"en {sitio / 'pagefind'}")
    if resumen["en_openalex"]:
        print(f"Con datos de OpenAlex: {resumen['en_openalex']} de {resumen['con_doi']} artículos con DOI.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
