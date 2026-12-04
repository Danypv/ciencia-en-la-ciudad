"""Generación experimental de conexiones; no modifica el índice público."""
import hashlib
import json
from pathlib import Path
from observatorio.conectado import Conectado

def identificador(clave):
    return hashlib.sha256(clave.encode("utf-8")).hexdigest()

def generar(fichas, destino, version, limite_documentos=100, limite=15, umbral=0.15, muestra=None, motor=None):
    destino=Path(destino)
    destino.mkdir(parents=True,exist_ok=True)
    motor=motor if motor is not None else Conectado(fichas)
    claves=sorted(motor.fichas)
    elegidas=sorted(muestra) if muestra is not None else claves if limite_documentos is None else claves[:limite_documentos]
    def ficha(k):
        f=motor.fichas[k]
        t=f.get("titulo") or {}
        return {"id":identificador(k),"titulo":t.get("es") or next(iter(t.values()),""),"anio":f.get("anio"),"revista":f.get("revista"),"institucion":f.get("institucion"),"url":f.get("url") or ("https://doi.org/"+f["doi"] if f.get("doi") else "")}
    for k in elegidas:
        id=identificador(k)
        ruta=destino/id[:2]
        ruta.mkdir(exist_ok=True)
        relacionados=[]
        for r in motor.relacionados(k,limite=limite,umbral=umbral):
            relacionados.append({**r,**ficha(r["id"])})
        d={"version_documental":version,"metodo":"tfidf-coseno-v1","origen":ficha(k),"relacionados":relacionados}
        (ruta/(id+".json")).write_text(json.dumps(d,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    informe={"version_documental":version,"universo":len(claves),"generados":len(elegidas),"limite":limite,"completo":len(elegidas)==len(claves)}
    (destino/"manifest.json").write_text(json.dumps(informe,ensure_ascii=False),encoding="utf-8")
    return informe
