"""Prueba de la actualización semanal completa (cosecha → OpenAlex → índice → informe), sin internet."""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

from cosechador import actualizar  # noqa: E402
from pruebas import openalex_simulado, servidor_simulado  # noqa: E402

PROYECTO = """
[proyecto]
nombre = "La ciencia en la ciudad (pruebas)"
version = "0.0.0"
sitio = "https://laboratorio.test/ciencia-en-la-ciudad/"
contacto = "pruebas@laboratorio.test"

[cosecha]
pausa_segundos = 0
intentos = 2
espera_reintento_segundos = 0.01
tiempo_espera_segundos = 5
formato = "oai_dc"
carpeta_datos = "{datos}"

[sitio]
carpeta = "{sitio}"
"""

PORTAL = """
[[portal]]
id = "{id}"
institucion = "Institución {id}"
municipio = "Medellín"
oai = "{oai}"
"""


class PruebaActualizacionSemanal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.oai, cls.base_oai, _ = servidor_simulado.iniciar()
        cls.oa, cls.base_oa, _ = openalex_simulado.iniciar()

    @classmethod
    def tearDownClass(cls):
        for s in (cls.oai, cls.oa):
            s.shutdown()
            s.server_close()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ciencia-semanal-"))
        (self.tmp / "proyecto.toml").write_text(
            PROYECTO.format(datos=self.tmp / "datos", sitio=self.tmp / "sitio"), encoding="utf-8")
        self.salida, self.pagina = self.tmp / "github_output", self.tmp / "github_summary"
        self.entorno = mock.patch.dict(os.environ, {
            "OPENALEX_API_KEY": openalex_simulado.CLAVE, "OPENALEX_BASE": self.base_oa,
            "GITHUB_OUTPUT": str(self.salida), "GITHUB_STEP_SUMMARY": str(self.pagina)})
        self.entorno.start()

    def tearDown(self):
        self.entorno.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def correr(self, *portales):
        fuentes = self.tmp / "fuentes.toml"
        fuentes.write_text("".join(PORTAL.format(id=i, oai=oai) for i, oai in portales), encoding="utf-8")
        return actualizar.main(["--proyecto", str(self.tmp / "proyecto.toml"), "--fuentes", str(fuentes)])

    def oai_de(self, nombre):
        return f"{self.base_oai}/{nombre}/index.php/index/oai"

    def test_semana_normal_y_luego_otra_sin_novedades(self):
        self.assertEqual(self.correr(("normal", self.oai_de("normal"))), 0)
        informe = (self.tmp / "datos" / "informe.md").read_text(encoding="utf-8")
        self.assertIn("# Actualización semanal —", informe)
        self.assertIn("(hora de Colombia)", informe)
        self.assertIn("- Artículos nuevos esta vez: 13", informe)
        self.assertIn("encontrados", informe)  # se consultó OpenAlex
        self.assertNotIn("Alerta", informe)
        self.assertTrue((self.tmp / "sitio" / "pagefind" / "pagefind.js").exists())
        resumen = json.loads((self.tmp / "sitio" / "datos" / "resumen.json").read_text(encoding="utf-8"))
        self.assertEqual(resumen["publicaciones"], 13)
        self.assertGreater(resumen["en_openalex"], 0)
        self.assertEqual(len(list((self.tmp / "datos" / "informes").glob("*.md"))), 1)
        self.assertIn("Actualización semanal", self.pagina.read_text(encoding="utf-8"))
        self.assertFalse(self.salida.exists())  # sin alerta

        # La semana siguiente solo se pide lo nuevo (aquí, nada) y el índice queda igual.
        self.assertEqual(self.correr(("normal", self.oai_de("normal"))), 0)
        informe = (self.tmp / "datos" / "informe.md").read_text(encoding="utf-8")
        self.assertIn("- Artículos nuevos esta vez: 0", informe)
        resumen = json.loads((self.tmp / "sitio" / "datos" / "resumen.json").read_text(encoding="utf-8"))
        self.assertEqual(resumen["publicaciones"], 13)

    def test_alerta_si_fallan_mas_de_la_mitad_y_no_se_pierde_lo_guardado(self):
        self.correr(("normal", self.oai_de("normal")))
        # Ahora «normal» deja de responder y otro portal tampoco: lo ya cosechado sigue en el índice.
        self.assertEqual(self.correr(("normal", "http://127.0.0.1:9/caido/oai"),
                                     ("antibots", self.oai_de("antibots"))), 0)
        informe = (self.tmp / "datos" / "informe.md").read_text(encoding="utf-8")
        self.assertIn("**Alerta:** no respondieron 2 de 2 portales", informe)
        self.assertIn("alerta=no respondieron 2 de 2", self.salida.read_text(encoding="utf-8"))
        resumen = json.loads((self.tmp / "sitio" / "datos" / "resumen.json").read_text(encoding="utf-8"))
        self.assertEqual(resumen["publicaciones"], 13)

    def test_sin_clave_de_openalex(self):
        del os.environ["OPENALEX_API_KEY"]
        self.assertEqual(self.correr(("normal", self.oai_de("normal"))), 0)
        informe = (self.tmp / "datos" / "informe.md").read_text(encoding="utf-8")
        self.assertIn("No se consultó: falta la clave en OPENALEX_API_KEY", informe)

    def test_excepcion_inesperada_no_detiene_otras_fuentes(self):
        self.assertEqual(self.correr(("normal", self.oai_de("normal"))), 0)
        almacen = actualizar.Almacen(self.tmp / "datos")
        previos = almacen.cargar("normal")
        original = actualizar.cosechar.cosechar_portal
        visitados = []
        def simular(portal, proyecto, almacen, estado):
            visitados.append(portal["id"])
            if portal["id"] == "normal":
                almacen.guardar("normal", {})
                estado["normal"] = {"dañado": True}
                raise RuntimeError("fallo simulado")
            return original(portal, proyecto, almacen, estado)
        with mock.patch.object(actualizar.cosechar, "cosechar_portal", side_effect=simular):
            self.assertEqual(self.correr(("normal", self.oai_de("normal")),
                                         ("otro", self.oai_de("normal"))), 0)
        self.assertEqual(visitados, ["normal", "otro"])
        self.assertEqual(almacen.cargar("normal"), previos)
        self.assertNotIn("dañado", almacen.estado()["normal"])
        self.assertIn("error inesperado", (self.tmp / "datos" / "informe.md").read_text())

    def test_fallo_openalex_no_detiene_indice(self):
        with mock.patch.object(actualizar, "completar_con_openalex", side_effect=RuntimeError("fallo")):
            self.assertEqual(self.correr(("normal", self.oai_de("normal"))), 0)
        resumen = json.loads((self.tmp / "sitio" / "datos" / "resumen.json").read_text())
        self.assertEqual(resumen["publicaciones"], 13)
        self.assertIn("Enriquecimiento interrumpido", (self.tmp / "datos" / "informe.md").read_text())


if __name__ == "__main__":
    unittest.main()
