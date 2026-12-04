import argparse,json,time,resource
from pathlib import Path
from cosechador import configuracion,editorial
from cosechador.almacen import Almacen
from cosechador.construir_indice import publicables
from observatorio.conexiones_compactas import generar_compacto

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--datos",type=Path,required=True)
    p.add_argument("--salida",type=Path,required=True)
    p.add_argument("--version",required=True)
    a=p.parse_args()
    _,portales=configuracion.leer()
    fichas=publicables(editorial.seleccionar(Almacen(a.datos).todos(),portales,editorial.cargar()))
    inicio=time.perf_counter()
    informe=generar_compacto(fichas,a.salida,a.version,limite_documentos=None,disperso=True)
    assert informe["completo"] and informe["evaluadas"]==len(fichas)
    informe["segundos"]=time.perf_counter()-inicio
    informe["rss_mib"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
    print(json.dumps(informe,ensure_ascii=False))
if __name__=="__main__": main()
