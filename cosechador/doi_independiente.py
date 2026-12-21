"""Lote DOI independiente; solo conserva la caché nueva si supera la auditoría estructural."""
import argparse
import json
from pathlib import Path

from . import auditar_doi, configuracion, doi
from .almacen import Almacen


def ejecutar(almacen, portales, cliente, limite, segundos, informe):
    anterior = doi.leer(almacen.carpeta)
    try:
        resumen = doi.completar(almacen, portales, cliente, limite, segundos)
        posterior = doi.leer(almacen.carpeta)
        auditoria = auditar_doi.auditar(almacen.todos(crudos=True), anterior, posterior)
        auditoria["resumen_lote"] = resumen
        informe.parent.mkdir(parents=True, exist_ok=True)
        informe.write_text(json.dumps(auditoria, ensure_ascii=False, indent=2), encoding="utf8")
        if not auditoria["apto_estructural"]:
            doi.guardar_cache(almacen.carpeta, anterior)
            return 1
        print(resumen)
        print(f"Propuestas aplicables: {auditoria['propuestas_aplicables']}")
        return 0
    except Exception:
        doi.guardar_cache(almacen.carpeta, anterior)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("datos", type=Path)
    parser.add_argument("informe", type=Path)
    parser.add_argument("--limite", type=int, default=1000)
    parser.add_argument("--segundos", type=int, default=2400)
    args = parser.parse_args()
    if not (args.datos / "registros").is_dir() or args.informe.resolve().is_relative_to(args.datos.resolve()):
        parser.error("Se requiere un corpus existente y un informe fuera del corpus")
    if not 1 <= args.limite <= 1000 or not 1 <= args.segundos <= 2400:
        parser.error("El lote está limitado a 1000 fichas y 2400 segundos")
    proyecto, portales = configuracion.leer()
    configuracion.revisar_identificacion(proyecto)
    cliente = doi.Cliente(configuracion.agente(proyecto)[0], proyecto["proyecto"]["contacto"],
                          proyecto["cosecha"]["pausa_segundos"])
    return ejecutar(Almacen(args.datos), portales, cliente, args.limite, args.segundos, args.informe)


if __name__ == "__main__":
    raise SystemExit(main())
