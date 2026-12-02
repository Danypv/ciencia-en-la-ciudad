"""Pruebas de la indexación de las revistas (Publindex y Scopus según SCImago)."""

import shutil
import tempfile
import unittest
from pathlib import Path

from cosechador import indexacion
from herramientas import preparar_indexacion
from pruebas import indexacion_simulada


class PruebaIndexacion(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ciencia-indexacion-"))
        self.listas = indexacion.cargar(indexacion_simulada.escribir(self.tmp / "indexacion"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_issn(self):
        for texto in ("1234-5679", "12345679", "1234 5679", "ISSN 1234-5679"):
            self.assertEqual(indexacion.normalizar_issn(texto), "12345679")
        self.assertEqual(indexacion.normalizar_issn("2027-170x"), "2027170X")
        for texto in ("", "-", "123-456", "No tiene"):
            self.assertEqual(indexacion.normalizar_issn(texto), "")

    def test_cobertura(self):
        rangos = indexacion.cobertura("1998, 2001-2003, 2011-2025")
        self.assertEqual(rangos, [(1998, 1998), (2001, 2003), (2011, 2025)])
        self.assertEqual(indexacion.describir_cobertura(rangos), "1998, 2001–2003, 2011–2025")
        self.assertTrue(indexacion.en_cobertura(2002, rangos))
        self.assertFalse(indexacion.en_cobertura(2005, rangos))
        self.assertIsNone(indexacion.en_cobertura(None, rangos))
        self.assertIsNone(indexacion.en_cobertura(2020, indexacion.cobertura("")))

    def test_cruce_por_issn_y_epoca(self):
        ficha = lambda anio, issn="1234-5679": {"issn": [issn], "anio": anio}
        datos = self.listas.de_ficha(ficha(2021))
        self.assertEqual(datos["publindex"]["categoria"], "B")
        self.assertEqual(datos["scopus"]["cuartil"], "Q3")
        self.assertTrue(datos["scopus"]["al_publicarse"])
        self.assertEqual(self.listas.de_ficha(ficha(2015))["scopus"]["al_publicarse"], True)
        self.assertEqual(self.listas.de_ficha(ficha(2017))["scopus"]["al_publicarse"], False)   # hueco en la cobertura
        self.assertEqual(self.listas.de_ficha(ficha(2010))["scopus"]["al_publicarse"], False)   # antes de entrar
        self.assertIsNone(self.listas.de_ficha(ficha(2026))["scopus"]["al_publicarse"])         # la lista no llega aún
        self.assertIsNone(self.listas.de_ficha(ficha(None))["scopus"]["al_publicarse"])
        self.assertEqual(self.listas.de_ficha(ficha(2020, "2222-3333")), {
            "publindex": {"categoria": "Reconocida", "mecanismo": "Reconocimiento",
                          "fuente": "Minciencias, Publindex: convocatoria 999 de 2026", "etiqueta": "2026"}})
        self.assertEqual(self.listas.de_ficha(ficha(2020, "9999-9999")), {})

    def test_valores_del_filtro(self):
        self.assertEqual(indexacion.filtros(self.listas.de_ficha({"issn": ["1234-5679"], "anio": 2021})),
                         ["Scopus (hoy)", "Scopus Q3", "Scopus cuando se publicó", "Publindex (hoy)", "Publindex B"])
        self.assertNotIn("Scopus cuando se publicó",
                         indexacion.filtros(self.listas.de_ficha({"issn": ["1234-5679"], "anio": 2017})))
        self.assertEqual(indexacion.filtros({}), ["Sin Publindex ni Scopus"])

    def test_sin_listas(self):
        vacias = indexacion.cargar(self.tmp / "no-existe")
        self.assertFalse(vacias)
        self.assertEqual(vacias.de_ficha({"issn": ["1234-5679"], "anio": 2021}), {})


class PruebaPrepararIndexacion(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ciencia-preparar-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_csv_de_scimago(self):
        # Como lo baja scimagojr.com: punto y coma, coma decimal, ISSN sin guion y separados por coma.
        csv = self.tmp / "scimagojr.csv"
        csv.write_text(
            'Rank;Sourceid;Title;Type;Issn;Publisher;Open Access;Open Access Diamond;SJR;SJR Best Quartile;'
            'H index;Total Docs. (2025);Country;Region;Coverage;Categories;Areas\n'
            '1;10;Revista Colombiana;journal;"01234567, 2345678X";U. de Prueba;Yes;Yes;0,512;Q2;20;40;Colombia;'
            'Latin America;"2011, 2013-2025";Sociology (Q2); History (Q3);Social Sciences\n'
            '2;11;Coeditada en España;journal;"11112222";Editorial;No;No;0,300;Q3;5;10;Spain;Western Europe;'
            '2018-2025;Law (Q3);Social Sciences\n'
            '3;12;Ajena;journal;"33334444";Editorial;No;No;1,000;Q1;5;10;Spain;Western Europe;2000-2025;Law (Q1);x\n',
            encoding="utf-8")
        filas, edicion = preparar_indexacion.filas_scimago(csv, {"11112222"})
        self.assertEqual(edicion, "2025")
        self.assertEqual([f["titulo"] for f in filas], ["Revista Colombiana", "Coeditada en España"])
        self.assertEqual(filas[0]["issn"], "01234567;2345678X")
        self.assertEqual((filas[0]["sjr"], filas[0]["cuartil"], filas[0]["cobertura"]), ("0.512", "Q2", "2011, 2013-2025"))

    def test_revision_del_listado_de_publindex(self):
        fila = lambda n, cat="B", issn="1234-5679": {"numero": str(n), "titulo": "R", "issn_impreso": issn,
                                                     "issn_electronico": "-", "issn_l": "-", "editoras": "U",
                                                     "categoria": cat, "mecanismo": "x"}
        self.assertEqual(preparar_indexacion.revisar_publindex([fila(1), fila(2)]), [])
        problemas = preparar_indexacion.revisar_publindex([fila(1), fila(3, "Z"), fila(4, issn="-")])
        self.assertEqual(len(problemas), 3)
        self.assertIn("[2]", problemas[0])


if __name__ == "__main__":
    unittest.main()
