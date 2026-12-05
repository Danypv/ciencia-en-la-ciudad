"""Caché local separada del corpus; evidencia sin validar nunca se publica."""
import json
import os
from pathlib import Path
from datetime import datetime, timezone, timedelta

class CacheAfiliaciones:
    def __init__(self, ruta):
        self.ruta=Path(ruta)
        self.datos=json.loads(self.ruta.read_text()) if self.ruta.exists() else {}
    @staticmethod
    def clave(f):
        return json.dumps([f["portal"],f["id"]],ensure_ascii=False,separators=(",",":"))
    def pendiente(self,f,ahora=None):
        anterior=self.datos.get(self.clave(f))
        if not anterior or anterior["url"]!=f["url"] or anterior.get("actualizado")!=f.get("actualizado"):
            return True
        ahora=ahora or datetime.now(timezone.utc)
        return ahora-datetime.fromisoformat(anterior["consultado"])>=timedelta(days=180)
    def guardar(self,f,evidencia):
        self.datos[self.clave(f)]={**evidencia,"actualizado":f.get("actualizado"),"verificado":False}
        self.ruta.parent.mkdir(parents=True,exist_ok=True)
        temporal=self.ruta.with_suffix(".tmp")
        temporal.write_text(json.dumps(self.datos,ensure_ascii=False,sort_keys=True),encoding="utf-8")
        os.replace(temporal,self.ruta)
