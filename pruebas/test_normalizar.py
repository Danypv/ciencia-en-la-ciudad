"""Pruebas de la conversión de un registro oai_dc en la ficha común y de la selección del índice."""

import unittest
import xml.etree.ElementTree as ET
from collections import Counter

from cosechador.construir_indice import clave_de_fecha, publicables
from cosechador.normalizar import NORMALIZADOR, RegistroIncompleto, datos_de_fuente, ficha, idioma_corto, limpiar, limpiar_doi

PORTAL = {"id": "prueba", "institucion": "Universidad de Prueba", "municipio": "Medellín"}
CONJUNTOS = {"rev-a": "Revista de Prueba A", "rev-a:ART": "Artículos"}

REGISTRO = """<record xmlns="http://www.openarchives.org/OAI/2.0/">
<header><identifier>oai:prueba:article/7</identifier><datestamp>2024-06-01T10:00:00Z</datestamp>
<setSpec>rev-a:ART</setSpec></header>
<metadata><oai_dc:dc xmlns:oai_dc="http://www.openarchives.org/OAI/2.0/oai_dc/"
 xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:title xml:lang="es-ES">Calidad del aire en Medellín</dc:title>
<dc:title xml:lang="en-US">Air quality in Medellín</dc:title>
<dc:creator>Pérez, Ana</dc:creator>
<dc:creator>Gómez, Luis</dc:creator>
<dc:creator>Pérez, Ana</dc:creator>
<dc:subject xml:lang="es-ES">calidad del aire; PM2.5; salud</dc:subject>
<dc:subject xml:lang="en-US">air quality</dc:subject>
<dc:description xml:lang="es-ES">&lt;p&gt;Un resumen &amp;amp; con &lt;em&gt;HTML&lt;/em&gt;.&lt;/p&gt;</dc:description>
<dc:date>2024-05-30</dc:date>
<dc:type>info:eu-repo/semantics/article</dc:type>
<dc:identifier>https://revistas.prueba.co/index.php/rev-a/article/view/7</dc:identifier>
<dc:identifier>https://doi.org/10.12345/ABC.2024.7.</dc:identifier>
<dc:source xml:lang="es-ES">Revista de Prueba A; Vol. 5 Núm. 2 (2024): Ciudad y ambiente; 15-30</dc:source>
<dc:source>1234-567X</dc:source>
<dc:language>spa</dc:language>
<dc:relation>https://revistas.prueba.co/index.php/rev-a/article/view/7/20</dc:relation>
<dc:rights xml:lang="es-ES">Derechos de autor 2024</dc:rights>
<dc:rights xml:lang="es-ES">https://creativecommons.org/licenses/by-nc-sa/4.0</dc:rights>
</oai_dc:dc></metadata></record>"""


class PruebaNormalizar(unittest.TestCase):
    def setUp(self):
        self.f = ficha(ET.fromstring(REGISTRO), PORTAL, CONJUNTOS)

    def test_identidad_y_procedencia(self):
        self.assertEqual(self.f["id"], "oai:prueba:article/7")
        self.assertEqual(self.f["institucion"], "Universidad de Prueba")
        self.assertEqual(self.f["revista_ruta"], "rev-a")
        self.assertEqual(self.f["revista"], "Revista de Prueba A")
        self.assertEqual(self.f["seccion"], "Artículos")
        self.assertFalse(self.f["borrado"])

    def test_textos_por_idioma(self):
        self.assertEqual(self.f["titulo"], {"es": "Calidad del aire en Medellín", "en": "Air quality in Medellín"})
        self.assertEqual(self.f["resumen"]["es"], "Un resumen & con HTML .")
        self.assertEqual(self.f["palabras_clave"]["es"], ["calidad del aire", "PM2.5", "salud"])
        self.assertEqual(self.f["palabras_clave"]["en"], ["air quality"])

    def test_autores_sin_repetir(self):
        self.assertEqual(self.f["autores"], ["Pérez, Ana", "Gómez, Luis"])

    def test_identificadores(self):
        self.assertEqual(self.f["doi"], "10.12345/abc.2024.7")
        self.assertEqual(self.f["url"], "https://revistas.prueba.co/index.php/rev-a/article/view/7")
        self.assertEqual(self.f["archivos"], ["https://revistas.prueba.co/index.php/rev-a/article/view/7/20"])
        self.assertEqual(self.f["issn"], ["1234-567X"])

    def test_fecha_idioma_licencia(self):
        self.assertEqual(self.f["anio"], 2024)
        self.assertEqual(self.f["idioma"], "es")
        self.assertEqual(self.f["licencia"], "https://creativecommons.org/licenses/by-nc-sa/4.0")
        self.assertEqual(self.f["fuente"], "Revista de Prueba A; Vol. 5 Núm. 2 (2024): Ciudad y ambiente; 15-30")

    def test_volumen_numero_paginas(self):
        self.assertEqual((self.f["volumen"], self.f["numero"], self.f["paginas"]), ("5", "2", "15-30"))
        casos = {
            "Revista Facultad de Ingeniería; No. 105 (2022): October-December; 9-18": ("", "105", "9-18"),
            "Co-herencia; Vol. 21 No. 40 (2024): Musicology": ("21", "40", ""),
            "Iatreia; Vol. 37 Núm. 2 (2024); e1234": ("37", "2", "e1234"),
            "Revista; v. 12 n. 3 (2019); pp. 101–120": ("12", "3", "101-120"),
            "Revista sin más datos": ("", "", ""),
        }
        for fuente, esperado in casos.items():
            with self.subTest(fuente):
                d = datos_de_fuente(fuente)
                self.assertEqual((d["volumen"], d["numero"], d["paginas"]), esperado)

    def test_registro_borrado(self):
        borrado = ET.fromstring(
            '<record xmlns="http://www.openarchives.org/OAI/2.0/"><header status="deleted">'
            "<identifier>oai:prueba:article/9</identifier><datestamp>2025-01-01</datestamp>"
            "<setSpec>rev-a:ART</setSpec></header></record>")
        f = ficha(borrado, PORTAL, CONJUNTOS)
        self.assertTrue(f["borrado"])
        self.assertEqual(f["revista_ruta"], "rev-a")

    def test_metadatos_ausentes_no_son_borrado(self):
        registro = ET.fromstring(REGISTRO)
        registro.remove(registro.find("{http://www.openarchives.org/OAI/2.0/}metadata"))
        with self.assertRaises(RegistroIncompleto):
            ficha(registro, PORTAL, CONJUNTOS)

    def test_utilidades(self):
        self.assertEqual(idioma_corto("es_ES"), "es")
        self.assertEqual(idioma_corto("spa"), "es")
        self.assertEqual(idioma_corto("en-US"), "en")
        self.assertEqual(idioma_corto(None), "")
        self.assertEqual(limpiar("  <b>Hola</b>&nbsp;mundo "), "Hola mundo")
        self.assertEqual(limpiar("con p<0.05 y p>0.01"), "con p<0.05 y p>0.01")

    def test_version_del_normalizador(self):
        self.assertEqual(self.f["normalizador"], NORMALIZADOR)


