"""
Cosechador de «La ciencia en la ciudad».

Uso (desde la carpeta del proyecto):

    python -m cosechador.cosechar --diagnostico              prueba cada portal sin cosechar nada
    python -m cosechador.cosechar --solo eafit --limite 20   prueba pequeña con un portal
    python -m cosechador.cosechar                            cosecha lo nuevo de todos los portales activos
    python -m cosechador.cosechar --completo                 vuelve a cosechar todo desde el principio

Al terminar escribe datos/informe.md con lo que pasó en cada portal.

Cada revista lleva su propia fecha de última cosecha (en datos/estado.json). Una revista que falló
o que nunca se ha cosechado se pide completa; las demás, solo lo que cambió desde su fecha. Si la
forma de leer los registros cambia (NORMALIZADOR en normalizar.py), las revistas cosechadas con
la versión anterior se vuelven a pedir completas, para que todas queden leídas igual.
"""

from __future__ import annotations

import argparse
import time
import unicodedata
import sys
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from . import configuracion
from .almacen import Almacen
from .normalizar import NORMALIZADOR, RegistroIncompleto, ficha
from .oai import SinConexion, TiempoAgotado, BloqueadoPorRobots, ClienteOAI, ErrorCosecha, RespuestaNoOAI


class _LimiteAlcanzado(Exception):
    pass


# Conjuntos que algunos OJS añaden para otros servicios (OpenAIRE, DRIVER) y que no son revistas.
CONJUNTOS_QUE_NO_SON_REVISTAS = {"driver", "openaire", "openaire_data", "ec_fundedresources"}


# ---------------------------------------------------------------------- conexión


def crear_cliente(endpoint: str, proyecto: dict, rapido: bool = False, limite: float | None = None,
                  al_pedir=None) -> ClienteOAI:
    """Cliente OAI con la configuración del proyecto.

    rapido: para el diagnóstico, menos reintentos y esperas más cortas (un portal que no responde
    se descarta en segundos, no en minutos). limite: instante (time.monotonic) tope para el portal.
    """
    agente, nombre = configuracion.agente(proyecto)
    c = proyecto.get("cosecha", {})
    intentos = int(c.get("intentos", 3))
    espera = float(c.get("espera_reintento_segundos", 10.0))
    tiempo = float(c.get("tiempo_espera_segundos", 60))
    if rapido:
        intentos, espera, tiempo = min(intentos, 2), min(espera, 5.0), min(tiempo, 25.0)
    return ClienteOAI(
        endpoint=endpoint,
        agente=agente,
        nombre_agente=nombre,
        pausa=float(c.get("pausa_segundos", 2.0)),
        intentos=intentos,
        espera_reintento=espera,
        tiempo_espera=tiempo,
        limite=limite,
        al_pedir=al_pedir,
    )


def conectar(portal: dict, proyecto: dict, **opciones) -> tuple[ClienteOAI, dict]:
    """Prueba la dirección OAI principal y las alternativas. Devuelve la que responde."""
    errores: list[ErrorCosecha] = []
    sin_conexion: set[str] = set()
    for endpoint in [portal["oai"], *portal["alternativas"]]:
        servidor = urlsplit(endpoint).netloc
        if servidor in sin_conexion:
            continue  # si el servidor no contestó, sus otras direcciones tampoco lo harán
        cliente = crear_cliente(endpoint, proyecto, **opciones)
        try:
            if not cliente.robots_permite():
                raise BloqueadoPorRobots(
                    f"El robots.txt de {servidor} no permite la ruta OAI a este cosechador. "
                    "Hay que pedir al portal que la habilite."
                )
            return cliente, cliente.identify()
        except BloqueadoPorRobots:
            raise
        except TiempoAgotado:
            raise
        except ErrorCosecha as e:
            if isinstance(e, SinConexion) or "robots.txt" in str(e) or any(f"HTTP {c}" in str(e) for c in (401, 403, 429, 503)):
                sin_conexion.add(servidor)
            e.args = (f"{endpoint} → {e}",)
            errores.append(e)
    # Se conserva el tipo del último error (p. ej. «no responde OAI») y se suman los mensajes.
    ultimo = errores[-1]
    ultimo.args = (" | ".join(str(e) for e in errores),)
    raise ultimo


