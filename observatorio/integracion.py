"""Integración de solo lectura; la base tiene prioridad ante claves repetidas."""
import argparse
import json
from pathlib import Path
from collections import Counter
from cosechador import configuracion, editorial
from cosechador.almacen import Almacen
from cosechador.construir_indice import publicables, clave_ficha
from observatorio.indicadores import construir_indicadores

def comparar(base, nuevos):
    base = publicables(base)
    nuevos = publicables(nuevos)
    claves = {clave_ficha(f) for f in base}
    candidatos = [f for f in nuevos if clave_ficha(f) not in claves]
    # El selector existente ordena por portal; detectar también sustituciones de representantes.
    unidos = publicables(base + candidatos)
    finales = {clave_ficha(f) for f in unidos}
    perdidos = claves - finales
    agregados = finales - claves
    return {"base":len(base),"experimental":len(nuevos),"claves_repetidas":len(nuevos)-len(candidatos),
            "total_unico_segun_selector":len(unidos),"incremento_neto":len(unidos)-len(base),
            "representantes_base_ausentes":sorted(perdidos),"nuevas_claves":len(agregados),
            "indicadores":construir_indicadores(unidos)}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",type=Path,required=True)
    p.add_argument("--experimental",type=Path,required=True)
    p.add_argument("--salida",type=Path,required=True)
    a=p.parse_args()
    _, portales=configuracion.leer()
    reglas=editorial.cargar()
    def leer(ruta):
        return editorial.seleccionar(Almacen(ruta).todos(),portales,reglas)
    r=comparar(leer(a.base),leer(a.experimental))
    a.salida.parent.mkdir(parents=True,exist_ok=True)
    a.salida.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in r.items() if k!="indicadores"},ensure_ascii=False))
if __name__=="__main__":
    main()
