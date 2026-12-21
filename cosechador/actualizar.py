"""Actualización completa del buscador, pensada para correr sola cada semana.

    python -m cosechador.actualizar

1. Cosecha lo nuevo de cada portal activo: cada revista pide solo lo publicado o cambiado desde
   su última cosecha.
2. Completa con OpenAlex los DOI nuevos y renueva los que tienen más de 30 días, si hay clave en
   la variable OPENALEX_API_KEY. Sin clave, se conservan los datos ya guardados.
3. Reconstruye el índice de búsqueda y las cifras de la página (carpeta sitio/).
4. Escribe el informe de la semana en datos/informe.md y una copia en datos/informes/.

Un portal que falla no borra nada de lo que ya estaba cosechado: el índice se construye igual con
lo guardado y el portal se vuelve a intentar la semana siguiente. Si fallan más de la mitad de los
portales, el informe lo destaca como alerta (en GitHub Actions, además, la ejecución termina en
rojo y GitHub avisa por correo; ver .github/workflows/actualizar.yml). Y si después de cosechar
quedan muchos menos registros que antes (más de un 10 %), se detiene sin construir el índice.
"""

from __future__ import annotations

import argparse
import copy
import os
import re
import sys
from pathlib import Path

from . import editorial
from . import configuracion, cosechar, openalex
from .almacen import Almacen
from .construir_indice import construir
from observatorio import cobertura


def carpetas(proyecto: dict) -> tuple[Path, Path]:
    """Carpeta de datos y carpeta del sitio, relativas a la raíz del proyecto si no son absolutas."""
    datos = Path(proyecto.get("cosecha", {}).get("carpeta_datos", "datos"))
    sitio = Path(proyecto.get("sitio", {}).get("carpeta", "sitio"))
    raiz = configuracion.RAIZ
    return (datos if datos.is_absolute() else raiz / datos), (sitio if sitio.is_absolute() else raiz / sitio)


def portales_caidos(resumenes: list[dict]) -> list[str]:
    """Portales a los que no se pudo ni conectar (los que fallaron en alguna revista no cuentan)."""
    return [r["id"] for r in resumenes if r["estado"] not in ("ok", "con errores")]


def guardados(almacen: Almacen) -> int:
    return sum(1 for r in almacen.todos() if not r.get("borrado"))


def alerta(resumenes: list[dict]) -> str:
    caidos = portales_caidos(resumenes)
    if resumenes and len(caidos) > len(resumenes) / 2:
        return (f"no respondieron {len(caidos)} de {len(resumenes)} portales ({', '.join(caidos)}). "
                "Si se repite, puede que estén bloqueando al servidor donde corre la actualización.")
    return ""


def texto_del_resumen(resumen: dict) -> list[str]:
    como_texto = lambda v: ("; ".join(v) or "ninguna") if isinstance(v, list) else v
    return [f"- {k}: {como_texto(v)}" for k, v in resumen.items()]