def _comparable(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return " ".join(texto.split())


def revistas_del_portal(portal: dict, conjuntos: dict[str, str]) -> tuple[list[str | None], list[str]]:
    """Rutas de las revistas que se van a cosechar, y avisos para el informe.

    En OJS cada revista es un conjunto sin «:» (p. ej. «dyna») y cada sección uno con «:»
    («dyna:ART»). Si el portal no ofrece conjuntos, se cosecha entero (ruta None).
    En «excluir» puede ir la ruta de la revista o su nombre tal como lo muestra el informe
    (sin importar tildes ni mayúsculas).
    """
    avisos = []
    revistas = [s for s in conjuntos if ":" not in s and s.lower() not in CONJUNTOS_QUE_NO_SON_REVISTAS]
    if portal["modo"] == "sets":
        faltan = [s for s in portal["sets"] if s not in conjuntos]
        if faltan:
            avisos.append("Rutas de «sets» que no aparecen en el portal: " + ", ".join(faltan))
        return [s for s in portal["sets"] if s in conjuntos], avisos
    if not conjuntos:
        avisos.append("El portal no ofrece conjuntos: se cosecha completo.")
        return [None], avisos
    excluida = lambda ruta: fuera_de_alcance(portal, ruta, conjuntos)
    usadas = {_comparable(x) for r in revistas if excluida(r) for x in (r, conjuntos.get(r, ""))}
    sobran = [e for e in portal["excluir"] if _comparable(e) not in usadas]
    if sobran:
        avisos.append("Entradas de «excluir» que no aparecen en el portal: " + ", ".join(sobran))
    return [r for r in revistas if not excluida(r)], avisos


def fuera_de_alcance(portal: dict, ruta: str, conjuntos: dict[str, str]) -> bool:
    """True si la configuración deja fuera esta revista: está en «excluir» (por ruta o por nombre)
    o, en modo «sets», no está en «sets». Una revista que simplemente no aparece hoy en el portal
    no cuenta como fuera de alcance: sus registros se conservan."""
    if ruta.lower() in CONJUNTOS_QUE_NO_SON_REVISTAS:
        return True
    if portal["modo"] == "sets":
        return ruta not in portal["sets"]
    excluir = {_comparable(e) for e in portal["excluir"]}
    return _comparable(ruta) in excluir or _comparable(conjuntos.get(ruta, "")) in excluir


def explicar(error: Exception) -> str:
    """Estado corto para el informe según el tipo de problema."""
    if isinstance(error, BloqueadoPorRobots):
        return "bloqueado por robots.txt"
    if isinstance(error, RespuestaNoOAI):
        return "no responde OAI (¿anti-bots?)"
    return "error"


# ---------------------------------------------------------------------- diagnóstico


def diagnosticar(portal: dict, proyecto: dict, limite_segundos: float = 240, al_pedir=None) -> dict:
    """Comprueba que el portal responde OAI y qué revistas ofrece, sin descargar artículos.

    Usa esperas cortas y un tiempo máximo por portal, para que uno que no responde no detenga
    el diagnóstico de los demás.
    """
    resultado = {"id": portal["id"], "estado": "", "detalle": "", "revistas": [], "avisos": []}
    limite = time.monotonic() + limite_segundos
    info = None
    try:
        cliente, info = conectar(portal, proyecto, rapido=True, limite=limite, al_pedir=al_pedir)
        conjuntos = cliente.list_sets()
        rutas, avisos = revistas_del_portal(portal, conjuntos)
        resultado.update(
            estado="ok",
            detalle=f"{info.get('repositoryName', '')} · OAI {info.get('protocolVersion', '')} · {cliente.endpoint}",
            revistas=[f"{conjuntos.get(r, r)} [{r}]" if r else "(portal completo)" for r in rutas],
            avisos=avisos,
        )
    except TiempoAgotado:
        if info:
            resultado.update(estado="lento", detalle=(
                f"Respondió (Identify), pero la lista de revistas tardó más de {limite_segundos:.0f} s. "
                "Se puede cosechar, con paciencia."))
        else:
            resultado.update(estado="error", detalle=f"No respondió en {limite_segundos:.0f} s.")
    except ErrorCosecha as e:
        resultado.update(estado=explicar(e), detalle=str(e))
    return resultado


# ---------------------------------------------------------------------- cosecha


def fecha_desde(ultima: str | None) -> str | None:
    """Fecha para el parámetro «from»: un día antes de la última cosecha, por si acaso."""
    if not ultima:
        return None
    return (date.fromisoformat(ultima[:10]) - timedelta(days=1)).isoformat()


def cosechar_portal(portal: dict, proyecto: dict, almacen: Almacen, estado: dict,
                    completo: bool = False, limite: int | None = None) -> dict:
    resumen = {"id": portal["id"], "estado": "", "revistas": 0, "nuevos": 0, "actualizados": 0,
               "borrados": 0, "total": 0, "avisos": [], "errores": []}
    registros = almacen.cargar(portal["id"])
    resumen["total"] = sum(not r.get("borrado") for r in registros.values())
    try:
        cliente, _ = conectar(portal, proyecto)
        conjuntos = cliente.list_sets()
    except ErrorCosecha as e:
        resumen.update(estado=explicar(e), errores=[str(e)])
        _guardar_muestra(almacen, portal["id"], "", e, resumen)
        estado.setdefault(portal["id"], {}).update(ultimo_resultado=resumen["estado"], registros=resumen["total"])
        return resumen

    rutas, resumen["avisos"] = revistas_del_portal(portal, conjuntos)
    resumen["revistas"] = len(rutas)
    formato = proyecto.get("cosecha", {}).get("formato", "oai_dc")
    estado_portal = estado.setdefault(portal["id"], {})
    por_revista = estado_portal.setdefault("revistas", {})
    # Revistas con registros leídos por una versión anterior del normalizador: se piden completas.
    leidas_antes = {r.get("revista_ruta", "") for r in registros.values()
                    if r.get("normalizador", 1) < NORMALIZADOR}
    hoy = date.today().isoformat()
    leidos = 0

    try:
        for ruta in rutas:
            clave = ruta or ""
            previo = por_revista.get(clave, {})
            desde = None if (completo or clave in leidas_antes) else fecha_desde(previo.get("ultima_cosecha"))
            nombre = conjuntos.get(ruta, ruta) if ruta else "portal completo"
            previo = {**previo, "nombre": nombre}  # para los informes, que solo tienen la ruta
            print(f"  · {nombre}" + (f" (cambios desde {desde})" if desde else ""), flush=True)
            omitidos_antes, rescatadas_antes = cliente.registros_omitidos, cliente.paginas_rescatadas
            incompletos = 0
            try:
                for registro in cliente.list_records(formato, desde, ruta):
                    try:
                        nueva = ficha(registro, portal, conjuntos)
                    except RegistroIncompleto:
                        incompletos += 1
                        continue
                    anterior = registros.get(nueva["id"])
                    if nueva["borrado"]:
                        if anterior and not anterior.get("borrado"):
                            resumen["borrados"] += 1
                            registros[nueva["id"]] = nueva
                    elif anterior is None:
                        resumen["nuevos"] += 1
                        registros[nueva["id"]] = nueva
                    else:
                        resumen["actualizados"] += 1
                        registros[nueva["id"]] = nueva
                    leidos += 1
                    if limite and leidos >= limite:
                        raise _LimiteAlcanzado
            except ErrorCosecha as e:
                resumen["errores"].append(f"{clave or 'portal'}: {e}")
                _guardar_muestra(almacen, portal["id"], clave, e, resumen)
                # Conserva la fecha anterior: la próxima cosecha repite desde ahí (o completa, si no había).
                por_revista[clave] = {**previo, "resultado": "error"}
            else:
                # La fecha de una revista solo avanza si se leyó entera; en una muestra (--limite), nunca.
                por_revista[clave] = {**previo, "resultado": "ok"}
                if incompletos:
                    resumen["errores"].append(f"{clave or 'portal'}: {incompletos} registros incompletos; se conservan fichas anteriores.")
                    por_revista[clave]["resultado"] = "error"
                elif not limite:
                    por_revista[clave]["ultima_cosecha"] = hoy
            finally:
                omitidos = cliente.registros_omitidos - omitidos_antes
                if omitidos:
                    por_revista[clave] = {**previo, "resultado": "error"}
                    resumen["errores"].append(f"{clave or 'portal'}: {omitidos} registros ilegibles; se repetirá la cosecha.")
                if cliente.paginas_rescatadas > rescatadas_antes:
                    resumen["avisos"].append(
                        f"{clave or 'portal'}: {cliente.paginas_rescatadas - rescatadas_antes} página(s) con XML dañado; "
                        + (f"{omitidos} registro(s) ilegibles quedaron fuera." if omitidos
                           else "se leyeron todos sus registros."))
    except _LimiteAlcanzado:
        resumen["avisos"].append(f"Cosecha de prueba: se detuvo en {limite} registros.")

    # Revistas que el portal anuncia pero que por OAI no entregan ningún artículo.
    if not limite:
        con_registros = {r.get("revista_ruta", "") for r in registros.values() if not r.get("borrado")}
        vacias = [f"{conjuntos.get(r, r)} [{r}]" for r in rutas if r and r not in con_registros]
        if vacias:
            resumen["avisos"].append("Sin ningún artículo por OAI: " + "; ".join(vacias) + ".")

    if cliente.paginas_reparadas:
        resumen["avisos"].append(f"{cliente.paginas_reparadas} página(s) traían caracteres que XML no admite; "
                                 "se repararon y se leyeron completas.")

    # Los registros de revistas que la configuración deja fuera (p. ej. recién excluidas) se quitan.
    if not limite and conjuntos:
        fuera = {r.get("revista_ruta", "") for r in registros.values()
                 if fuera_de_alcance(portal, r.get("revista_ruta", ""), conjuntos)}
        if fuera:
            quitados = [k for k, r in registros.items() if r.get("revista_ruta", "") in fuera]
            for k in quitados:
                del registros[k]
            for ruta in fuera:
                por_revista.pop(ruta, None)
            resumen["avisos"].append(f"Se quitaron {len(quitados)} registros de revistas que ya no se cosechan: "
                                     + ", ".join(sorted(fuera)))

    almacen.guardar(portal["id"], registros)
    resumen["total"] = sum(1 for r in registros.values() if not r.get("borrado"))
    resumen["estado"] = "ok" if not resumen["errores"] else "con errores"

    # La fecha del portal es informativa: la que decide qué se pide es la de cada revista.
    if not resumen["errores"] and not limite:
        estado_portal["ultima_cosecha"] = hoy
    estado_portal.update(ultimo_resultado=resumen["estado"], registros=resumen["total"])
    return resumen


def _guardar_muestra(almacen: Almacen, portal_id: str, ruta: str, error: Exception, resumen: dict) -> None:
    """Si el portal respondió algo inesperado, guarda su comienzo en datos/diagnostico/ para revisarlo."""
    muestra = getattr(error, "muestra", b"")
    if not muestra:
        return
    nombre = f"{portal_id}-{ruta}.txt" if ruta else f"{portal_id}.txt"
    ruta_archivo = almacen.guardar_diagnostico(nombre, muestra[:20000])
    resumen["avisos"].append(f"{ruta or 'portal'}: lo que respondió el portal quedó en "
                             f"datos/diagnostico/{ruta_archivo.name}")


# ---------------------------------------------------------------------- informe


def informe_cosecha(resumenes: list[dict], agente: str) -> str:
    ahora = configuracion.marca_de_hora()
    lineas = [f"# Informe de cosecha — {ahora}", "", f"Cosechador: `{agente}`", "",
              "| Portal | Estado | Revistas | Nuevos | Actualizados | Borrados | Total guardado |",
              "|---|---|---|---|---|---|---|"]
    for r in resumenes:
        lineas.append(f"| {r['id']} | {r['estado']} | {r['revistas']} | {r['nuevos']} | "
                      f"{r['actualizados']} | {r['borrados']} | {r['total']} |")
    detalles = [r for r in resumenes if r["avisos"] or r["errores"]]
    if detalles:
        lineas += ["", "## Observaciones", ""]
        for r in detalles:
            for a in r["avisos"]:
                lineas.append(f"- **{r['id']}**: {a}")
            for e in r["errores"]:
                lineas.append(f"- **{r['id']}** (error): {e}")
    return "\n".join(lineas) + "\n"


def informe_diagnostico(resultados: list[dict], agente: str) -> str:
    ahora = configuracion.marca_de_hora()
    lineas = [f"# Diagnóstico de portales — {ahora}", "", f"Cosechador: `{agente}`", "",
              "| Portal | Estado | Revistas a cosechar | Detalle |", "|---|---|---|---|"]
    for r in resultados:
        detalle = r["detalle"].replace("|", "/")
        lineas.append(f"| {r['id']} | {r['estado']} | {len(r['revistas'])} | {detalle} |")
    lineas += ["", "## Revistas por portal", ""]
    for r in resultados:
        if r["revistas"]:
            lineas.append(f"- **{r['id']}**: " + "; ".join(r["revistas"]))
        for a in r["avisos"]:
            lineas.append(f"- **{r['id']}** (aviso): {a}")
    return "\n".join(lineas) + "\n"


# ---------------------------------------------------------------------- programa


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Cosecha los portales OJS de «La ciencia en la ciudad».")
    p.add_argument("--diagnostico", action="store_true", help="prueba cada portal sin cosechar")
    p.add_argument("--solo", nargs="+", metavar="ID", help="cosecha solo estos portales (por id)")
    p.add_argument("--limite", type=int, help="detiene cada portal tras N registros (para pruebas)")
    p.add_argument("--completo", action="store_true", help="ignora la fecha de la última cosecha")
    p.add_argument("--proyecto", type=Path, help="ruta de proyecto.toml (por defecto config/proyecto.toml)")
    p.add_argument("--fuentes", type=Path, help="ruta de fuentes.toml (por defecto config/fuentes.toml)")
    args = p.parse_args(argv)

    try:
        proyecto, portales = configuracion.leer(args.proyecto, args.fuentes)
        configuracion.revisar_identificacion(proyecto)
    except configuracion.ConfiguracionIncompleta as e:
        print(f"Configuración incompleta: {e}", file=sys.stderr)
        return 2

    if args.solo:
        desconocidos = set(args.solo) - {x["id"] for x in portales}
        if desconocidos:
            print(f"No hay portales con id: {', '.join(sorted(desconocidos))}", file=sys.stderr)
            return 2
        portales = [x for x in portales if x["id"] in args.solo]
    else:
        portales = [x for x in portales if x["activo"]]

    agente, _ = configuracion.agente(proyecto)
    carpeta = Path(proyecto.get("cosecha", {}).get("carpeta_datos", "datos"))
    if not carpeta.is_absolute():
        carpeta = configuracion.RAIZ / carpeta
    almacen = Almacen(carpeta)

    if args.diagnostico:
        resultados = []
        for portal in portales:
            print(f"Diagnóstico: {portal['id']}", flush=True)
            r = diagnosticar(portal, proyecto)
            print(f"  → {r['estado']}: {r['detalle']}", flush=True)
            resultados.append(r)
        ruta = almacen.guardar_informe(informe_diagnostico(resultados, agente))
        print(f"\nInforme: {ruta}")
        return 0

    estado = almacen.estado()
    resumenes = []
    for portal in portales:
        print(f"Cosechando: {portal['id']} ({portal['institucion']})", flush=True)
        r = cosechar_portal(portal, proyecto, almacen, estado, args.completo, args.limite)
        print(f"  → {r['estado']}: {r['nuevos']} nuevos, {r['actualizados']} actualizados, "
              f"{r['borrados']} borrados, {r['total']} guardados", flush=True)
        resumenes.append(r)
        almacen.guardar_estado(estado)

    ruta = almacen.guardar_informe(informe_cosecha(resumenes, agente))
    print(f"\nInforme: {ruta}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
