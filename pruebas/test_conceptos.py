import unittest
from observatorio.conceptos import construir_conceptos

class ConceptosTest(unittest.TestCase):
    def test_documentos(self):
        r=construir_conceptos([
            {"anio":1912,"palabras_clave":{"es":["Ética"," ética ","Educación"]}},
            {"doi":"10.1/x","palabras_clave":{"es":["ÉTICA","Educación"],"en":["Ethics"]}},
            {"anio":1920}])
        self.assertEqual(r["total"],3)
        self.assertEqual(r["con_palabras_clave"],2)
        self.assertEqual(r["sin_palabras_clave"],1)
        self.assertEqual(next(n for n in r["nodos"] if n["id"]=="ética")["publicaciones"],2)
        self.assertEqual(next(e for e in r["enlaces"] if e["a"]=="educación" and e["b"]=="ética")["publicaciones"],2)
