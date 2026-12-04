import unittest
from observatorio.calidad import evaluar, issn_valido

class CalidadTest(unittest.TestCase):
    def test_issn(self):
        self.assertTrue(issn_valido("0378-5955"))
        self.assertTrue(issn_valido("2434-561X"))
        self.assertFalse(issn_valido("0378-5956"))

    def test_alertas_no_exclusion(self):
        fichas = [{"id":"1","anio":1912}, {"id":"2","doi":"incorrecto","url":"mal",
                  "issn":["0378-5956"],"fecha":"desconocida"}]
        r = evaluar(fichas)
        self.assertEqual(r["publicaciones_evaluadas"],2)
        self.assertEqual(r["con_alertas"],1)
        self.assertEqual(len(r["alertas"]),4)
        self.assertNotIn("doi", fichas[0])
