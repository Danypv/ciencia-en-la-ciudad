"""Coocurrencia de palabras clave declaradas, sin inferencia semántica."""
from collections import Counter, defaultdict
from itertools import combinations
import unicodedata

def normalizar(t):
    return " ".join(unicodedata.normalize("NFC",t).lower().split())

def construir_conceptos(fichas, limite=80):
    frecuencia=Counter()
    variantes=defaultdict(Counter)
    documentos=[]
    for f in fichas:
        originales=defaultdict(set)
        for lista in (f.get("palabras_clave") or {}).values():
            for t in lista:
                if isinstance(t,str) and normalizar(t):
                    originales[normalizar(t)].add(t)
        if not originales:
            continue
        documentos.append(set(originales))
        frecuencia.update(originales.keys())
        for k,vs in originales.items():
            variantes[k].update(vs)
    elegidos=set(sorted(frecuencia,key=lambda k:(-frecuencia[k],k))[:limite])
    pares=Counter()
    for doc in documentos:
        pares.update(combinations(sorted(doc & elegidos),2))
    return {"esquema":1,"total":len(fichas),"con_palabras_clave":len(documentos),
            "sin_palabras_clave":len(fichas)-len(documentos),"terminos_distintos":len(frecuencia),
            "limite_nodos":limite,"nodos":[{"id":k,"publicaciones":frecuencia[k],"variantes":dict(variantes[k])} for k in sorted(elegidos)],
            "enlaces":[{"a":a,"b":b,"publicaciones":n} for (a,b),n in sorted(pares.items())]}
