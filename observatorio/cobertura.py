"""Seguimiento de cobertura y frescura por fuente, sin cambiar el corpus."""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re

from cosechador import configuracion, cosechar
from cosechador.almacen import Almacen


def ultimo_informe(texto: str) -> tuple[str | None, dict[str, str]]:
    """Estado del último intento semanal para corpus anteriores al nuevo esquema.

    La fecha del informe es el corte de la ejecución, no la hora exacta de cada portal.
    No interpreta informes de diagnóstico ni fechas de publicación del índice.
    """
    cabecera = re.match(r"# Actualización semanal — (\d{4}-\d{2}-\d{2} \d{2}:\d{2})", texto)
    if not cabecera:
        return None, {}
    estados = {}
    for linea in texto.splitlines():
        celdas = [c.strip() for c in linea.strip("|").split("|")]
        if len(celdas) == 7 and re.fullmatch(r"[a-z][a-z0-9-]*", celdas[0]) and all(
                c.isdigit() for c in celdas[2:]):
            estados[celdas[0]] = celdas[1]
    return cabecera[1] + " (corte semanal)", estados


def filas(portales: list[dict], estado: dict, totales: dict[str, int],
          informe: str = "", hoy: date | None = None) -> list[dict]:
    hoy = hoy or configuracion.ahora().date()
    corte, anteriores = ultimo_informe(informe)
    salida = []
    for p in portales:
        s = estado.get(p["id"], {})
        ultima = s.get("ultima_cosecha")
        intento = s.get("ultimo_intento") or (corte if p["id"] in anteriores else None)
        resultado = s.get("estado_ultimo_intento") or anteriores.get(p["id"])
        dias = (hoy - date.fromisoformat(ultima[:10])).days if ultima else None
        salida.append({
            "id": p["id"], "institucion": p["institucion"], "activo": p["activo"],
            "registros": totales.get(p["id"], 0),
            "ultima_cosecha_exitosa": ultima, "ultimo_intento": intento,
            "estado_ultimo_intento": resultado, "dias_desde_exito": dias,
            "revistas_estado": s.get("revistas", {}),
        })
    return salida


def registrar_intento(estado: dict, resumen: dict, momento: str | None = None) -> None:
    """Registra el resultado, incluso tras restaurar un portal por una excepción."""
    s = estado.setdefault(resumen["id"], {})
    s.update(ultimo_intento=momento or configuracion.ahora().isoformat(timespec="seconds"),
             estado_ultimo_intento=resumen["estado"], registros=resumen["total"])
    # Nunca deduce ni adelanta ultima_cosecha.


def markdown(fuentes: list[dict]) -> str:
    lineas = ["## Frescura de fuentes", "",
              "| Portal | Registros conservados | Último intento | Resultado | Última cosecha exitosa | Días sin éxito |",
              "|---|---:|---|---|---|---:|"]
    for f in fuentes:
        def mostrar(v):
            return "—" if v is None else str(v).replace("|", "/")
        valores = [f["id"], f["registros"], f["ultimo_intento"], f["estado_ultimo_intento"],
                   f["ultima_cosecha_exitosa"], f["dias_desde_exito"]]
        if not f["activo"]:
            valores[0] += " (inactivo)"
        lineas.append("| " + " | ".join(map(mostrar, valores)) + " |")
    return "\n".join(lineas) + "\n"


def generar(datos: Path, salida: Path, probar: list[str]) -> dict:
    proyecto, portales = configuracion.leer()
    configuracion.revisar_identificacion(proyecto)
    if not (datos / "estado.json").is_file() or not (datos / "registros").is_dir():
        raise ValueError("Se necesita un corpus existente; no se crea ni modifica desde esta auditoría.")
    almacen = Almacen(datos)
    totales = {p["id"]: sum(not r.get("borrado") for r in almacen.cargar(p["id"]).values())
               for p in portales}
    texto = (datos / "informe.md").read_text(encoding="utf-8") if (datos / "informe.md").exists() else ""
    fuentes = filas(portales, almacen.estado(), totales, texto)
    if set(probar) - {p["id"] for p in portales if p["activo"]}:
        raise ValueError("Solo se pueden diagnosticar portales activos configurados.")
    pruebas = []
    for p in portales:
        if p["id"] not in probar:
            continue
        print(f"Diagnóstico OAI de {p['id']}", flush=True)
        r = cosechar.diagnosticar(p, proyecto, limite_segundos=120)
        r["momento"] = configuracion.ahora().isoformat(timespec="seconds")
        pruebas.append(r)
        print(f"{r['id']}: {r['estado']}: {r['detalle']}", flush=True)
    informe = {"fecha": configuracion.ahora().isoformat(timespec="seconds"),
               "fuentes": fuentes, "diagnosticos": pruebas}
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "cobertura.json").write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    (salida / "cobertura.md").write_text(
        markdown(fuentes) + "\n" + cosechar.informe_diagnostico(pruebas, configuracion.agente(proyecto)[0]),
        encoding="utf-8")
    return informe


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--datos", type=Path, required=True)
    p.add_argument("--salida", type=Path, required=True)
    p.add_argument("--probar", nargs="*", default=[])
    a = p.parse_args()
    if a.salida.resolve().is_relative_to(a.datos.resolve()):
        p.error("La salida debe quedar fuera del corpus.")
    generar(a.datos, a.salida, a.probar)


if __name__ == "__main__":
    main()
