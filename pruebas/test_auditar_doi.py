import unittest
from cosechador import auditar_doi, doi
from pruebas.test_doi import F, DOI


def r(f, ident=DOI, fuente="editorial"):
    return dict(doi=ident, firma=doi.firma(f), fuente=fuente, fecha="2026-12-21")


class AuditoriaDOI(unittest.TestCase):
    def test_propuesta_y_muestra(self):
        k = doi.clave(F)
        a = auditar_doi.auditar([F], {}, {k: r(F)})
        self.assertTrue(a["apto_estructural"])
        self.assertEqual(a["propuestas_aplicables"], 1)
        self.assertEqual(a["muestra"][0]["doi"], DOI)
        self.assertIsNone(a["precision"])
        self.assertFalse(F["doi"])

    def test_regresion_colision(self):
        otra = F | {"id": "otra"}
        inicial = {doi.clave(F): r(F)}
        candidato = inicial | {doi.clave(otra): r(otra)}
        a = auditar_doi.auditar([F, otra], inicial, candidato)
        self.assertFalse(a["apto_estructural"])
        self.assertEqual(a["regresiones"][0]["clave"], doi.clave(F))
        self.assertEqual(len(a["omitidos"]), 1)

    def test_firma_obsoleta(self):
        a = auditar_doi.auditar([F], {}, {doi.clave(F): r(F | {"anio": 2020})})
        self.assertFalse(a["apto_estructural"])
        self.assertEqual(a["propuestas_aplicables"], 0)

    def test_colision_nativa(self):
        otra = F | {"id":"otra", "doi": DOI}
        a = auditar_doi.auditar([F, otra], {}, {doi.clave(F): r(F)})
        self.assertFalse(a["apto_estructural"])
        self.assertEqual(a["doi_antes"], a["doi_despues"])

    def test_muestra_estratificada_reproducible(self):
        fichas = [F | {"id": str(i)} for i in range(8)]
        cach = {doi.clave(f): r(f, "10.21615/test" + str(i), "editorial" if i < 4 else "crossref")
                for i, f in enumerate(fichas)}
        a = auditar_doi.auditar(fichas, {}, cach, 2)
        b = auditar_doi.auditar(fichas[::-1], {}, cach, 2)
        self.assertEqual(a["muestra"], b["muestra"])
        self.assertEqual(len(a["muestra"]), 4)
        self.assertEqual(a["propuestas_aplicables"], 8)
        self.assertEqual(auditar_doi.celda_segura("=1+1"), "'=1+1")
