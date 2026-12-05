import unittest
from observatorio.afiliaciones_editoriales import extraer

class TestAfiliacionesEditoriales(unittest.TestCase):
    def test_sin_doi(self):
        r=extraer('<meta name="citation_author_institution" content="Sin autor"><meta name="citation_author" content="Ana"><meta name="citation_author_institution" content="Universidad A"><meta name="citation_author_institution" content="Universidad A"><meta name="citation_author" content="Luis">')
        self.assertEqual(r["afiliaciones_sin_autor"],["Sin autor"])
        self.assertEqual(r["autores"][0]["afiliaciones_declaradas"],["Universidad A"])
        self.assertEqual(r["autores"][1]["afiliaciones_declaradas"],[])
    def test_no_inferir(self):
        self.assertEqual(extraer('<meta name="citation_author" content="Ana">')["autores"][0]["afiliaciones_declaradas"],[])
