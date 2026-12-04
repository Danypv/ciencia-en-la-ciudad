"""Compara resultados exactos y tiempos en el mismo proceso y corpus."""
import argparse
import subprocess
import random
import time
import statistics
import json
from pathlib import Path
from cosechador import configuracion, editorial
from cosechador.almacen import Almacen
from cosechador.construir_indice import publicables
from observatorio.conectado import Conectado

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--datos",type=Path,required=True)
    args=p.parse_args()
    anterior={}
    exec(compile(subprocess.check_output(["git","show","225fe9a15355c801893b043b3b8cafd50ab22fa4:observatorio/conectado.py"]),"<anterior>","exec"),anterior)
    _,portales=configuracion.leer()
    fichas=publicables(editorial.seleccionar(Almacen(args.datos).todos(),portales,editorial.cargar()))
    motor=Conectado(fichas)
    claves=sorted(motor.fichas)
    rng=random.Random(2026)
    muestra=set(rng.sample(claves,min(300,len(claves))))
    for grupo in ([k for k in claves if not motor.fichas[k].get("doi")],[k for k in claves if (motor.fichas[k].get("anio") or 9999)<1950]):
        muestra.update(rng.sample(grupo,min(50,len(grupo))))
    tiempos=[[],[]]
    viejo=anterior["Conectado"].relacionados
    for i,k in enumerate(sorted(muestra)):
        resultados=[None,None]
        funciones=[lambda:viejo(motor,k,umbral=.15),lambda:motor.relacionados(k,umbral=.15)]
        for j in (range(2) if i%2==0 else (1,0)):
            inicio=time.perf_counter()
            resultados[j]=funciones[j]()
            tiempos[j].append(time.perf_counter()-inicio)
        if resultados[0]!=resultados[1]: raise AssertionError("Resultados distintos: "+k)
    from observatorio.conectado_disperso import preparar,candidatos,verificar
    inicio=time.perf_counter()
    ks,matriz=preparar(motor)
    preparacion=time.perf_counter()-inicio
    origenes=sorted(muestra)
    inicio=time.perf_counter()
    dispersos={k:verificar(motor,k,cs) for k,cs in candidatos(motor,ks,matriz,origenes)}
    tiempo_disperso=time.perf_counter()-inicio
    for k in origenes:
        if dispersos[k]!=motor.relacionados(k,umbral=.15): raise AssertionError("Diferencia dispersa: "+k)
    print(json.dumps({"preparacion_dispersa":preparacion,"segundos_disperso":tiempo_disperso,"equivalencia_dispersa":True}))
    print(json.dumps({"corpus":len(claves),"muestra":len(muestra),"resultados_identicos":True,"segundos_anterior":sum(tiempos[0]),"segundos_optimizado":sum(tiempos[1]),"medianas":[statistics.median(t) for t in tiempos]},indent=2))
if __name__=="__main__":main()
