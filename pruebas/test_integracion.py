import unittest
from observatorio.integracion import comparar

class IntegracionTest(unittest.TestCase):
    def test_union(self):
        a={"portal":"p","id":"1","revista":"R","titulo":{"es":"Historia"},"anio":1912,"fecha":"1912","autores":["A"]}
        b={**a,"id":"2","titulo":{"es":"Otro texto"},"anio":2020,"fecha":"2020"}
        r=comparar([a],[a,b])
        self.assertEqual(r["total_unico_segun_selector"],2)
        self.assertEqual(r["claves_repetidas"],1)
        self.assertEqual(r["incremento_neto"],1)
        self.assertEqual(r["indicadores"]["total"],2)
