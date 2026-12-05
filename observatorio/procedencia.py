"""Afiliaciones observadas por publicación; no nacionalidad ni producción total."""
from collections import Counter, defaultdict
from observatorio.afiliaciones import indicadores_afiliacion
from observatorio.autoria import indicadores_autoria

def construir_procedencia(fichas, oa):
    from cosechador.construir_indice import clave_ficha
    grupos = defaultdict(list)
    for f in fichas:
        grupos[f.get("institucion") or "Sin dato editorial"].append(f)
    def perfil(fs):
        base = indicadores_afiliacion(fs, oa)
        paises = Counter()
        internacional = conocidos = coautoria = coautoria_internacional = 0
        for f in fs:
            datos = oa.get(clave_ficha(f), {})
            pp = {i.get("pais").upper() for a in datos.get("afiliaciones", [])
                  for i in a.get("instituciones", []) if i.get("pais")}
            autores = [a for a in datos.get("afiliaciones", []) if a.get("autor_openalex_id")]
            pares_autores = [(a,b) for i,a in enumerate(autores) for b in autores[i+1:]
                             if a["autor_openalex_id"] != b["autor_openalex_id"]]
            def distintos(a,b,campo):
                return any(x.get(campo) and y.get(campo) and x[campo]!=y[campo]
                           for x in a.get("instituciones",[]) for y in b.get("instituciones",[]))
            coautoria += any(distintos(a,b,"openalex_id") for a,b in pares_autores)
            coautoria_internacional += any(distintos(a,b,"pais") for a,b in pares_autores)
            paises.update(pp)
            conocidos += bool(pp)
            internacional += len(pp) > 1
        base.update(paises=dict(sorted(paises.items())), con_pais_identificado=conocidos,
                    sin_pais_identificado=len(fs)-conocidos,
                    colaboracion_internacional_observada=internacional,
                    coautoria_interinstitucional_identificada=coautoria,
                    coautoria_internacional_identificada=coautoria_internacional)
        base['autoria']=indicadores_autoria(fs)
        return base
    return {"esquema": 1, "global": perfil(fichas),
            "editoras": {k: perfil(v) for k,v in sorted(grupos.items())}}
