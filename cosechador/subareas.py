"""Subáreas dentro de un área (por ahora, Artes y humanidades → Filosofía, Teología, Historia…).

El área viene de OpenAlex, y solo la tienen los artículos con DOI que OpenAlex conoce. La subárea
sale del subcampo y del tema de OpenAlex, según config/subareas.toml. Para los artículos sin datos
de OpenAlex (toda la UdeA, por ejemplo, que no publica DOI), el área y la subárea se toman de la
revista, si la revista es de un solo tema y está en la tabla. Cada clasificación dice de dónde
salió: «openalex» o «revista».
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ORIGEN_OPENALEX = "openalex"
ORIGEN_REVISTA = "revista"


@dataclass
class Clasificacion:
    area: str = ""
    subarea: str = ""
    origen: str = ""  # «openalex», «revista» o vacío


@dataclass
class Subareas:
    areas: dict[str, dict] = field(default_factory=dict)

    def orden(self, area: str) -> list[str]:
        return list(self.areas.get(area, {}).get("orden", []))

    def clasificar(self, oa: dict, revista: str) -> Clasificacion:
        """oa: lo que datos_para_ficha() da para el artículo (vacío si no tiene datos de OpenAlex)."""
        area = oa.get("area", "")
        if area:
            reglas = self.areas.get(area)
            if not reglas:
                return Clasificacion(area, "", ORIGEN_OPENALEX)
            subarea = (reglas.get("temas", {}).get(oa.get("tema", ""))
                       or reglas.get("subcampos", {}).get(oa.get("subarea", ""))
                       or reglas.get("otras", ""))
            return Clasificacion(area, subarea, ORIGEN_OPENALEX)
        for nombre_area, reglas in self.areas.items():
            subarea = reglas.get("revistas", {}).get(revista)
            if subarea:
                return Clasificacion(nombre_area, subarea, ORIGEN_REVISTA)
        return Clasificacion()


def cargar(ruta: Path | str) -> Subareas:
    ruta = Path(ruta)
    if not ruta.exists():
        return Subareas()
    return Subareas(tomllib.loads(ruta.read_text(encoding="utf-8")))
