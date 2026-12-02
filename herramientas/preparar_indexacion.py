"""Prepara las listas de indexación (Publindex y SCImago) que usa el índice del buscador.

Convierte lo que se descarga de las fuentes oficiales en los archivos de config/indexacion/:

    python3 herramientas/preparar_indexacion.py --publindex listado.pdf --convocatoria "977 de 2026" --desde 2026
    python3 herramientas/preparar_indexacion.py --scimago scimagojr_2025.csv

· Publindex: el PDF del listado de revistas indexadas y reconocidas de la convocatoria, tal como lo
  publica Minciencias. Leerlo necesita pdfplumber (python3 -m pip install pdfplumber).
· SCImago: el CSV que baja scimagojr.com → Journal Rankings → Download data, sin abrirlo ni
  guardarlo en Excel. Puede ser el de todos los países: se guardan las revistas de Colombia y las de
  otros países que estén en Publindex (revistas coeditadas).

Después hay que reconstruir el índice (no hace falta volver a cosechar):
    python3 herramientas/probar_en_mi_computador.py --openalex
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import tomllib
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from cosechador.indexacion import CATEGORIAS_PUBLINDEX, normalizar_issn  # noqa: E402

CARPETA = RAIZ / "config" / "indexacion"
COLUMNAS_PUBLINDEX = ["numero", "titulo", "issn_impreso", "issn_electronico", "issn_l", "editoras", "categoria", "mecanismo"]
COLUMNAS_SCIMAGO = ["sourceid", "titulo", "issn", "cuartil", "sjr", "categorias", "cobertura", "pais", "editorial"]


def filas_publindex(pdf: Path) -> list[dict]:
    """Lee la tabla del PDF de Publindex: una fila por revista, con su número consecutivo."""
    try:
        import pdfplumber
    except ImportError:
        sys.exit("Para leer el PDF hace falta pdfplumber. Instálalo con:\n    python3 -m pip install pdfplumber")
    filas = []
    with pdfplumber.open(pdf) as documento:
        for pagina in documento.pages:
            for tabla in pagina.extract_tables():
                for celdas in tabla:
                    celdas = [" ".join((c or "").split()) for c in celdas]
                    if len(celdas) == len(COLUMNAS_PUBLINDEX) and re.fullmatch(r"\d+", celdas[0]):
                        filas.append(dict(zip(COLUMNAS_PUBLINDEX, celdas)))
    return filas


def revisar_publindex(filas: list[dict]) -> list[str]:
    """Problemas que harían dudar de la lectura del PDF."""
    problemas = []
    numeros = [int(f["numero"]) for f in filas]
    faltan = sorted(set(range(1, max(numeros, default=0) + 1)) - set(numeros))
    if faltan:
        problemas.append(f"Faltan las filas {faltan[:15]}{'…' if len(faltan) > 15 else ''}")
    raras = [f["numero"] for f in filas if f["categoria"] not in CATEGORIAS_PUBLINDEX]
    if raras:
        problemas.append(f"Categoría desconocida en las filas {raras[:15]}")
    sin_issn = [f["numero"] for f in filas
                if not any(normalizar_issn(f[c]) for c in ("issn_impreso", "issn_electronico", "issn_l"))]
    if sin_issn:
        problemas.append(f"Sin ningún ISSN legible en las filas {sin_issn[:15]}")
    return problemas


def filas_scimago(ruta: Path, issn_publindex: set[str]) -> tuple[list[dict], str]:
    """Revistas de Colombia (y de otros países si están en Publindex) y la edición del SJR."""
    with ruta.open(encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f, delimiter=";")
        edicion = next((m.group(1) for c in lector.fieldnames or [] if (m := re.search(r"Total Docs\. \((\d{4})\)", c))), "")
        salida = []
        for fila in lector:
            issns = [i for i in (normalizar_issn(x) for x in fila.get("Issn", "").split(",")) if i]
            if fila.get("Country") != "Colombia" and not set(issns) & issn_publindex:
                continue
            salida.append({
                "sourceid": fila.get("Sourceid", ""), "titulo": fila.get("Title", ""), "issn": ";".join(issns),
                "cuartil": fila.get("SJR Best Quartile", "").strip(), "sjr": fila.get("SJR", "").replace(",", "."),
                "categorias": fila.get("Categories", ""), "cobertura": fila.get("Coverage", ""),
                "pais": fila.get("Country", ""), "editorial": fila.get("Publisher", ""),
            })
    return salida, edicion


def escribir_csv(ruta: Path, columnas: list[str], filas: list[dict]) -> None:
    with ruta.open("w", encoding="utf-8", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=columnas)
        escritor.writeheader()
        escritor.writerows(filas)


def escribir_ajustes(ajustes: dict) -> None:
    lineas = ["# Fuentes de las listas de indexación. Lo escribe herramientas/preparar_indexacion.py.", ""]
    for seccion, valores in ajustes.items():
        lineas.append(f"[{seccion}]")
        for clave, valor in valores.items():
            lineas.append(f"{clave} = {valor}" if isinstance(valor, int) else f'{clave} = "{valor}"')
        lineas.append("")
    (CARPETA / "indexacion.toml").write_text("\n".join(lineas), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--publindex", type=Path, help="PDF del listado de revistas indexadas y reconocidas")
    p.add_argument("--convocatoria", help='Número y año de la convocatoria, p. ej. "977 de 2026"')
    p.add_argument("--desde", type=int, help="Año desde el que rige la clasificación")
    p.add_argument("--scimago", type=Path, help="CSV de SCImago (Journal Rankings → Download data)")
    args = p.parse_args(argv)
    if not (args.publindex or args.scimago):
        p.print_help()
        return 1

    CARPETA.mkdir(parents=True, exist_ok=True)
    ruta_ajustes = CARPETA / "indexacion.toml"
    ajustes = tomllib.loads(ruta_ajustes.read_text(encoding="utf-8")) if ruta_ajustes.exists() else {}

    if args.publindex:
        if not args.convocatoria:
            sys.exit('Falta --convocatoria, por ejemplo --convocatoria "977 de 2026".')
        filas = filas_publindex(args.publindex)
        problemas = revisar_publindex(filas)
        conteo = Counter(f["categoria"] for f in filas)
        print(f"Publindex: {len(filas)} revistas · " + ", ".join(f"{c} {conteo[c]}" for c in CATEGORIAS_PUBLINDEX))
        for problema in problemas:
            print(f"  Aviso: {problema}")
        if not filas:
            sys.exit("No encontré la tabla en el PDF. ¿Es el listado de la convocatoria?")
        escribir_csv(CARPETA / "publindex.csv", COLUMNAS_PUBLINDEX, filas)
        anio = args.desde or int(re.search(r"(\d{4})", args.convocatoria).group(1))
        ajustes["publindex"] = {"archivo": "publindex.csv",
                                "fuente": f"Minciencias, Publindex: convocatoria {args.convocatoria}",
                                "etiqueta": str(anio), "desde": anio}

    if args.scimago:
        issn_publindex = set()
        if (CARPETA / "publindex.csv").exists():
            with (CARPETA / "publindex.csv").open(encoding="utf-8", newline="") as f:
                filas_publindex_guardadas = list(csv.DictReader(f))
            for fila in filas_publindex_guardadas:
                issn_publindex |= {normalizar_issn(fila[c]) for c in ("issn_impreso", "issn_electronico", "issn_l")} - {""}
        filas, edicion = filas_scimago(args.scimago, issn_publindex)
        if not filas:
            sys.exit("No encontré revistas de Colombia en el archivo. ¿Es el CSV de SCImago sin pasar por Excel?")
        conteo = Counter(f["cuartil"] for f in filas)
        print(f"SCImago {edicion or '(edición desconocida)'}: {len(filas)} revistas · "
              + ", ".join(f"{q} {conteo[q]}" for q in ("Q1", "Q2", "Q3", "Q4")))
        escribir_csv(CARPETA / "scimago.csv", COLUMNAS_SCIMAGO, filas)
        ajustes["scimago"] = {"archivo": "scimago.csv",
                              "fuente": f"SCImago Journal Rank {edicion}, con datos de Scopus".replace("  ", " "),
                              "edicion": edicion}

    escribir_ajustes(ajustes)
    print(f"Listo: {CARPETA.relative_to(RAIZ)}/. Reconstruye el índice para que el buscador lo use.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