class PruebaDOI(unittest.TestCase):
    def test_el_doi_de_una_referencia_no_es_el_del_articulo(self):
        # Como en la Revista CEA (ITM): sin DOI en dc:identifier y con las referencias en dc:relation.
        registro = REGISTRO.replace("<dc:identifier>https://doi.org/10.12345/ABC.2024.7.</dc:identifier>", "").replace(
            "<dc:relation>", "<dc:relation>/*ref*/Ajzen, I. (1991). The theory of planned behavior. "
            "https://doi.org/10.1016/0749-5978(91)90020-T</dc:relation><dc:relation>", 1)
        f = ficha(ET.fromstring(registro), PORTAL, CONJUNTOS)
        self.assertEqual(f["doi"], "")
        self.assertEqual(f["archivos"], ["https://revistas.prueba.co/index.php/rev-a/article/view/7/20"])

    def test_doi_mal_escritos_en_los_portales(self):
        casos = {
            "10.17230//ecos.2018.47.1": "10.17230/ecos.2018.47.1",
            "https://doi.org/10.17230/10.17230/map.v4.i7.01": "10.17230/map.v4.i7.01",
            "https://doi.org/10.1080/01425692.2012.692049?casa_token=abc%3Adef": "10.1080/01425692.2012.692049",
            "10.59169/pentaciencias.v5i6.884ç": "10.59169/pentaciencias.v5i6.884",
            "(10.1016/s0185-1918(15)72138-0).": "10.1016/s0185-1918(15)72138-0",
            "https://doi.org/10.15446/DYNA.V84N200.55663": "10.15446/dyna.v84n200.55663",
            "10.1016/j": "",
            "sin doi": "",
        }
        for entrada, esperado in casos.items():
            with self.subTest(entrada):
                self.assertEqual(limpiar_doi(entrada), esperado)


class PruebaSeleccionDelIndice(unittest.TestCase):
    def f(self, n, titulo, doi="", fecha="2024-06-30", numero="1", autor="Pérez, Ana", seccion="Artículos"):
        return {"id": f"oai:x:{n}", "portal": "x", "revista": "Revista X", "titulo": {"es": titulo},
                "autores": [autor] if autor else [], "doi": doi, "fecha": fecha, "anio": int(fecha[:4]),
                "volumen": "5", "numero": numero, "seccion": seccion, "borrado": False}

    def test_editoriales_de_cada_numero_preliminares_y_duplicados(self):
        fichas = [
            self.f(1, "Editorial", numero="1", autor=""),
            self.f(2, "Editorial", numero="2", fecha="2024-12-30", autor=""),   # otro número: otro texto
            self.f(3, "Créditos", autor=""),                                    # material preliminar
            self.f(4, "Número completo", seccion="Revista completa", autor=""),
            self.f(5, "Evaluadores de 2024", seccion="Evaluadores", autor=""),  # por la sección
            self.f(6, "Calidad del aire", doi="10.1/a"),
            self.f(7, "Calidad del aire", doi="10.1/a"),                       # mismo DOI
            self.f(8, "Movilidad en ladera"),
            self.f(9, "Movilidad en ladera"),                                  # el mismo texto dos veces
            self.f(10, "Movilidad en ladera", numero="2"),                     # mismo título, otro número
        ]
        cuenta = Counter()
        ids = [f["id"] for f in publicables(fichas, cuenta)]
        self.assertEqual(ids, ["oai:x:1", "oai:x:10", "oai:x:2", "oai:x:6", "oai:x:8"])
        self.assertEqual(cuenta, Counter(preliminares=3, duplicados=2))

    def test_clave_de_fecha_para_ordenar(self):
        self.assertEqual(clave_de_fecha({"anio": 2024, "fecha": "2024-05-30"}), 20240530)
        self.assertEqual(clave_de_fecha({"anio": 2024, "fecha": "2024"}), 20240000)
        self.assertEqual(clave_de_fecha({"anio": 2024, "fecha": "mayo de 2024"}), 20240000)
        self.assertIsNone(clave_de_fecha({"anio": None, "fecha": ""}))


if __name__ == "__main__":
    unittest.main()
