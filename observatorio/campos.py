"""Clasificaciones del índice, sin excluir documentos no clasificados."""
from collections import Counter, defaultdict
from cosechador.construir_indice import clave_ficha

def construir_campos(fichas, areas):
    grupos=defaultdict(lambda: {"total":0,"por_anio":Counter(),"subareas":Counter(),"origen":Counter()})
    cruces=defaultdict(lambda: defaultdict(lambda: defaultdict(Counter)))
    sin_area=0
    for f in fichas:
        c=areas.get(clave_ficha(f))
        if not c or not c.area:
            sin_area+=1
            continue
        cruces[f.get("institucion","")][c.area][c.subarea or ""][str(f.get("anio") or "sin dato")]+=1
        g=grupos[c.area]
        g["total"]+=1
        g["por_anio"][str(f.get("anio") or "sin dato")]+=1
        g["subareas"][c.subarea or "Sin subárea identificada"]+=1
        g["origen"][c.origen or "Sin procedencia identificada"]+=1
    return {"total":len(fichas),"sin_area":sin_area,"clasificadas":len(fichas)-sin_area,
            "areas":dict(sorted(grupos.items())), "por_institucion":{i:{a:dict(s) for a,s in d.items()} for i,d in cruces.items()}}