def completar_con_openalex(datos: Path, agente: str, maximo: int) -> str:
    clave = os.environ.get("OPENALEX_API_KEY", "").strip()
    if not clave:
        return ("No se consultó: falta la clave en OPENALEX_API_KEY. Los datos ya guardados se conservan; "
                "los artículos nuevos quedan sin datos de OpenAlex hasta la próxima consulta.")
    base = os.environ.get("OPENALEX_BASE", openalex.BASE)  # solo para pruebas con un servidor simulado
    r = openalex.enriquecer(datos, openalex.ClienteOpenAlex(clave, agente, base), maximo)
    return openalex.describir(r) + (f" Aviso: {r['aviso']}" if r.get("aviso") else "")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Cosecha lo nuevo, completa con OpenAlex y reconstruye el índice.")
    p.add_argument("--proyecto", type=Path, help="ruta de proyecto.toml (por defecto config/proyecto.toml)")
    p.add_argument("--fuentes", type=Path, help="ruta de fuentes.toml (por defecto config/fuentes.toml)")
    p.add_argument("--maximo-openalex", type=int, default=2000,
                   help="máximo de consultas a OpenAlex en esta ejecución (por defecto 2000, unos US$0,20)")
    args = p.parse_args(argv)

    try:
        proyecto, portales = configuracion.leer(args.proyecto, args.fuentes)
        configuracion.revisar_identificacion(proyecto)
    except configuracion.ConfiguracionIncompleta as e:
        print(f"Configuración incompleta: {e}", file=sys.stderr)
        return 2
    agente, _ = configuracion.agente(proyecto)
    datos, sitio = carpetas(proyecto)
    almacen = Almacen(datos)
    inicio = configuracion.marca_de_hora()

    # 1. Cosecha
    antes = guardados(almacen)
    estado = almacen.estado()
    resumenes = []
    for portal in (x for x in portales if x["activo"]):
        print(f"Cosechando: {portal['id']} ({portal['institucion']})", flush=True)
        estado_previo = copy.deepcopy(estado)
        registros_previos = almacen.cargar(portal["id"])
        try:
            r = cosechar.cosechar_portal(portal, proyecto, almacen, estado)
        except Exception as error:
            # Un fallo inesperado de una fuente no debe detener las demás.
            # Si falla la restauración local, sí se detiene: no publicar datos dañados.
            almacen.guardar(portal["id"], registros_previos)
            estado.clear()
            estado.update(estado_previo)
            r = {"id": portal["id"], "estado": "error inesperado", "revistas": 0,
                 "nuevos": 0, "actualizados": 0, "borrados": 0,
                 "total": sum(not x.get("borrado") for x in registros_previos.values()),
                 "avisos": ["Se restauraron los registros y el estado anteriores; se continúa con otros portales."],
                 "errores": [type(error).__name__]}
            print(f"  Aviso: {portal['id']}: {type(error).__name__}", file=sys.stderr)
        print(f"  → {r['estado']}: {r['nuevos']} nuevos, {r['actualizados']} actualizados, "
              f"{r['borrados']} borrados, {r['total']} guardados", flush=True)
        resumenes.append(r)
        cobertura.registrar_intento(estado, r)
        almacen.guardar_estado(estado)

    # Salvaguarda: la cosecha solo añade o actualiza; si de pronto hay muchos menos registros que antes,
    # algo anda mal y es mejor no publicar ni guardar nada hasta revisarlo.
    despues = guardados(almacen)
    if antes and despues < antes * 0.9:
        print(f"Se detiene la actualización: había {antes} registros y ahora hay {despues}. "
              "No se reconstruye el índice; revisa el informe de cosecha.", file=sys.stderr)
        almacen.guardar_informe(cosechar.informe_cosecha(resumenes, agente))
        return 1

    from . import doi
    try:
        cliente = doi.Cliente(agente, proyecto["proyecto"]["contacto"],
                              proyecto.get("cosecha", {}).get("pausa_segundos", 2))
        informe_doi = doi.completar(almacen, portales, cliente,
                                    proyecto.get("cosecha", {}).get("maximo_doi", 0),
                                    segundos=proyecto.get("cosecha", {}).get("segundos_doi", 600))
    except Exception as error:
        informe_doi = f"Consulta interrumpida ({type(error).__name__})"
    print(informe_doi, flush=True)

    # 2. OpenAlex
    print("Completando con OpenAlex…", flush=True)
    try:
        texto_openalex = completar_con_openalex(datos, agente, args.maximo_openalex)
    except Exception as error:
        texto_openalex = (f"Enriquecimiento interrumpido ({type(error).__name__}); "
                          "se continúa con los metadatos disponibles.")
    print(f"  → {texto_openalex}", flush=True)

    # 3. Índice
    print("Construyendo el índice…", flush=True)
    resumen = construir(datos, sitio, proyecto, portales=portales, reglas_editoriales=editorial.cargar(args.proyecto))
    print(f"  → {resumen['publicaciones']} publicaciones de {resumen['revistas']} revistas "
          f"y {resumen['instituciones']} instituciones.", flush=True)

    # 4. Informe
    aviso = alerta(resumenes)
    nuevos = sum(r["nuevos"] for r in resumenes)
    bajar = lambda texto: re.sub(r"^# ", "## ", texto, flags=re.MULTILINE)
    informe = "\n".join([
        f"# Actualización semanal — {inicio}",
        "",
        f"- Versión: {proyecto['proyecto'].get('version', '?')}",
        f"- Cosechador: `{agente}`",
        f"- Artículos nuevos esta vez: {nuevos}",
        f"- En el buscador: {resumen['publicaciones']} publicaciones de {resumen['revistas']} revistas "
        f"y {resumen['instituciones']} instituciones",
        *([f"- **Alerta:** {aviso}"] if aviso else []),
        "",
        bajar(cosechar.informe_cosecha(resumenes, agente)),
        cobertura.markdown(cobertura.filas(portales, estado, {
            r["id"]: r["total"] for r in resumenes
        })),
        "## DOI complementarios", "", informe_doi, "",
        "## OpenAlex",
        "",
        f"- {texto_openalex}",
        "",
        "## Índice",
        "",
        *texto_del_resumen(resumen),
        "",
    ])
    almacen.guardar_informe(informe)
    historico = datos / "informes" / f"{configuracion.ahora():%Y-%m-%d}.md"
    historico.parent.mkdir(parents=True, exist_ok=True)
    historico.write_text(informe, encoding="utf-8")

    # En GitHub Actions: el informe se ve en la página de la ejecución y la alerta queda como salida del paso.
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(informe)
    if aviso and os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"alerta={aviso}\n")

    print(f"\nListo. Informe en {historico}." + (f"\nAlerta: {aviso}" if aviso else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
