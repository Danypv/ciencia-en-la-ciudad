"""Compara un lote DOI experimental con su corpus de referencia sin modificarlo.

La auditoría automática verifica integridad y selecciona una muestra reproducible
para revisión bibliográfica. No estima la precisión sin verificación humana.
"""
import argparse
import copy
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from . import doi
from .almacen import Almacen


def efectivos(fichas, cache):
    return {doi.clave(f): f.get("doi") or "" for f in doi.aplicar(copy.deepcopy(fichas), cache)
            if not f.get("borrado")}


def auditar(fichas, anterior, posterior, por_fuente=30):
    """Comprueba regresiones, colisiones y firmas; muestra estratificada de propuestas."""
    antes = efectivos(fichas, anterior)
    por_clave = {doi.clave(f): f for f in fichas}
    nativos = {doi.identificador(f.get("doi") or "") for f in fichas if not f.get("borrado")}
    cambios = {k: r for k, r in posterior.items() if anterior.get(k) != r}
    errores = [{"clave": k, "motivo": "entrada previa ausente de la caché experimental"}
               for k in sorted(anterior.keys() - posterior.keys())]
    candidatos = defaultdict(list)
    for k, r in cambios.items():
        f = por_clave.get(k)
        if not isinstance(r, dict):
            errores.append({"clave": k, "motivo": "entrada no es un objeto"})
            continue
        if not f or f.get("borrado") or r.get("firma") != doi.firma(f):
            errores.append({"clave": k, "motivo": "ficha ausente, borrada o firma diferente"})
            continue
        if not r.get("doi"):
            continue
        ident = doi.identificador(r["doi"]) if isinstance(r["doi"], str) else ""
        if not ident or ident != r["doi"] or r.get("fuente") not in {"editorial", "crossref"} or not r.get("fecha"):
            errores.append({"clave": k, "motivo": "DOI o procedencia inválidos"})
            continue
        if f.get("doi") or ident in nativos:
            errores.append({"clave": k, "motivo": "colisión con DOI original"})
            continue
        candidatos[ident].append(k)
    # No aplicar caché estructuralmente inválida: incluso una entrada previa defectuosa
    # debe detener la comparación, no ser descartada sin aviso.
    try:
        despues = efectivos(fichas, posterior)
    except (KeyError, TypeError, AttributeError) as exc:
        return {"apto_estructural": False, "error_cache": type(exc).__name__,
                "errores": errores, "muestra": [], "precision": None}
    regresiones = [{"clave": k, "anterior": valor, "posterior": despues.get(k, "")}
                   for k, valor in antes.items() if valor and despues.get(k) != valor]
    omitidos = [{"clave": k, "doi": ident, "motivo": "propuesta no aplicada (posible colisión)"}
                for ident, claves in candidatos.items() for k in claves if despues.get(k) != ident]
    propuestas = []
    for k, valor in despues.items():
        if not valor or antes.get(k) == valor:
            continue
        f, r = por_clave[k], posterior.get(k, {})
        propuestas.append({"clave": k, "portal": f["portal"], "revista": f.get("revista", ""),
                           "titulo": " | ".join((f.get("titulo") or {}).values()),
                           "anio": f.get("anio"), "autores": " | ".join(f.get("autores") or []),
                           "issn": " | ".join(f.get("issn") or []), "url_editorial": f.get("url", ""),
                           "doi": valor, "url_doi": "https://doi.org/" + valor,
                           "fuente": r.get("fuente", ""), "fecha_consulta": r.get("fecha", ""),
                           "firma": r.get("firma", ""), "veredicto": "", "evidencia": ""})
    estratos = defaultdict(list)
    for p in propuestas:
        estratos[p["fuente"]].append(p)
    muestra = []
    for fuente, grupo in sorted(estratos.items()):
        # Dentro de cada fuente, ordenar por hash con semilla versionada evita selección subjetiva.
        muestra.extend(sorted(grupo, key=lambda p: hashlib.sha256(
            ("auditoria-doi-v1|" + p["clave"]).encode()).digest())[:max(0, por_fuente)])
    estados = Counter(r.get("fuente", "sin_fuente") if isinstance(r, dict) else "invalidas"
                     for r in cambios.values())
    return {"apto_estructural": not (errores or regresiones or omitidos),
            "registros_activos": len(antes), "doi_antes": sum(bool(x) for x in antes.values()),
            "doi_despues": sum(bool(x) for x in despues.values()),
            "entradas_cache_modificadas": len(cambios), "resultados_cache": dict(estados),
            "propuestas_aplicables": len(propuestas),
            "propuestas_por_fuente": dict(Counter(p["fuente"] for p in propuestas)),
            "propuestas_por_portal": dict(Counter(p["portal"] for p in propuestas)),
            "errores": errores, "regresiones": regresiones, "omitidos": omitidos,
            "muestra": muestra, "precision": None,
            "nota": "Apto estructural no equivale a validación bibliográfica; revisar muestra."}


def celda_segura(x):
    """Evita que texto editorial con prefijo de fórmula se ejecute en una hoja de cálculo."""
    if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + x
    return x


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path, help="corpus original del SHA registrado en el piloto")
    p.add_argument("cache", type=Path, help="doi_aux.json producido por el piloto")
    p.add_argument("salida", type=Path)
    p.add_argument("--por-fuente", type=int, default=30)
    args = p.parse_args()
    if not (args.base / "registros").is_dir() or args.salida.resolve().is_relative_to(args.base.resolve()):
        p.error("Se exige corpus original y salida fuera de la base")
    base = Almacen(args.base)
    informe = auditar(base.todos(crudos=True), doi.leer(args.base),
                      json.loads(args.cache.read_text(encoding="utf8")), args.por_fuente)
    args.salida.mkdir(parents=True, exist_ok=True)
    (args.salida / "auditoria.json").write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf8")
    if informe["muestra"]:
        with (args.salida / "muestra.csv").open("w", encoding="utf-8-sig", newline="") as f:
            escritor = csv.DictWriter(f, fieldnames=list(informe["muestra"][0]))
            escritor.writeheader()
            escritor.writerows({k: celda_segura(v) for k, v in r.items()} for r in informe["muestra"])
    print(json.dumps({k: v for k, v in informe.items() if k not in {"muestra"}}, ensure_ascii=False))
    return 0 if informe["apto_estructural"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
