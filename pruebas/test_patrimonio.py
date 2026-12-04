import unittest
from cosechador.construir_indice import publicables, clave_ficha, enlace, texto_buscable
from observatorio.indicadores import construir_indicadores
from observatorio.afiliaciones import indicadores_afiliacion

class PatrimonioTest(unittest.TestCase):
    def test_inclusion_sin_doi(self):
        base = {"portal":"p","revista_ruta":"r","revista":"Revista","institucion":"Editora",
                "autores":["Autora"],"tipo":["article"],"idioma":"es"}
        antigua = {**base,"id":"1","titulo":{"es":"Historia regional"},"anio":1912,
                   "fecha":"1912-01-01","url":"https://example.org/1"}
        moderna = {**base,"id":"2","titulo":{"es":"Investigación regional"},"anio":2020,
                   "fecha":"2020-01-01","doi":"10.1234/x","url":"https://example.org/2"}
        fichas = publicables([antigua, moderna])
        self.assertEqual(len(fichas),2)
        self.assertIn("Historia regional",texto_buscable(antigua))
        self.assertEqual(enlace(antigua),antigua["url"])
        self.assertNotEqual(clave_ficha(antigua),clave_ficha(moderna))
        r = construir_indicadores(fichas)
        self.assertEqual(r["instituciones_editoras"]["Editora"]["por_anio"],{"1912":1,"2020":1})
        inst = {"openalex_id":"I1","nombre":"Institución"}
        oa = {clave_ficha(moderna):{"afiliaciones":[{"instituciones":[inst]},{"instituciones":[inst]}]}}
        a = indicadores_afiliacion(fichas,oa)
        self.assertEqual(a["total_corpus"],2)
        self.assertEqual(a["sin_afiliacion_identificada"],1)
        self.assertEqual(a["instituciones"][0]["publicaciones"],1)
        self.assertEqual(a["cobertura_porcentaje"],50)
