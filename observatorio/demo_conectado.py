import argparse
import random
import shutil
from pathlib import Path
from cosechador import configuracion, editorial
from cosechador.almacen import Almacen
from cosechador.construir_indice import publicables, clave_ficha
from observatorio.conexiones_compactas import generar_compacto
from observatorio.precalcular import identificador

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--datos",type=Path,required=True)
    p.add_argument("--salida",type=Path,required=True)
    p.add_argument("--version",required=True)
    args=p.parse_args()
    _,portales=configuracion.leer()
    fichas=publicables(editorial.seleccionar(Almacen(args.datos).todos(),portales,editorial.cargar()))
    claves=sorted(clave_ficha(f) for f in fichas)
    muestra=random.Random(2026).sample(claves,min(1000,len(claves)))
    args.salida.mkdir(parents=True,exist_ok=True)
    for nombre in ("conectado.html","conectado.css","conectado.js"):
        shutil.copyfile(Path("sitio")/nombre,args.salida/nombre)
    destino=args.salida/"datos"/"conexiones"
    informe=generar_compacto(fichas,destino,args.version,muestra=muestra)
    import json
    import html
    enlaces=[]
    for prefijo in informe["fragmentos_redes"]:
        redes=json.loads((destino/"redes"/(prefijo+".json")).read_text())["datos"]
        catalogo=json.loads((destino/"catalogo"/(prefijo+".json")).read_text())["datos"]
        for id in redes:
            enlaces.append((id,catalogo[id]["titulo"]))
    if not enlaces: raise ValueError("Muestra sin conexiones")
    seleccion=random.Random(2026).sample(enlaces,min(30,len(enlaces)))
    (args.salida/"index.html").write_text('<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Demostración experimental</title><link rel="stylesheet" href="conectado.css"><header><h1>Conocimiento conectado</h1><p>Muestra experimental, no corpus completo.</p></header><main><ul>'+''.join('<li><a href="conectado.html?id='+id+'">'+html.escape(titulo)+'</a></li>' for id,titulo in seleccion)+'</ul></main></html>',encoding="utf-8")
    print(json.dumps(informe,ensure_ascii=False))
if __name__=="__main__": main()
