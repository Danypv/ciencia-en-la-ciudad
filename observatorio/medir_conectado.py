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
    informe["memoria_pico_mib_linux"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    args.salida.parent.mkdir(parents=True,exist_ok=True)
    args.salida.write_text(json.dumps(informe,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(informe,ensure_ascii=False,indent=2))

if __name__=="__main__": main()
