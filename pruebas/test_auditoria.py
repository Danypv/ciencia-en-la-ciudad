import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from cosechador.almacen import Almacen
from observatorio.auditoria import presente, perfil, auditar

class AuditoriaTest(unittest.TestCase):
    def test_vacios_anidados(self):
        self.assertFalse(presente({"es": [" ", ""]}))
        self.assertTrue(presente({"es": ["ética"]}))
        self.assertIsNone(perfil([], {})["campos"]["doi"]["porcentaje"])

    def test_corpus(self):
        with TemporaryDirectory() as tmp:
            datos = Path(tmp)
            a = Almacen(datos)
            f = {"portal":"p","id":"1","revista":"R","revista_ruta":"r",
                 "titulo":{"es":"Ética"},"autores":["A"],"anio":2020,
                 "doi":"10.1234/test","fecha":"2020","institucion":"I"}
            a.guardar("p", {"1":f, "2":{**f,"id":"2"}, "3":{**f,"id":"3","borrado":True}})
            r = auditar(datos,[{"id":"p","institucion":"I"}],{})
            self.assertEqual(r["universo"]["cosechados"],3)
            self.assertEqual(r["universo"]["publicables"],1)
            self.assertEqual(r["universo"]["descartes"]["duplicados"],1)
            self.assertEqual(r["global"]["campos"]["resumen"]["ausentes"],1)
            self.assertEqual(r["global"]["campos"]["doi"]["porcentaje"],100)
            self.assertEqual(len(r["archivos"][0]["sha256"]),64)
