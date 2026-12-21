"""Exploración Crossref por ISSN del corpus: candidatos separados, nunca modifica el índice."""
import argparse
import json
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

from . import configuracion, doi
from .almacen import Almacen


def issn_valido(valor):
    s = str(valor).upper().replace("-", "")
    return (bool(re.fullmatch(r"\d{7}[\dX]", s))
            and sum(int(c) * (8 - i) for i, c in enumerate(s[:7])) % 11
            == (11 - (10 if s[-1] == "X" else int(s[-1]))) % 11)


def catalogo(fichas, portales):
    """Solo revistas ya conocidas, ISSN inequívoco entre revistas/portales del corpus."""
    mapa = defaultdict(set)
    for f in fichas:
        if f.get("borrado") or not f.get("revista_ruta") or not f.get("revista"):
            continue
        for issn in f.get("issn") or []:
            if issn_valido(issn):
                mapa[issn.upper().replace("-", "")].add(
                    (f["portal"], f["revista_ruta"], f["revista"]))
    por_portal = defaultdict(list)
    vistos = set()
    for issn, revistas in sorted(mapa.items()):
        if len(revistas) != 1:
            continue
        identidad = next(iter(revistas))
        if identidad[0] in portales and identidad[:2] not in vistos:
            vistos.add(identidad[:2])
            por_portal[identidad[0]].append((issn[:4] + "-" + issn[4:], identidad))
    while any(por_portal.values()):
        for portal in sorted(por_portal):
            if por_portal[portal]:
                yield por_portal[portal].pop(0)


def explorar(fichas, portales, cliente, desde, max_revistas=12, filas=50):
    ocupados = {doi.identificador(f.get("doi") or "") for f in fichas}
    titulos = {doi.texto(t) for f in fichas for t in (f.get("titulo") or {}).values()}
    informe = {"desde": desde, "fuente": "Crossref", "revistas": [], "candidatos": [],
               "nota": "Muestra limitada, no exhaustiva. No incorpora ni modifica registros."}
    for n, (issn, (portal, ruta, revista)) in enumerate(catalogo(fichas, portales)):
        if n >= max_revistas or "api.crossref.org" in cliente.suspendidos:
            break
        url = "https://api.crossref.org/works?" + urlencode({
            "filter": f"issn:{issn},type:journal-article,from-pub-date:{desde}",
            "rows": min(filas, 100), "sort": "published", "order": "desc",
            "mailto": cliente.contacto})
        detalle = {"portal": portal, "ruta": ruta, "revista": revista, "issn": issn,
                   "consulta": url, "candidatos": 0}
        informe["revistas"].append(detalle)
        try:
            msg = json.loads(cliente.descargar(url))["message"]
            detalle["resultados_reportados"] = msg.get("total-results")
            for o in msg["items"]:
                ident = doi.identificador(o.get("DOI") or "")
                ts = o.get("title") or []
                norm = {doi.texto(t) for t in ts}
                if (o.get("type") != "journal-article" or not ident or ident in ocupados
                    or not any(len(t) >= 20 for t in norm) or norm & titulos
                    or issn.replace("-", "") not in {i.upper().replace("-", "") for i in o.get("ISSN", [])}):
                    continue
                # Sin equivalencia de títulos, un DOI nuevo sigue siendo solo un candidato.
                informe["candidatos"].append({"portal": portal, "ruta": ruta, "revista": revista,
                    "issn": issn, "doi": ident, "titulo": ts, "metadatos_crossref": o})
                detalle["candidatos"] += 1
                ocupados.add(ident)
                titulos.update(norm)
            detalle["estado"] = "ok"
        except (OSError, ValueError, KeyError, TypeError) as exc:
            detalle["estado"] = type(exc).__name__
    return informe


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("datos", type=Path)
    p.add_argument("salida", type=Path)
    p.add_argument("--portales", nargs="+", required=True)
    p.add_argument("--max-revistas", type=int, default=12)
    p.add_argument("--dias", type=int, default=90)
    args = p.parse_args()
    if not (args.datos / "registros").is_dir() or args.salida.resolve().is_relative_to(args.datos.resolve()):
        p.error("Se requiere una cosecha existente y salida fuera de los datos")
    proyecto, _ = configuracion.leer()
    configuracion.revisar_identificacion(proyecto)
    cliente = doi.Cliente(configuracion.agente(proyecto)[0], proyecto["proyecto"]["contacto"],
                          proyecto["cosecha"]["pausa_segundos"])
    resultado = explorar(Almacen(args.datos).todos(), set(args.portales), cliente,
                         (date.today() - timedelta(days=args.dias)).isoformat(), args.max_revistas)
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf8")
    print(f"Revistas consultadas: {len(resultado['revistas'])}; candidatos: {len(resultado['candidatos'])}")


if __name__ == "__main__":
    main()
