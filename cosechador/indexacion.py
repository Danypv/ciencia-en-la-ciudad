"""Indexación de las revistas en Publindex y en Scopus (según SCImago), para marcar los resultados.

Los datos son listas oficiales guardadas en config/indexacion/ (las prepara
herramientas/preparar_indexacion.py a partir de lo que se descarga de Minciencias y de SCImago):

    indexacion.toml    de dónde sale cada lista y desde cuándo rige
    publindex.csv      revistas clasificadas y reconocidas en una convocatoria de Publindex
    scimago.csv        revistas en el SJR de un año: cuartil y años de cobertura en Scopus

Se cruzan con cada artículo por ISSN. Dos cuidados:

· La categoría de Publindex y el cuartil de SJR describen la revista en la fecha de la lista, no
  cuando se publicó el artículo. Por eso cada etiqueta lleva su fuente y su año.
· Para Scopus sí se sabe más: SCImago da los años de cobertura de cada revista, así que se marca
  si el artículo salió en un año en que su revista estaba en Scopus.
"""

from __future__ import annotations

import csv
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

CATEGORIAS_PUBLINDEX = ("A1", "A2", "B", "C", "Reconocida")
CUARTILES = ("Q1", "Q2", "Q3", "Q4")


def normalizar_issn(texto: str) -> str:
    """«0120-4823», «01204823» y «0120 4823» quedan como «01204823»; vacío si no parece un ISSN."""
    limpio = re.sub(r"[^0-9Xx]", "", texto or "").upper()
    return limpio if len(limpio) == 8 else ""


def cobertura(texto: str) -> list[tuple[int, int]]:
    """«1998, 2001-2025» → [(1998, 1998), (2001, 2025)]. Lo que no se entiende se ignora."""
    rangos = []
    for parte in (texto or "").split(","):
        m = re.fullmatch(r"\s*(\d{4})\s*(?:-\s*(\d{4}))?\s*", parte)
        if m:
            inicio = int(m.group(1))
            rangos.append((inicio, int(m.group(2) or inicio)))
    return rangos


def en_cobertura(anio: int | None, rangos: list[tuple[int, int]]) -> bool | None:
    """¿El año cae en la cobertura? None si no se sabe (sin año o sin cobertura)."""
    if not anio or not rangos:
        return None
    return any(inicio <= anio <= fin for inicio, fin in rangos)


def _anio(texto: str) -> int:
    m = re.search(r"\d{4}", texto or "")
    return int(m.group()) if m else 0


def describir_cobertura(rangos: list[tuple[int, int]]) -> str:
    return ", ".join(str(a) if a == b else f"{a}–{b}" for a, b in rangos)


@dataclass
class Indexacion:
    publindex: dict[str, dict] = field(default_factory=dict)   # ISSN → fila
    scimago: dict[str, dict] = field(default_factory=dict)     # ISSN → fila
    fuente_publindex: str = ""      # p. ej. «Publindex, convocatoria 977 de 2026»
    etiqueta_publindex: str = ""    # p. ej. «2026»
    fuente_scimago: str = ""        # p. ej. «SCImago Journal Rank 2025, con datos de Scopus»
    edicion_scimago: str = ""       # p. ej. «2025»

    def __bool__(self) -> bool:
        return bool(self.publindex or self.scimago)

    def de_ficha(self, ficha: dict) -> dict:
        """Indexación de la revista de un artículo: {"publindex": {...}?, "scopus": {...}?}."""
        issns = [i for i in (normalizar_issn(x) for x in ficha.get("issn", [])) if i]
        salida = {}
        fila = next((self.publindex[i] for i in issns if i in self.publindex), None)
        if fila:
            salida["publindex"] = {"categoria": fila["categoria"], "mecanismo": fila.get("mecanismo", ""),
                                   "fuente": self.fuente_publindex, "etiqueta": self.etiqueta_publindex}
        fila = next((self.scimago[i] for i in issns if i in self.scimago), None)
        if fila:
            rangos = cobertura(fila.get("cobertura", ""))
            al_publicarse = en_cobertura(ficha.get("anio"), rangos)
            # Un artículo posterior al último año de la lista (p. ej. de 2026 con el SJR 2025) no se
            # puede juzgar todavía: la lista aún no llega a ese año.
            if al_publicarse is False and ficha["anio"] > max(fin for _, fin in rangos) \
                    and max(fin for _, fin in rangos) >= _anio(self.edicion_scimago):
                al_publicarse = None
            salida["scopus"] = {
                "cuartil": fila.get("cuartil", ""), "sjr": fila.get("sjr", ""),
                "categorias": fila.get("categorias", ""), "cobertura": describir_cobertura(rangos),
                "desde": rangos[0][0] if rangos else None,
                "al_publicarse": al_publicarse,
                "fuente": self.fuente_scimago, "edicion": self.edicion_scimago,
            }
        return salida


def filtros(datos: dict) -> list[str]:
    """Valores del filtro «Indexación» de un artículo (un artículo puede tener varios)."""
    valores = []
    scopus, publindex = datos.get("scopus"), datos.get("publindex")
    if scopus:
        valores.append("Scopus (hoy)")
        if scopus.get("cuartil") in CUARTILES:
            valores.append(f"Scopus {scopus['cuartil']}")
        if scopus.get("al_publicarse"):
            valores.append("Scopus cuando se publicó")
    if publindex:
        valores += ["Publindex (hoy)", f"Publindex {publindex['categoria']}"]
    if not valores:
        valores.append("Sin Publindex ni Scopus")
    return valores


def _filas(ruta: Path) -> list[dict]:
    with ruta.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def cargar(carpeta: Path | str) -> Indexacion:
    """Lee config/indexacion/. Si la carpeta o un archivo no existen, esa parte queda vacía."""
    carpeta = Path(carpeta)
    ix = Indexacion()
    ajustes = {}
    if (carpeta / "indexacion.toml").exists():
        ajustes = tomllib.loads((carpeta / "indexacion.toml").read_text(encoding="utf-8"))

    p = ajustes.get("publindex", {})
    ruta = carpeta / p.get("archivo", "publindex.csv")
    if ruta.exists():
        ix.fuente_publindex = p.get("fuente", "Publindex")
        ix.etiqueta_publindex = str(p.get("etiqueta", ""))
        for fila in _filas(ruta):
            if fila.get("categoria") not in CATEGORIAS_PUBLINDEX:
                continue
            for columna in ("issn_impreso", "issn_electronico", "issn_l"):
                if (issn := normalizar_issn(fila.get(columna, ""))):
                    ix.publindex.setdefault(issn, fila)

    s = ajustes.get("scimago", {})
    ruta = carpeta / s.get("archivo", "scimago.csv")
    if ruta.exists():
        ix.fuente_scimago = s.get("fuente", "SCImago Journal Rank")
        ix.edicion_scimago = str(s.get("edicion", ""))
        for fila in _filas(ruta):
            for issn in (normalizar_issn(x) for x in fila.get("issn", "").split(";")):
                if issn:
                    ix.scimago.setdefault(issn, fila)
    return ix
