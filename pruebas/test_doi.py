import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from cosechador import doi
from cosechador.almacen import Almacen

TITULO = "Bienestar Psicológico en adolescentes: El rol del apoyo social y de la satisfacción de necesidades básicas"
DOI = "10.21615/cesp.6577"
F = dict(portal="ces", id="6577", doi="", titulo={"es": TITULO}, autores=["Cordero, Begoña"],
         anio=2024, issn=["2011-3080"], revista="Revista CES Psicología",
         url="https://revistas.ces.edu.co/index.php/psicologia/article/view/6577")
OBRA = {"type": "journal-article", "title": [TITULO], "ISSN": F["issn"], "DOI": DOI,
        "author": [{"family": "Cordero"}], "published": {"date-parts": [[2024]]}}
HTML = f"""<head><meta name="citation_title" content="{TITULO}">
<meta name="citation_author" content="Begoña Cordero">
<meta name="citation_date" content="2024/01/01">
<meta name="citation_issn" content="2011-3080">"""
META = f'<meta name="citation_doi" content="https://doi.org/{DOI}">'
PORTALES = [dict(id="ces", activo=True, oai="https://revistas.ces.edu.co/oai")]


class PruebaDOI(unittest.TestCase):
    def test_editorial(self):
        self.assertEqual(doi.desde_html(F, HTML + META), (DOI, "editorial"))
        self.assertEqual(doi.desde_html(F, HTML + "</head><body>" + META), ("", ""))
        self.assertEqual(doi.desde_html(F, HTML + META + META.replace("6577", "6578"))[1], "conflicto")

    def test_crossref(self):
        self.assertEqual(doi.desde_crossref(F, [OBRA]), (DOI, "crossref"))
        for cambio in [{"ISSN":["1234-5678"]}, {"author":[]}, {"title":["Otro"]},
                       {"published":{"date-parts":[[2018]]}}, {"type":"book"}]:
            self.assertFalse(doi.desde_crossref(F, [OBRA | cambio])[0])
        self.assertEqual(doi.desde_crossref(F, [OBRA, OBRA | {"DOI": "10.21615/otro"}])[1], "conflicto")

    def test_robots(self):
        c = doi.Cliente("bot", "contacto", 2)
        c.descargar = Mock(side_effect=["User-agent: *\nDisallow: /", '{"message":{"items":[]}}'])
        self.assertEqual(c.buscar(F, "revistas.ces.edu.co")[1], "sin_coincidencia")
        self.assertTrue(c.descargar.call_args.args[0].startswith("https://api.crossref.org/"))

    def test_persistencia(self):
        with tempfile.TemporaryDirectory() as d:
            a = Almacen(Path(d))
            a.guardar("ces", {"6577": F})
            c = Mock()
            c.buscar.return_value = DOI, "editorial"
            for _ in range(2):
                doi.completar(a, PORTALES, c, 5)
            self.assertEqual(c.buscar.call_count, 1)
            self.assertEqual(a.todos()[0]["doi"], DOI)
            self.assertFalse(a.todos(crudos=True)[0]["doi"])
            a.guardar("ces", {"6577": F | {"anio": 2023}})
            self.assertFalse(a.todos()[0]["doi"])
            a.guardar("ces", {"6577": F | {"doi": "10.1234/original"}})
            self.assertEqual(a.todos()[0]["doi"], "10.1234/original")

    def test_colision(self):
        fichas = [F.copy(), F | {"id":"otra"}]
        cache = {doi.clave(f):dict(doi=DOI, firma=doi.firma(f)) for f in fichas}
        self.assertFalse(any(f["doi"] for f in doi.aplicar(fichas, cache)))
        fichas[1]["doi"] = DOI
        self.assertFalse(doi.aplicar(fichas, cache)[0]["doi"])

    def test_error(self):
        with tempfile.TemporaryDirectory() as d:
            a = Almacen(Path(d))
            a.guardar("ces", {"6577": F})
            c = Mock()
            c.buscar.side_effect = TimeoutError
            self.assertIn("error", doi.completar(a, PORTALES, c, 1))
            self.assertFalse(a.todos()[0]["doi"])

    def test_suspension_crossref_no_marca_pendientes(self):
        with tempfile.TemporaryDirectory() as d:
            a = Almacen(Path(d))
            a.guardar("ces", {"1": F | {"id":"1"}, "2": F | {"id":"2"}})
            c = doi.Cliente("bot", "test@example.org", 0)
            def buscar(*args):
                c.suspendidos.add("api.crossref.org")
                raise OSError("HTTP 429")
            c.buscar = Mock(side_effect=buscar)
            self.assertIn("pendientes intactos", doi.completar(a, PORTALES, c, 10))
            self.assertEqual(c.buscar.call_count, 1)
            self.assertEqual(len(doi.leer(a.carpeta)), 1)
