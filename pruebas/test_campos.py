import unittest
from types import SimpleNamespace
from observatorio.campos import construir_campos

class CamposTest(unittest.TestCase):
    def test_cobertura(self):
        fichas=[{"portal":"p","id":"1","anio":1912},{"portal":"p","id":"2","anio":2020}]
        areas={"p/1":SimpleNamespace(area="Artes y humanidades",subarea="Historia",origen="revista")}
        r=construir_campos(fichas,areas)
        self.assertEqual(r["total"],2)
        self.assertEqual(r["sin_area"],1)
        self.assertEqual(r["areas"]["Artes y humanidades"]["por_anio"]["1912"],1)
