"""Participación institucional observada, no producción total ni ranking."""
from collections import Counter
from cosechador.construir_indice import clave_ficha

def indicadores_afiliacion(fichas, oa):
    instituciones = {}
    pares = Counter()
    coincidencias = con_afiliacion = 0
    for ficha in fichas:
        datos = oa.get(clave_ficha(ficha), {})
        coincidencias += bool(datos)
        ids = {}
        for autor in datos.get("afiliaciones", []):
            for inst in autor.get("instituciones", []):
                clave = inst.get("openalex_id") or inst.get("ror")
                if clave:
                    ids[clave] = inst
        if ids:
            con_afiliacion += 1
        for clave, inst in ids.items():
            fila = instituciones.setdefault(clave, {"id": clave, "nombre": inst.get("nombre", ""),
                "ror": inst.get("ror", ""), "pais": inst.get("pais", ""), "publicaciones": 0})
            fila["publicaciones"] += 1
        claves = sorted(ids)
        for i, a in enumerate(claves):
            for b in claves[i+1:]:
                pares[a,b] += 1
    return {"esquema": 1, "fuente": "OpenAlex", "total_corpus": len(fichas),
            "coincidencias_openalex": coincidencias, "con_afiliacion_identificada": con_afiliacion,
            "sin_afiliacion_identificada": len(fichas)-con_afiliacion,
            "cobertura_porcentaje": round(100*con_afiliacion/len(fichas),2) if fichas else None,
            "instituciones": sorted(instituciones.values(), key=lambda x:x["id"]),
            "coapariciones": [{"a": a, "b": b, "publicaciones": n} for (a,b),n in sorted(pares.items())]}
