"""Auditoría de solo lectura del corpus; no cosecha ni publica."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from cosechador import configuracion, editorial, subareas
from cosechador.almacen import Almacen
from cosechador.construir_indice import publicables, datos_openalex, clave_ficha

from observatorio.indicadores import construir_indicadores
from observatorio.versionado import versionar
from observatorio.calidad import evaluar
from observatorio.afiliaciones import indicadores_afiliacion

CAMPOS = ("titulo", "autores", "resumen", "palabras_clave", "doi", "url",
          "anio", "idioma", "tipo", "issn", "licencia", "volumen", "numero",
          "paginas", "revista", "institucion")

def presente(valor):
    if isinstance(valor, dict):
        return any(presente(v) for v in valor.values())
    if isinstance(valor, (list, tuple)):
        return any(presente(v) for v in valor)
    if isinstance(valor, str):
        return bool(valor.strip())
    return valor is not None and valor is not False

def cobertura_doi(fichas):
    """Disponibilidad por año de publicación, no fecha de asignación del DOI."""
    grupos = defaultdict(Counter)
    for f in fichas:
        g = grupos[str(f.get("anio") or "sin dato")]
        g["total"] += 1
        g["con_doi"] += int(presente(f.get("doi")))
    return {k: {"total": v["total"], "con_doi": v["con_doi"],
                "sin_doi": v["total"]-v["con_doi"],
                "porcentaje": round(100*v["con_doi"]/v["total"], 2)}
            for k,v in sorted(grupos.items())}

def perfil(fichas, oa):
    n = len(fichas)
    campos = {}
    for campo in CAMPOS:
        cantidad = sum(presente(f.get(campo)) for f in fichas)
        campos[campo] = {"presentes": cantidad, "ausentes": n-cantidad,
                         "porcentaje": round(100*cantidad/n, 2) if n else None}
    return {"publicaciones": n, "campos": campos,
            "doi_por_anio": cobertura_doi(fichas),
            "openalex_coincidente": sum(clave_ficha(f) in oa for f in fichas),
            "por_anio": dict(sorted(Counter(str(f.get("anio") or "sin dato") for f in fichas).items())),
            "por_idioma": dict(sorted(Counter(f.get("idioma") or "sin dato" for f in fichas).items()))}

def auditar(datos, portales, reglas):
    datos = Path(datos)
    archivos = sorted((datos / "registros").glob("*.jsonl.gz"))
    if not archivos:
        raise ValueError("No hay archivos de registros; no se puede auditar.")
    crudos = Almacen(datos).todos()
    seleccion = editorial.seleccionar(crudos, portales, reglas)
    descartes, motivos = Counter(), Counter()
    fichas = publicables(seleccion, descartes)
    oa = datos_openalex(datos, fichas, motivos)
    reglas_area = subareas.cargar(configuracion.RAIZ / "config" / "subareas.toml")
    cobertura = defaultdict(Counter)
    for f in fichas:
        c = reglas_area.clasificar(oa.get(clave_ficha(f), {}), f.get("revista", ""))
        g = cobertura[(f.get("portal", ""), f.get("revista_ruta", ""), f.get("revista", ""))]
        g["total"] += 1
        g[c.origen if c.area else "sin_area"] += 1
    grupos, revistas = defaultdict(list), defaultdict(list)
    for f in fichas:
        grupos[f.get("institucion") or "Sin dato"].append(f)
        revistas[(f.get("portal", ""), f.get("revista_ruta", ""), f.get("revista", ""))].append(f)
    return {
        "esquema": 7, "cobertura_disciplinar": [{"portal": k[0], "ruta": k[1], "revista": k[2], "total": v["total"], "openalex": v["openalex"], "editorial": v["revista"], "sin_area": v["sin_area"]} for k,v in sorted(cobertura.items())], "afiliaciones": indicadores_afiliacion(fichas, oa), "calidad": evaluar(fichas), "version": versionar(fichas, oa, portales, reglas), "indicadores": construir_indicadores(fichas), "generado_utc": datetime.now(timezone.utc).isoformat(),
        "universo": {"cosechados": len(crudos), "seleccion_editorial": len(seleccion),
                     "borrados_en_seleccion": sum(bool(f.get("borrado")) for f in seleccion),
                     "descartes": dict(descartes), "publicables": len(fichas)},
        "global": perfil(fichas, oa),
        "instituciones_editoras": {k: perfil(v, oa) for k,v in sorted(grupos.items())},
        "revistas": [{"portal": k[0], "ruta": k[1], "revista": k[2], **perfil(v, oa)}
                     for k,v in sorted(revistas.items())],
        "motivos_openalex": dict(motivos),
        "archivos": [{"ruta": str(p.relative_to(datos)), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                     for p in archivos + sorted((datos/"openalex").glob("*.gz"))],
        "reglas_editoriales_sha256": hashlib.sha256(json.dumps(reglas, sort_keys=True).encode()).hexdigest(),
        "portales_sha256": hashlib.sha256(json.dumps(portales, sort_keys=True, default=str).encode()).hexdigest(),
    }

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos", type=Path, required=True)
    p.add_argument("--salida", type=Path, required=True)
    args = p.parse_args()
    _, portales = configuracion.leer()
    informe = auditar(args.datos, portales, editorial.cargar())
    args.salida.mkdir(parents=True, exist_ok=True)
    (args.salida/"auditoria.json").write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.salida/"indicadores.json").write_text(json.dumps(informe["indicadores"], ensure_ascii=False, indent=2), encoding="utf-8")
    (args.salida/"afiliaciones.json").write_text(json.dumps(informe["afiliaciones"], ensure_ascii=False, indent=2), encoding="utf-8")
    (args.salida/"version.json").write_text(json.dumps(informe["version"], ensure_ascii=False, indent=2), encoding="utf-8")
    lineas = ["# Auditoría documental", "", f"Publicaciones: {informe['global']['publicaciones']}", "",
              "| Campo | Presentes | Ausentes | % |", "|---|---:|---:|---:|"]
    for k,v in informe["global"]["campos"].items():
        lineas.append(f"| {k} | {v['presentes']} | {v['ausentes']} | {v['porcentaje']} |")
    lineas += ["", "## Disponibilidad de DOI por año de publicación", "",
               "La ausencia de DOI no excluye publicaciones ni mide su calidad.",
               "El año de publicación no equivale al año de asignación del DOI.", "",
               "| Año | Total | Con DOI | Sin DOI | % con DOI |", "|---|---:|---:|---:|---:|"]
    for k,v in informe["global"]["doi_por_anio"].items():
        lineas.append(f"| {k} | {v['total']} | {v['con_doi']} | {v['sin_doi']} | {v['porcentaje']} |")
    lineas += ["", "## Cobertura disciplinar por revista", "", "| Portal | Revista | Total | OpenAlex | Editorial | Sin área |", "|---|---|---:|---:|---:|---:|"]
    for v in sorted(informe["cobertura_disciplinar"], key=lambda x: (-x["sin_area"], x["portal"], x["ruta"])):
        lineas.append(f"| {v['portal']} | {v['revista'].replace(chr(124), '/')} | {v['total']} | {v['openalex']} | {v['editorial']} | {v['sin_area']} |")
    texto = "\n".join(lineas)+"\n"
    (args.salida/"auditoria.md").write_text(texto, encoding="utf-8")
    print(texto)

if __name__ == "__main__":
    main()
