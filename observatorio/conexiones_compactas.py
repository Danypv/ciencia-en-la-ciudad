"""Formato experimental fragmentado, sin dependencia del DOI."""
import json
from pathlib import Path
from observatorio.conectado import Conectado
from cosechador.normalizar import enlace_contexto_ojs
from observatorio.precalcular import identificador

def generar_compacto(fichas,destino,version,limite_documentos=100,umbral=0.15, muestra=None, motor=None, disperso=False):
    destino=Path(destino)
    destino.mkdir(parents=True,exist_ok=True)
    motor=motor if motor is not None else Conectado(fichas)
    claves=sorted(motor.fichas)
    ids={k:identificador(k) for k in claves}
    catalogo={}
    redes={}
    elegidas=sorted(muestra) if muestra is not None else claves if limite_documentos is None else claves[:limite_documentos]
    def registrar(k):
        i=ids[k]
        f=motor.fichas[k]
        t=f.get("titulo") or {}
        catalogo.setdefault(i[:2],{})[i]={"titulo":t.get("es") or next(iter(t.values()),""),"anio":f.get("anio"),"revista":f.get("revista"),"institucion":f.get("institucion"),"url":enlace_contexto_ojs(f.get("url") or "", f.get("revista_ruta","")) or ("https://doi.org/"+f["doi"] if f.get("doi") else "")}
    if disperso:
        from observatorio.conectado_disperso import preparar,candidatos,verificar
        ks,matriz=preparar(motor)
        resultados=((k,verificar(motor,k,cs,umbral)) for k,cs in candidatos(motor,ks,matriz,elegidas,umbral=umbral))
    else:
        resultados=((k,motor.relacionados(k,umbral=umbral)) for k in elegidas)
    for k,relaciones in resultados:
        i=ids[k]
        if not relaciones: continue
        registrar(k)
        for r in relaciones: registrar(r["id"])
        redes.setdefault(i[:2],{})[i]=[[ids[r["id"]],r["similitud"],r["terminos_compartidos"]] for r in relaciones]
    def guardar(ruta,d):
        ruta.parent.mkdir(parents=True,exist_ok=True)
        ruta.write_text(json.dumps(d,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    for tipo,grupos in (("catalogo",catalogo),("redes",redes)):
        for prefijo,d in grupos.items():
            guardar(destino/tipo/(prefijo+".json"),{"version_documental":version,"datos":d})
    for prefijo,d in redes.items():
        guardar(destino/"disponibilidad"/(prefijo+".json"),{"version_documental":version,"ids":sorted(d)})
    informe={"esquema":1,"disponibilidad":True,"version_documental":version,"metodo":"tfidf-coseno-v1","umbral":umbral,"maximo":15,"universo":len(claves),"evaluadas":len(elegidas),"con_conexiones":sum(map(len,redes.values())),"completo":len(elegidas)==len(claves),"fragmentos_redes":sorted(redes),"fragmentos_catalogo":sorted(catalogo),"bytes":sum(p.stat().st_size for p in destino.rglob("*.json") if p.name!="manifest.json")}
    guardar(destino/"manifest.json",informe)
    return informe
