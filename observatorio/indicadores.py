"""Indicadores descriptivos del corpus editorial, sin rankings."""
from collections import Counter, defaultdict
import hashlib
import json

def construir_indicadores(fichas):
    revistas = {}
    instituciones = defaultdict(lambda: {"publicaciones": 0, "por_anio": Counter(), "revistas": set()})
    for f in fichas:
        portal = f.get("portal", "")
        ruta = f.get("revista_ruta", "")
        nombre = f.get("revista", "")
        clave = (portal, ruta or nombre)
        institucion = f.get("institucion") or "Sin dato"
        anio = str(f.get("anio") or "sin dato")
        r = revistas.setdefault(clave, {"portal": portal, "ruta": ruta,
            "nombres": set(), "instituciones_editoras": set(), "issn": set(),
            "publicaciones": 0, "por_anio": Counter()})
        r["nombres"].add(nombre)
        r["instituciones_editoras"].add(institucion)
        issn = f.get("issn") or []
        r["issn"].update([issn] if isinstance(issn, str) else issn)
        r["publicaciones"] += 1
        r["por_anio"][anio] += 1
        i = instituciones[institucion]
        i["publicaciones"] += 1
        i["por_anio"][anio] += 1
        i["revistas"].add(clave)
    catalogo = []
    for clave, r in sorted(revistas.items()):
        r["id"] = hashlib.sha256(json.dumps(clave, ensure_ascii=False).encode()).hexdigest()
        for campo in ("nombres", "instituciones_editoras", "issn"):
            r[campo] = sorted(r[campo])
        anios = sorted(int(a) for a in r["por_anio"] if a.isdigit())
        r["primer_anio_observado"] = anios[0] if anios else None
        r["ultimo_anio_observado"] = anios[-1] if anios else None
        catalogo.append(r)
    for i in instituciones.values():
        i["revistas"] = len(i["revistas"])
    return {"esquema": 1, "unidad": "publicaciones del corpus editorial observado",
            "total": len(fichas), "revistas": catalogo,
            "instituciones_editoras": dict(sorted(instituciones.items()))}
