"""Lee config/proyecto.toml y config/fuentes.toml y revisa que estén completos."""

from __future__ import annotations

import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VALORES_DE_EJEMPLO = ("ejemplo.org", "escribe-aqui")

# Las fechas que leen las personas (informes, «actualizado el…» de la página) van en hora de
# Colombia: UTC−5 todo el año, sin horario de verano. Los datos internos siguen en UTC.
HORA_COLOMBIA = timezone(timedelta(hours=-5), "hora de Colombia")


def ahora() -> datetime:
    return datetime.now(HORA_COLOMBIA)


def marca_de_hora() -> str:
    """«2026-11-30 21:14 (hora de Colombia)», para los encabezados de los informes."""
    return f"{ahora():%Y-%m-%d %H:%M} (hora de Colombia)"


class ConfiguracionIncompleta(Exception):
    pass


def leer(ruta_proyecto: Path | None = None, ruta_fuentes: Path | None = None) -> tuple[dict, list[dict]]:
    ruta_proyecto = Path(ruta_proyecto or RAIZ / "config" / "proyecto.toml")
    ruta_fuentes = Path(ruta_fuentes or RAIZ / "config" / "fuentes.toml")
    with open(ruta_proyecto, "rb") as f:
        proyecto = tomllib.load(f)
    with open(ruta_fuentes, "rb") as f:
        portales = tomllib.load(f).get("portal", [])

    ids = [p["id"] for p in portales]
    repetidos = {i for i in ids if ids.count(i) > 1}
    if repetidos:
        raise ConfiguracionIncompleta(f"Hay portales con el mismo id: {', '.join(sorted(repetidos))}")

    for p in portales:
        p.setdefault("activo", True)
        p.setdefault("modo", "todo")
        p.setdefault("sets", [])
        p.setdefault("excluir", [])
        p.setdefault("alternativas", [])
        p.setdefault("nota", "")
        if p["modo"] not in ("todo", "sets"):
            raise ConfiguracionIncompleta(f"Portal {p['id']}: modo debe ser «todo» o «sets».")
    return proyecto, portales


def revisar_identificacion(proyecto: dict) -> None:
    """El cosechador no sale a la red si el sitio o el correo de contacto siguen de ejemplo."""
    datos = proyecto.get("proyecto", {})
    faltan = [campo for campo in ("sitio", "contacto")
              if not datos.get(campo) or any(v in datos[campo] for v in VALORES_DE_EJEMPLO)]
    if "@" not in datos.get("contacto", ""):
        faltan.append("contacto")
    if faltan:
        raise ConfiguracionIncompleta(
            "Antes de cosechar, escribe en config/proyecto.toml un valor real para: "
            + ", ".join(sorted(set(faltan)))
            + ". Con esos datos el cosechador se presenta ante cada portal."
        )


def agente(proyecto: dict) -> tuple[str, str]:
    """(User-Agent completo, nombre corto para robots.txt)."""
    datos = proyecto["proyecto"]
    nombre = "LaCienciaEnLaCiudad"
    completo = f"{nombre}/{datos.get('version', '0.1')} (+{datos['sitio']}; {datos['contacto']})"
    return completo, nombre
