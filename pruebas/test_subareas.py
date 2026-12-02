"""Pruebas de las subáreas (Artes y humanidades → Filosofía, Teología, Historia…)."""

import tempfile
import unittest
from pathlib import Path

from cosechador import configuracion, subareas

REGLAS = configuracion.RAIZ / "config" / "subareas.toml"


class PruebaSubareas(unittest.TestCase):
    def setUp(self):
        self.s = subareas.cargar(REGLAS)

    def clas(self, revista="Otra revista", **oa):
        c = self.s.clasificar(oa, revista)
        return (c.area, c.subarea, c.origen)

    def test_por_subcampo_de_openalex(self):
        a = "Artes y humanidades"
        self.assertEqual(self.clas(area=a, subarea="Philosophy"), (a, "Filosofía", "openalex"))
        self.assertEqual(self.clas(area=a, subarea="History and Philosophy of Science"), (a, "Filosofía", "openalex"))
        self.assertEqual(self.clas(area=a, subarea="Religious studies"), (a, "Teología", "openalex"))
        self.assertEqual(self.clas(area=a, subarea="History"), (a, "Historia", "openalex"))
        self.assertEqual(self.clas(area=a, subarea="Literature and Literary Theory"), (a, "Literatura", "openalex"))
        self.assertEqual(self.clas(area=a, subarea="Music"), (a, "Música", "openalex"))
        self.assertEqual(self.clas(area=a, subarea="Visual Arts and Performing Arts"), (a, "Artes visuales y escénicas", "openalex"))
        self.assertEqual(self.clas(area=a, subarea="Classics"), (a, "Otras humanidades", "openalex"))

    def test_temas_que_cambian_de_subarea(self):
        a = "Artes y humanidades"
        self.assertEqual(self.clas(area=a, subarea="Philosophy", tema="Augustinian Studies and Theology"),
                         (a, "Teología", "openalex"))
        self.assertEqual(self.clas(area=a, subarea="Philosophy", tema="Phenomenology and Existential Philosophy"),
                         (a, "Filosofía", "openalex"))

    def test_otras_areas_sin_subarea(self):
        self.assertEqual(self.clas(area="Medicina", subarea="Cardiology"), ("Medicina", "", "openalex"))

    def test_respaldo_de_la_revista_solo_sin_openalex(self):
        a = "Artes y humanidades"
        self.assertEqual(self.clas("Estudios de Filosofía"), (a, "Filosofía", "revista"))
        self.assertEqual(self.clas("Cuestiones Teológicas"), (a, "Teología", "revista"))
        self.assertEqual(self.clas("Ricercare"), (a, "Música", "revista"))
        # Si OpenAlex sí tiene el artículo, manda OpenAlex aunque la revista esté en la tabla.
        self.assertEqual(self.clas("Cuestiones Teológicas", area="Ciencias sociales", subarea="Sociology and Political Science"),
                         ("Ciencias sociales", "", "openalex"))
        self.assertEqual(self.clas("Revista sin tabla"), ("", "", ""))

    def test_orden_y_archivo_ausente(self):
        self.assertEqual(self.s.orden("Artes y humanidades")[:3], ["Filosofía", "Teología", "Historia"])
        self.assertEqual(self.s.orden("Medicina"), [])
        with tempfile.TemporaryDirectory() as tmp:
            vacio = subareas.cargar(Path(tmp) / "no-existe.toml")
            self.assertEqual(vacio.clasificar({"area": "Artes y humanidades", "subarea": "Philosophy"}, "x").subarea, "")


if __name__ == "__main__":
    unittest.main()
