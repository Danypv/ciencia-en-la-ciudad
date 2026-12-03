"""Validaciones obligatorias de los componentes derivados del corpus."""
import json
import hashlib
from pathlib import Path

def validar(datos):
    datos=Path(datos)
    def leer(n): return json.loads((datos/n).read_text(encoding="utf-8"))
    r=leer("resumen.json"); o=leer("observatorio.json"); c=leer("conceptos.json")
    n=r["publicaciones"]; v=r["version_documental"]
    def exigir(condicion,mensaje):
        if not condicion: raise ValueError(mensaje)
    exigir(v["publicaciones"]==n,"Versión y resumen difieren")
    for nombre,d in (("observatorio",o),("conceptos",c)):
        exigir(d["version_documental"]==v,nombre+": versión diferente")
        exigir(d["total"]==n,nombre+": total diferente")
    exigir(sum(i["publicaciones"] for i in o["instituciones_editoras"].values())==n,"Total institucional incoherente")
    exigir(sum(i["publicaciones"] for i in o["revistas"])==n,"Total de revistas incoherente")
    for i in o["instituciones_editoras"].values():
        exigir(sum(i["por_anio"].values())==i["publicaciones"],"Serie institucional incoherente")
    campos=o["campos"]
    exigir(campos["total"]==n and campos["clasificadas"]+campos["sin_area"]==n,"Cobertura disciplinar incoherente")
    exigir(sum(a["total"] for a in campos["areas"].values())==campos["clasificadas"],"Total de áreas incoherente")
    exigir(c["con_palabras_clave"]+c["sin_palabras_clave"]==n,"Cobertura de palabras clave incoherente")
    nodos={a["id"]:a["publicaciones"] for a in c["nodos"]}
    exigir(len(nodos)==len(c["nodos"]),"Nodos duplicados")
    for e in c["enlaces"]:
        exigir(e["a"]!=e["b"] and e["a"] in nodos and e["b"] in nodos and 0<e["publicaciones"]<=min(nodos[e["a"]],nodos[e["b"]]),"Conexión conceptual inválida")
    exigir(hashlib.sha256((datos/"facetas.json").read_bytes()).hexdigest()==v["facetas_sha256"],"Facetas modificadas")
    return {"version_documental":v,"publicaciones":n,"estado":"validado","componentes":["resumen","observatorio","campos","conceptos","facetas"]}
