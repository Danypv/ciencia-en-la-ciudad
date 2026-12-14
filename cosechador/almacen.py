"""
Guarda lo cosechado en disco, un archivo por portal, para poder cosechar solo lo nuevo.

    datos/registros/<portal>.jsonl.gz   una ficha JSON por línea, comprimido
    datos/estado.json                   fecha de la última cosecha completa de cada revista
    datos/informe.md                    resumen legible de la última ejecución
    datos/diagnostico/                  lo que respondió un portal cuando no fue OAI legible

Un archivo por portal mantiene cada uno pequeño (GitHub no acepta archivos de más de 100 MB)
y permite rehacer un portal sin tocar los demás.
"""

from __future__ import annotations

import gzip
import json
import os
from pathlib import Path


class Almacen:
    def __init__(self, carpeta: Path):
        self.carpeta = Path(carpeta)
        (self.carpeta / "registros").mkdir(parents=True, exist_ok=True)

    # -------------------------------------------------------------- registros

    def _ruta(self, portal_id: str) -> Path:
        return self.carpeta / "registros" / f"{portal_id}.jsonl.gz"

    def cargar(self, portal_id: str) -> dict[str, dict]:
        """Registros guardados de un portal, por identificador OAI."""
        ruta = self._ruta(portal_id)
        if not ruta.exists():
            return {}
        registros = {}
        with gzip.open(ruta, "rt", encoding="utf-8") as f:
            for linea in f:
                if linea.strip():
                    r = json.loads(linea)
                    registros[r["id"]] = r
        return registros

    def guardar(self, portal_id: str, registros: dict[str, dict]) -> None:
        """Escribe primero en un archivo temporal y luego lo reemplaza: nunca queda a medias."""
        ruta = self._ruta(portal_id)
        temporal = ruta.with_suffix(".tmp")
        with gzip.open(temporal, "wt", encoding="utf-8") as f:
            for clave in sorted(registros):
                f.write(json.dumps(registros[clave], ensure_ascii=False) + "\n")
        os.replace(temporal, ruta)

    def todos(self, *, crudos=False) -> list[dict]:
        """Todas las fichas de todos los portales."""
        salida = []
        for ruta in sorted((self.carpeta / "registros").glob("*.jsonl.gz")):
            salida.extend(self.cargar(ruta.name.removesuffix(".jsonl.gz")).values())
        if crudos or not (self.carpeta / "doi_aux.json").exists():
            return salida
        from .doi import aplicar, leer
        return aplicar(salida, leer(self.carpeta))

    # -------------------------------------------------------------- estado

    def _ruta_estado(self) -> Path:
        return self.carpeta / "estado.json"

    def estado(self) -> dict:
        ruta = self._ruta_estado()
        return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}

    def guardar_estado(self, estado: dict) -> None:
        temporal = self._ruta_estado().with_suffix(".tmp")
        temporal.write_text(json.dumps(estado, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(temporal, self._ruta_estado())

    def guardar_informe(self, texto: str) -> Path:
        ruta = self.carpeta / "informe.md"
        ruta.write_text(texto, encoding="utf-8")
        return ruta

    def guardar_diagnostico(self, nombre: str, contenido: bytes) -> Path:
        """Guarda en datos/diagnostico/ lo que respondió un portal cuando no fue OAI legible."""
        carpeta = self.carpeta / "diagnostico"
        carpeta.mkdir(exist_ok=True)
        seguro = "".join(c if c.isalnum() or c in "-_." else "_" for c in nombre)
        ruta = carpeta / seguro
        ruta.write_bytes(contenido)
        return ruta
