"""Piloto de solo lectura: máximo diez artículos sin DOI por portal accesible."""
import json
import argparse
from observatorio.cache_afiliaciones import CacheAfiliaciones
from datetime import datetime, timezone
import random
import time
import urllib.request
import urllib.error
import urllib.robotparser
from urllib.parse import urlsplit
from collections import defaultdict
from pathlib import Path
from cosechador.configuracion import leer, agente, revisar_identificacion
from cosechador.almacen import Almacen
from observatorio.afiliaciones_editoriales import extraer

class SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cache',default='cache-editorial/afiliaciones.json')
    args=parser.parse_args()
    cache=CacheAfiliaciones(args.cache)
    proyecto, portales=leer()
    revisar_identificacion(proyecto)
    ua,nombre=agente(proyecto)
    opener=urllib.request.build_opener(SinRedireccion())
    grupos=defaultdict(list)
    for f in Almacen(Path("datos")).todos():
        if not f.get("borrado") and not f.get("doi") and f.get("url") and cache.pendiente(f):
            grupos[f["portal"]].append(f)
    rng=random.Random(2026)
    informe=[]
    evidencia=[]
    accesibles={"unal","ces","itm","iue","ucn","unaula","eafit","iudigital"}
    robots={}
    detenidos=set()
    def pedir(url, limite):
        time.sleep(3)
        with opener.open(urllib.request.Request(url,headers={"User-Agent":ua}),timeout=15) as r:
            contenido=r.read(limite+1)
            if len(contenido)>limite:
                raise ValueError("Respuesta demasiado grande")
            return contenido.decode(r.headers.get_content_charset() or "utf-8",errors="replace")
    for portal in portales:
        fs=grupos.get(portal["id"],[])
        if not portal.get("activo") or not fs or portal["id"] not in accesibles:
            continue
        host=urlsplit(portal["oai"] if "oai" in portal else portal.get("endpoint","")).hostname
        for f in rng.sample(sorted(fs,key=lambda x:x["id"]),min(10,len(fs))):
            u=urlsplit(f["url"])
            fila={"portal":portal["id"],"estado":"omitido","con_afiliacion":False}
            informe.append(fila)
            if u.scheme not in ("http","https") or not host or u.hostname!=host or u.username or u.password or u.netloc in detenidos:
                continue
            origen=f"{u.scheme}://{u.netloc}"
            try:
                if origen not in robots:
                    rp=urllib.robotparser.RobotFileParser()
                    try:
                        rp.parse(pedir(origen+"/robots.txt",262144).splitlines())
                    except urllib.error.HTTPError as e:
                        if e.code!=404: raise
                        rp.parse([])
                    robots[origen]=rp
                if not robots[origen].can_fetch(nombre,f["url"]):
                    fila["estado"]="robots";continue
                d=extraer(pedir(f["url"],2097152))
                evidencia.append({"portal":f["portal"],"id":f["id"],"url":f["url"],"consultado":datetime.now(timezone.utc).isoformat(),"metadatos":d,"verificado":False})
                cache.guardar(f,evidencia[-1])
                fila.update(estado="leido",con_afiliacion=bool(d["afiliaciones_sin_autor"] or any(a["afiliaciones_declaradas"] for a in d["autores"])))
            except Exception as e:
                fila["estado"]=f"error_{getattr(e,'code',type(e).__name__)}"
                detenidos.add(u.netloc)
    Path("evidencia-afiliaciones.json").write_text(json.dumps(evidencia,ensure_ascii=False,indent=2))
    print(json.dumps(informe,ensure_ascii=False))
    Path("piloto-afiliaciones.json").write_text(json.dumps(informe,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
