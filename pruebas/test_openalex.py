"""
Pruebas del enriquecimiento con OpenAlex contra un servidor simulado: consulta por lotes,
caché, reconsulta, clave equivocada, cupo agotado, procedencia de los autores e índice.
"""

import gzip
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

from cosechador import cosechar, openalex  # noqa: E402
from cosechador.almacen import Almacen  # noqa: E402
from cosechador.construir_indice import construir  # noqa: E402
from pruebas import openalex_simulado, servidor_simulado  # noqa: E402

PROYECTO = {
    "proyecto": {"nombre": "pruebas", "version": "0.0.0",
                 "sitio": "https://laboratorio.test/", "contacto": "pruebas@laboratorio.test"},
    "cosecha": {"pausa_segundos": 0, "intentos": 2, "espera_reintento_segundos": 0.01,
                "tiempo_espera_segundos": 5, "formato": "oai_dc"},
}
AGENTE = "LaCienciaEnLaCiudad/0.0.0 (+https://laboratorio.test/; pruebas@laboratorio.test)"


def portal(nombre, base):
    return {"id": nombre, "institucion": f"Institución {nombre}", "municipio": "Medellín",
            "oai": f"{base}/{nombre}/index.php/index/oai", "alternativas": [], "activo": True,
            "modo": "todo", "sets": [], "excluir": [], "nota": ""}


