import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from datetime import datetime, timezone, timedelta
from observatorio.cache_afiliaciones import CacheAfiliaciones

class TestCacheAfiliaciones(unittest.TestCase):
    def test_persistencia(self):
        with TemporaryDirectory() as d:
            ruta=Path(d)/"cache.json"
            f={"portal":"p","id":"1","url":"https://example.org/1","actualizado":"2026-01-01"}
            c=CacheAfiliaciones(ruta)
            self.assertTrue(c.pendiente(f))
            ahora=datetime.now(timezone.utc)
            c.guardar(f,{"url":f["url"],"consultado":ahora.isoformat(),"verificado":True})
            c=CacheAfiliaciones(ruta)
            self.assertFalse(c.pendiente(f,ahora))
            self.assertFalse(c.datos[c.clave(f)]["verificado"])
            self.assertTrue(c.pendiente(f,ahora+timedelta(days=180)))
            self.assertTrue(c.pendiente({**f,"actualizado":"2026-02-01"},ahora))
            self.assertTrue(c.pendiente({**f,"portal":"q"},ahora))
