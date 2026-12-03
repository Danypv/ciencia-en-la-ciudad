"""Benchmark reproducible de rendimiento; no mide relevancia semántica."""
import argparse
import json
import random
import resource
import statistics
import time
from pathlib import Path
from cosechador import configuracion, editorial
from cosechador.almacen import Almacen
from cosechador.construir_indice import publicables
from observatorio.conectado import Conectado

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--datos",type=Path,required=True)
    p.add_argument("--salida",type=Path,required=True)
    args=p.parse_args()
    _,portales=configuracion.leer()
    fichas=publicables(editorial.seleccionar(Almacen(args.datos).todos(),portales,editorial.cargar()))
    if not fichas: raise ValueError("Corpus vacío")
    t=time.perf_counter()
    motor=Conectado(fichas)
    construccion=time.perf_counter()-t
    rng=random.Random(2026)
    claves=sorted(motor.fichas)
    grupos={"sin_doi":[k for k in claves if not motor.fichas[k].get("doi")],
            "con_doi":[k for k in claves if motor.fichas[k].get("doi")],
            "historicas":[k for k in claves if str(motor.fichas[k].get("anio") or "").isdigit() and int(motor.fichas[k]["anio"])<1950]}
    informe={"publicaciones":len(claves),"segundos_construccion":construccion,"terminos":len(motor.postings),"grupos":{}}
    for nombre,grupo in grupos.items():
        tiempos=[]; cantidades=[]
        for k in rng.sample(grupo,min(30,len(grupo))):
            t=time.perf_counter()
            r=motor.relacionados(k)
            tiempos.append(time.perf_counter()-t);cantidades.append(len(r))
        informe["grupos"][nombre]={"universo":len(grupo),"muestra":len(tiempos),"mediana_segundos":statistics.median(tiempos) if tiempos else None,"max_segundos":max(tiempos,default=None),"sin_resultados":cantidades.count(0)}
    # Misma muestra para todos los umbrales; grupos pueden solaparse.
    grupos["solo_titulo"]=[k for k in claves if not any(motor.fichas[k].get("resumen",{}).values()) and not any(motor.fichas[k].get("palabras_clave",{}).values())]
    informe["calibracion"]={}
    ejemplos=[]
    for nombre,grupo in grupos.items():
        muestra=random.Random(2026).sample(grupo,min(30,len(grupo)))
        resultados={}
        for umbral in (0.10,0.15,0.20,0.25,0.30):
            cantidades=[]
            for k in muestra:
                r=motor.relacionados(k,umbral=umbral)
                cantidades.append(len(r))
                if umbral==0.20:
                    def breve(id):
                        f=motor.fichas[id]
                        return {"id":id,"titulo":f.get("titulo"),"anio":f.get("anio"),"url":f.get("url")}
                    ejemplos.append({"grupo":nombre,"origen":breve(k),"relaciones":[{**x,**breve(x["id"])} for x in r[:5]]})
            resultados[str(umbral)]={"muestra":len(muestra),"sin_conexiones":cantidades.count(0),"mediana_conexiones":statistics.median(cantidades) if cantidades else None,"total_conexiones":sum(cantidades)}
        informe["calibracion"][nombre]=resultados
    args.salida.parent.mkdir(parents=True,exist_ok=True)
    (args.salida.parent/"muestra_revision.json").write_text(json.dumps(ejemplos,ensure_ascii=False,indent=2),encoding="utf-8")
    import tempfile
    from observatorio.precalcular import generar
    from observatorio.conexiones_compactas import generar_compacto
    muestra=random.Random(2026).sample(claves,min(1000,len(claves)))
    with tempfile.TemporaryDirectory() as tmp:
        informe["almacenamiento"]={}
        for nombre,funcion in (("individual",generar),("compacto",generar_compacto)):
            destino=Path(tmp)/nombre
            inicio=time.perf_counter()
            funcion(fichas,destino,{"experimental":True},muestra=muestra,motor=motor,umbral=0.15)
            archivos=list(destino.rglob("*.json"))
            informe["almacenamiento"][nombre]={"muestra":len(muestra),"bytes":sum(p.stat().st_size for p in archivos),"archivos":len(archivos),"segundos":time.perf_counter()-inicio,"max_archivo_bytes":max((p.stat().st_size for p in archivos),default=0)}
    informe["memoria_pico_mib_linux"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    args.salida.parent.mkdir(parents=True,exist_ok=True)
    args.salida.write_text(json.dumps(informe,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(informe,ensure_ascii=False,indent=2))

if __name__=="__main__": main()
