import unittest
from observatorio.autoria import indicadores_autoria

class TestAutoria(unittest.TestCase):
    def test_firmas(self):
        r=indicadores_autoria([{"anio":1912,"autores":[" Ana Pérez ","ANA PÉREZ"]},{"anio":1912,"autores":["Ana Pérez","Luis Gómez"]},{"autores":[" "]}])
        self.assertEqual(r["una_firma"],1)
        self.assertEqual(r["varias_firmas"],1)
        self.assertEqual(r["sin_dato"],1)
        self.assertEqual(r["por_anio"]["1912"]["varias_firmas"],1)
