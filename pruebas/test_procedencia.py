import unittest
from observatorio.procedencia import construir_procedencia

class TestProcedencia(unittest.TestCase):
    def test_cobertura_y_paises_no_excluyentes(self):
        fichas=[{"portal":"p","id":"1","institucion":"Editora"},{"portal":"p","id":"2","institucion":"Editora"}]
        a={"openalex_id":"A","pais":"CO","nombre":"A"}
        b={"openalex_id":"B","pais":"MX","nombre":"B"}
        oa={"p/1":{"afiliaciones":[{"instituciones":[a,b]},{"instituciones":[a]}]}}
        r=construir_procedencia(fichas,oa)
        p=r["global"]
        self.assertEqual(p["paises"],{"CO":1,"MX":1})
        self.assertEqual(p["con_afiliacion_identificada"],1)
        self.assertEqual(p["sin_afiliacion_identificada"],1)
        self.assertEqual(p["colaboracion_internacional_observada"],1)
        self.assertEqual(p["coapariciones"][0]["publicaciones"],1)
        self.assertEqual(r["editoras"]["Editora"],p)

    def test_distinguir_coautoria(self):
        f={"portal":"p","id":"1","institucion":"Editora"}
        a={"openalex_id":"A","pais":"CO"}
        b={"openalex_id":"B","pais":"MX"}
        oa={"p/1":{"afiliaciones":[{"autor_openalex_id":"X","instituciones":[a,b]}]}}
        p=construir_procedencia([f],oa)["global"]
        self.assertEqual(p["colaboracion_internacional_observada"],1)
        self.assertEqual(p["coautoria_internacional_identificada"],0)
        oa["p/1"]["afiliaciones"].append({"autor_openalex_id":"Y","instituciones":[b]})
        p=construir_procedencia([f],oa)["global"]
        self.assertEqual(p["coautoria_internacional_identificada"],1)
