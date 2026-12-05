"""Afiliaciones observadas por publicación; no nacionalidad ni producción total."""
from collections import Counter, defaultdict
from observatorio.afiliaciones import indicadores_afiliacion

def construir_procedencia(fichas, oa):
    from cosechador.construir_indice import clave_ficha
    grupos = defaultdict(list)
    for f in fichas:
        grupos[f.get("institucion") or "Sin dato editorial"].append(f)
    def perfil(fs):
        base = indicadores_afiliacion(fs, oa)
        paises = Counter()
        internacional = conocidos = 0
        for f in fs:
            datos = oa.get(clave_ficha(f), {})
            pp = {i.get("pais").upper() for a in datos.get("afiliaciones", [])
                  for i in a.get("instituciones", []) if i.get("pais")}
            paises.update(pp)
            conocidos += bool(pp)
            internacional += len(pp) > 1
        base.update(paises=dict(sorted(paises.items())), con_pais_identificado=conocidos,
                    sin_pais_identificado=len(fs)-conocidos,
                    colaboracion_internacional_observada=internacional)
        return base
    return {"esquema": 1, "global": perfil(fichas),
            "editoras": {k: perfil(v) for k,v in sorted(grupos.items())}}