class PruebaOpenAlex(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Una sola cosecha del servidor OAI simulado, que se copia para cada prueba.
        cls.plantilla = Path(tempfile.mkdtemp())
        servidor, base, _ = servidor_simulado.iniciar()
        almacen = Almacen(cls.plantilla / "datos")
        for nombre in ("normal", "copia"):
            cosechar.cosechar_portal(portal(nombre, base), PROYECTO, almacen, {})
        servidor.shutdown()
        servidor.server_close()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.plantilla)

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(self.plantilla / "datos", self.tmp / "datos")
        self.servidores = []

    def tearDown(self):
        for s in self.servidores:
            s.shutdown()
            s.server_close()
        shutil.rmtree(self.tmp)

    def cliente(self, clave=openalex_simulado.CLAVE, cupo=None):
        servidor, base, datos = openalex_simulado.iniciar(cupo=cupo)
        self.servidores.append(servidor)
        return openalex.ClienteOpenAlex(clave, AGENTE, base, pausa=0, intentos=2), datos

    def cache(self):
        return openalex.CacheOpenAlex(self.tmp / "datos")

    def ficha(self, n):
        return {"doi": f"10.99999/prueba.{n}"}

    # ---------------------------------------------------------------- consulta

    def test_consulta_por_lotes_con_clave_e_identificacion(self):
        cliente, datos = self.cliente()
        r = openalex.enriquecer(self.tmp / "datos", cliente)
        self.assertEqual(r["dois"], 13)  # 13 artículos de «normal»; «copia» repite un DOI
        self.assertEqual((r["encontrados"], r["no_encontrados"]), (11, 2))
        self.assertEqual(r["aviso"], "")
        # Una consulta para los 13 DOI y otra para las instituciones: dos en total.
        self.assertEqual([p["ruta"] for p in datos["peticiones"]], ["/works", "/institutions"])
        self.assertTrue(all(p["q"]["api_key"] == openalex_simulado.CLAVE for p in datos["peticiones"]))
        self.assertTrue(all(p["agente"] == AGENTE for p in datos["peticiones"]))
        self.assertIn("select", datos["peticiones"][0]["q"])
        self.assertLess(r["costo_estimado_usd"], 0.001)

    def test_la_clave_no_queda_en_los_datos(self):
        cliente, _ = self.cliente()
        openalex.enriquecer(self.tmp / "datos", cliente)
        for ruta in (self.tmp / "datos" / "openalex").glob("*.gz"):
            with gzip.open(ruta, "rt", encoding="utf-8") as f:
                self.assertNotIn(openalex_simulado.CLAVE, f.read())

    def test_segunda_ejecucion_usa_la_cache(self):
        cliente, _ = self.cliente()
        openalex.enriquecer(self.tmp / "datos", cliente)
        cliente2, datos2 = self.cliente()
        r = openalex.enriquecer(self.tmp / "datos", cliente2)
        self.assertEqual((r["pendientes"], len(datos2["peticiones"])), (0, 0))

    def test_reconsulta_los_datos_viejos(self):
        cliente, _ = self.cliente()
        openalex.enriquecer(self.tmp / "datos", cliente)
        cache = self.cache()
        for entrada in cache.obras.values():
            entrada["consultado"] = "2020-01-01"
        cache.guardar()
        cliente2, datos2 = self.cliente()
        r = openalex.enriquecer(self.tmp / "datos", cliente2, reconsultar_dias=30)
        self.assertEqual(r["pendientes"], 13)
        self.assertEqual(datos2["peticiones"][0]["ruta"], "/works")

    def test_clave_equivocada(self):
        cliente, _ = self.cliente(clave="otra")
        r = openalex.enriquecer(self.tmp / "datos", cliente)
        self.assertIn("rechazó la clave", r["aviso"])
        self.assertEqual(r["encontrados"], 0)

    def test_cupo_agotado_guarda_lo_consultado(self):
        cliente, _ = self.cliente(cupo=1)  # la segunda consulta (instituciones) recibe 429
        r = openalex.enriquecer(self.tmp / "datos", cliente)
        self.assertIn("cupo", r["aviso"])
        self.assertEqual(r["encontrados"], 11)
        self.assertEqual(len(self.cache().obras), 13)

    def test_un_doi_que_rompe_el_lote_no_detiene_la_consulta(self):
        # Como en la cosecha real: un DOI mal escrito hacía que OpenAlex respondiera 400 al lote entero.
        Almacen(self.tmp / "datos").guardar("extra", {"oai:extra:1": {
            "id": "oai:extra:1", "portal": "extra", "doi": "10.99999/prueba.rompe:", "borrado": False}})
        cliente, datos = self.cliente()
        r = openalex.enriquecer(self.tmp / "datos", cliente)
        self.assertEqual(r["aviso"], "")
        self.assertEqual((r["encontrados"], r["no_encontrados"], r["rechazados"]), (11, 2, 1))
        self.assertEqual(r["consultados"], r["pendientes"])
        self.assertTrue(self.cache().obras["10.99999/prueba.rompe:"]["rechazado"])
        self.assertIn("rechazados por mal escritos", openalex.describir(r))

    def test_la_obra_de_otro_articulo_no_se_une(self):
        cliente, _ = self.cliente()
        openalex.enriquecer(self.tmp / "datos", cliente)
        cache = self.cache()
        ficha = {"doi": "10.99999/prueba.1", "issn": ["1234-5679"], "revista": "Revista de Prueba A",
                 "titulo": {"es": "[Prueba] Calidad del aire y salud respiratoria en el Valle de Aburrá"}}
        self.assertTrue(openalex.datos_para_ficha(ficha, cache))  # mismo ISSN
        sin_issn = {**ficha, "issn": [], "revista": "Otra revista"}
        self.assertTrue(openalex.datos_para_ficha(sin_issn, cache))  # mismo título
        # El DOI está mal puesto en la revista: OpenAlex tiene con él una obra de otra revista y otro tema.
        ajena = {**sin_issn, "titulo": {"es": "Intención emprendedora en estudiantes universitarios"}}
        motivos = openalex.Counter()
        self.assertEqual(openalex.datos_para_ficha(ajena, cache, motivos), {})
        self.assertEqual(motivos["no coincide"], 1)

    def test_reconsulta_las_obras_guardadas_sin_titulo_ni_revista(self):
        cliente, _ = self.cliente()
        openalex.enriquecer(self.tmp / "datos", cliente)
        cache = self.cache()
        for entrada in cache.obras.values():
            if entrada.get("encontrado"):
                entrada["datos"].pop("title")
                entrada["datos"].pop("primary_location")  # como las guardadas por la versión 0.4
        cache.guardar()
        self.assertTrue(openalex.datos_para_ficha({"doi": "10.99999/prueba.1", "titulo": {"es": "Otra cosa"}},
                                                  self.cache()))  # sin datos para comprobar: se acepta
        cliente2, _ = self.cliente()
        r = openalex.enriquecer(self.tmp / "datos", cliente2)
        self.assertEqual(r["pendientes"], 11)  # solo las encontradas, para traer título y revista
        self.assertIn("primary_location", self.cache().obras["10.99999/prueba.1"]["datos"])

    def test_maximo_de_consultas(self):
        cliente, datos = self.cliente()
        r = openalex.enriquecer(self.tmp / "datos", cliente, maximo_consultas=0)
        self.assertIn("máximo", r["aviso"])
        self.assertEqual(datos["peticiones"], [])

    # ---------------------------------------------------------------- lo que se toma de cada artículo

    def test_datos_de_cada_articulo(self):
        cliente, _ = self.cliente()
        openalex.enriquecer(self.tmp / "datos", cliente)
        cache = self.cache()
        d = lambda n: openalex.datos_para_ficha(self.ficha(n), cache)
        L, N, C, E, S = (openalex.PROCEDENCIA_LOCAL, openalex.PROCEDENCIA_NACIONAL,
                         openalex.PROCEDENCIA_COLOMBIA_SIN_CIUDAD, openalex.PROCEDENCIA_EXTERIOR,
                         openalex.PROCEDENCIA_SIN_DATO)
        casos = {1: {L, E}, 2: {L}, 3: {N}, 5: {C, L}, 6: {E}, 7: {E}, 10: {S}}
        for n, esperado in casos.items():
            with self.subTest(n=n):
                self.assertEqual(set(d(n)["procedencia"]), esperado)
        self.assertEqual(d(1)["area"], "Ciencias ambientales")
        self.assertEqual(d(1)["dominio"], "Ciencias físicas")
        self.assertTrue(d(4)["retractado"])
        self.assertFalse(d(1)["retractado"])
        self.assertEqual(d(1)["paises"], ["CO", "PT"])
        self.assertEqual(d(1)["orcids"], ["Ana María Ficticia Restrepo|0000-0000-0000-0101"])
        self.assertEqual(d(12), {})  # no está en OpenAlex
        self.assertEqual(openalex.datos_para_ficha({"doi": ""}, cache), {})

    def test_procedencia_por_ciudad(self):
        p = lambda ciudad, pais="CO": openalex.procedencia({"country_code": pais, "geo": {"city": ciudad}})
        self.assertEqual(p("Medellin"), openalex.PROCEDENCIA_LOCAL)  # sin tilde
        self.assertEqual(p("Rionegro"), openalex.PROCEDENCIA_LOCAL)
        self.assertEqual(p("Itagüí"), openalex.PROCEDENCIA_LOCAL)
        self.assertEqual(p("Bogotá"), openalex.PROCEDENCIA_NACIONAL)
        self.assertEqual(p(None), openalex.PROCEDENCIA_COLOMBIA_SIN_CIUDAD)
        self.assertEqual(p("Madrid", "ES"), openalex.PROCEDENCIA_EXTERIOR)
        self.assertIsNone(openalex.procedencia({}))

    def test_comprobar_la_clave_antes_de_usarla(self):
        cliente, datos = self.cliente()
        self.assertTrue(cliente.clave_valida())
        otro, _ = self.cliente(clave="clave-mal-copiada")
        self.assertFalse(otro.clave_valida())
        self.assertEqual(datos["peticiones"][0]["ruta"], "/rate-limit")

    def test_doi_normalizado(self):
        for entrada in ("https://doi.org/10.1/ABC", "doi:10.1/abc", " 10.1/abc "):
            self.assertEqual(openalex.normalizar_doi(entrada), "10.1/abc")

    # ---------------------------------------------------------------- índice

    def test_indice_con_openalex(self):
        cliente, _ = self.cliente()
        openalex.enriquecer(self.tmp / "datos", cliente)
        sitio = self.tmp / "sitio"
        resumen = construir(self.tmp / "datos", sitio)
        self.assertEqual((resumen["con_doi"], resumen["en_openalex"]), (13, 11))
        # Subáreas: el artículo 5 es de Artes y humanidades (Visual Arts and Performing Arts).
        self.assertEqual(resumen["subareas"]["Artes y humanidades"][0], "Filosofía")
        t = json.loads((sitio / "datos" / "tendencias.json").read_text(encoding="utf-8"))
        self.assertIn("Artes visuales y escénicas", t["subareas"]["por_subarea_y_anio"]["Artes y humanidades"])
        self.assertEqual(t["subareas"]["segun_openalex"], 1)
        # Cada artículo con DOI y sin datos tiene un motivo en el resumen.
        sin_datos = sum(resumen[k] for k in ("doi_que_en_openalex_son_otra_obra", "doi_sin_registro_en_openalex",
                                             "doi_sin_consultar_en_openalex"))
        self.assertEqual(resumen["en_openalex"] + sin_datos, resumen["con_doi"])
        self.assertTrue(resumen["openalex_consultado"])
        t = json.loads((sitio / "datos" / "tendencias.json").read_text(encoding="utf-8"))
        self.assertEqual(t["openalex"]["articulos"], 11)
        self.assertEqual(t["openalex"]["por_area"]["Ciencias ambientales"], 4)
        self.assertEqual(t["openalex"]["retractados"], 1)
        self.assertEqual(t["openalex"]["solo_autores_de_medellin_y_alrededores"], 2)  # artículos 2 y 4
        revistas = json.loads((sitio / "datos" / "revistas.json").read_text(encoding="utf-8"))
        self.assertEqual(sum(r["en_openalex"] for r in revistas), 11)

    def test_portales_con_identificadores_repetidos(self):
        # Dos portales con la misma configuración por defecto repiten los identificadores OAI (UCO y
        # UNAULA). Un «gemelo» sin DOI y con otros títulos no debe heredar los datos de OpenAlex de «normal».
        cliente, _ = self.cliente()
        openalex.enriquecer(self.tmp / "datos", cliente)
        almacen = Almacen(self.tmp / "datos")
        gemelos = {}
        for clave, r in almacen.cargar("normal").items():
            if r.get("borrado"):
                continue
            gemelos[clave] = {**r, "portal": "gemelo", "doi": "", "revista": "Revista Gemela",
                              "titulo": {"es": f"Otro texto {len(gemelos)}"}}
        almacen.guardar("gemelo", gemelos)
        sitio = self.tmp / "sitio"
        # Además, la Revista Gemela (sin DOI) es de filosofía: sus artículos toman área y subárea de la revista.
        reglas = self.tmp / "subareas.toml"
        reglas.write_text('["Artes y humanidades"]\norden = ["Filosofía", "Otras humanidades"]\n'
                          'otras = "Otras humanidades"\n["Artes y humanidades".revistas]\n'
                          '"Revista Gemela" = "Filosofía"\n', encoding="utf-8")
        resumen = construir(self.tmp / "datos", sitio, ruta_subareas=reglas)
        self.assertEqual(resumen["en_openalex"], 11)
        self.assertEqual(resumen["con_area_segun_la_revista"], len(gemelos))
        facetas = json.loads((sitio / "datos" / "facetas.json").read_text(encoding="utf-8"))
        filosofia = facetas["valores"]["subarea"].index("Filosofía")
        self.assertEqual(sum(1 for x in facetas["subarea"] if x == filosofia), len(gemelos))
        revistas = {r["revista"]: r for r in json.loads((sitio / "datos" / "revistas.json").read_text(encoding="utf-8"))}
        self.assertEqual(revistas["Revista Gemela"]["en_openalex"], 0)
        self.assertEqual(sum(r["en_openalex"] for r in revistas.values()), 11)
        t = json.loads((sitio / "datos" / "tendencias.json").read_text(encoding="utf-8"))
        self.assertEqual(t["openalex"]["articulos"], 11)

    def test_indice_sin_openalex(self):
        resumen = construir(self.tmp / "datos", self.tmp / "sitio")
        self.assertEqual(resumen["en_openalex"], 0)
        t = json.loads((self.tmp / "sitio" / "datos" / "tendencias.json").read_text(encoding="utf-8"))
        self.assertNotIn("openalex", t)


if __name__ == "__main__":
    unittest.main()
