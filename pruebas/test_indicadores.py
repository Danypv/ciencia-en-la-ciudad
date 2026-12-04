import unittest
from observatorio.indicadores import construir_indicadores

class IndicadoresTest(unittest.TestCase):
    def test_catalogo(self):
        base = {"portal":"p","revista_ruta":"r","revista":"Revista","institucion":"Editora","issn":["1234-5678"]}
        fichas = [{**base,"anio":1912}, {**base,"anio":2020,"doi":"10.1234/x","revista":"Nuevo nombre"},
                  {**base,"portal":"q","institucion":"Otra","anio":None}]
        r = construir_indicadores(fichas)
        self.assertEqual(r["total"],3)
        self.assertEqual(len(r["revistas"]),2)
        self.assertEqual(r["revistas"][0]["publicaciones"],2)
        self.assertEqual(r["revistas"][0]["primer_anio_observado"],1912)
        self.assertEqual(r["revistas"][0]["ultimo_anio_observado"],2020)
        self.assertEqual(len(r["revistas"][0]["nombres"]),2)
        self.assertEqual(r["instituciones_editoras"]["Editora"]["revistas"],1)
        self.assertEqual(sum(i["publicaciones"] for i in r["instituciones_editoras"].values()),3)
        self.assertIsNone(r["revistas"][1]["primer_anio_observado"])
