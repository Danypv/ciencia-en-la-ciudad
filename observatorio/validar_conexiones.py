import json
import argparse
from pathlib import Path

def validar(base):
    base=Path(base)
    m=json.loads((base/"manifest.json").read_text())
    grupos={}
    for tipo in ("catalogo","redes"):
        todos={}
        for prefijo in m["fragmentos_"+tipo]:
            f=json.loads((base/tipo/(prefijo+".json")).read_text())
            if f["version_documental"]!=m["version_documental"]: raise ValueError("Versiones incompatibles")
            for id,dato in f["datos"].items():
                if len(id)!=64 or not id.startswith(prefijo) or id in todos: raise ValueError("Identificador inválido o duplicado")
                todos[id]=dato
        grupos[tipo]=todos
    catalogo,redes=grupos["catalogo"],grupos["redes"]
    if len(redes)!=m["con_conexiones"]: raise ValueError("Total de redes inconsistente")
    if m.get("disponibilidad"):
        disponibles=set()
        for prefijo in m["fragmentos_redes"]:
            f=json.loads((base/"disponibilidad"/(prefijo+".json")).read_text())
            ids=f["ids"]
            if f["version_documental"]!=m["version_documental"] or len(ids)!=len(set(ids)) or any(not i.startswith(prefijo) for i in ids):
                raise ValueError("Disponibilidad inválida")
            disponibles.update(ids)
        if disponibles!=set(redes): raise ValueError("Disponibilidad y redes inconsistentes")
    total=0
    for id,relaciones in redes.items():
        if id not in catalogo or not 1<=len(relaciones)<=15: raise ValueError("Red inválida")
        vistos=set()
        for destino,score,terminos in relaciones:
            if destino==id or destino not in catalogo or destino in vistos: raise ValueError("Referencia inválida")
            if not m["umbral"]<=score<=1.000001 or len(terminos)<2: raise ValueError("Evidencia inválida")
            vistos.add(destino)
            total+=1
    return {"redes":len(redes),"documentos_catalogo":len(catalogo),"relaciones":total,"version":m["version_documental"]}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("base")
    print(json.dumps(validar(p.parse_args().base),ensure_ascii=False))
