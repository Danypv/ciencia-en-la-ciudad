import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from cosechador import doi, doi_independiente
from cosechador.almacen import Almacen
from pruebas.test_doi import F, DOI, PORTALES


class Independiente(unittest.TestCase):
    def test_acepta_lote_sin_colision(self):
        with tempfile.TemporaryDirectory() as d:
            a = Almacen(Path(d) / "datos")
            a.guardar("ces", {"1": F})
            c = Mock()
            c.buscar.return_value = DOI, "editorial"
            informe = Path(d) / "informe.json"
            self.assertEqual(doi_independiente.ejecutar(a, PORTALES, c, 1, 30, informe), 0)
            self.assertTrue(json.loads(informe.read_text())["apto_estructural"])
            self.assertEqual(a.todos()[0]["doi"], DOI)
            self.assertEqual(a.todos(crudos=True)[0]["doi"], "")

    def test_rechaza_colision_y_restaura_cache(self):
        with tempfile.TemporaryDirectory() as d:
            a = Almacen(Path(d) / "datos")
            otra = F | {"id":"otra"}
            a.guardar("ces", {"1": F, "2": otra})
            previo = {doi.clave(F):dict(doi=DOI, fuente="editorial", fecha="2026-12-21", firma=doi.firma(F))}
            doi.guardar_cache(a.carpeta, previo)
            c = Mock()
            c.buscar.return_value = DOI, "crossref"
            informe = Path(d) / "informe.json"
            self.assertEqual(doi_independiente.ejecutar(a, PORTALES, c, 2, 30, informe), 1)
            self.assertEqual(doi.leer(a.carpeta), previo)
            self.assertFalse(json.loads(informe.read_text())["apto_estructural"])
