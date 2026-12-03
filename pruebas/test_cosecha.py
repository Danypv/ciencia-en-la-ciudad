"""
Pruebas de punta a punta contra el servidor OAI simulado: conexión, diagnóstico,
cosecha con páginas, cosecha incremental, exclusiones, límites, bloqueos e índice.
"""

import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

from cosechador import configuracion, cosechar  # noqa: E402
from cosechador.almacen import Almacen  # noqa: E402
from cosechador.oai import ErrorCosecha  # noqa: E402
from cosechador.construir_indice import construir  # noqa: E402
from pruebas import servidor_simulado  # noqa: E402

PROYECTO = """
[proyecto]
nombre = "La ciencia en la ciudad (pruebas)"
version = "0.0.0"
sitio = "https://laboratorio.test/ciencia-en-la-ciudad/"
contacto = "pruebas@laboratorio.test"

[cosecha]
pausa_segundos = 0
intentos = 3
espera_reintento_segundos = 0.01
tiempo_espera_segundos = 5
formato = "oai_dc"
carpeta_datos = "{datos}"

[sitio]
carpeta = "{sitio}"
"""


def portal(nombre, base, **extra):
    return {"id": nombre, "institucion": f"Institución {nombre}", "municipio": "Medellín",
            "oai": f"{base}/{nombre}/index.php/index/oai", "alternativas": [], "activo": True,
            "modo": "todo", "sets": [], "excluir": [], "nota": "", **extra}


class PruebaCosecha(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor, cls.base, cls.datos_servidor = servidor_simulado.iniciar()
        cls.bloqueado, cls.base_bloqueada, _ = servidor_simulado.iniciar(robots="User-agent: *\nDisallow: /\n")

    @classmethod
    def tearDownClass(cls):
        for s in (cls.servidor, cls.bloqueado):
            s.shutdown()
            s.server_close()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        ruta = self.tmp / "proyecto.toml"
        ruta.write_text(PROYECTO.format(datos=self.tmp / "datos", sitio=self.tmp / "sitio"), encoding="utf-8")
        (self.tmp / "fuentes.toml").write_text("", encoding="utf-8")
        self.proyecto, _ = configuracion.leer(ruta, self.tmp / "fuentes.toml")
        self.almacen = Almacen(self.tmp / "datos")
        self.estado = {}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    # ---------------------------------------------------------------- diagnóstico

    def test_diagnostico_de_cada_caso(self):
        casos = {
            "normal": ("ok", 2),
            "vacio": ("ok", 1),  # sin conjuntos: se cosecharía el portal completo
            "antibots": ("no responde OAI (¿anti-bots?)", 0),
        }
        for nombre, (esperado, n_revistas) in casos.items():
            with self.subTest(nombre):
                r = cosechar.diagnosticar(portal(nombre, self.base), self.proyecto)
                self.assertEqual(r["estado"], esperado)
                self.assertEqual(len(r["revistas"]), n_revistas)
        r = cosechar.diagnosticar(portal("normal", self.base_bloqueada), self.proyecto)
        self.assertEqual(r["estado"], "bloqueado por robots.txt")

    def test_se_identifica_ante_el_portal(self):
        cosechar.diagnosticar(portal("normal", self.base), self.proyecto)
        agentes = {ua for ua, _ in self.datos_servidor["peticiones"]}
        self.assertTrue(any("LaCienciaEnLaCiudad/" in ua and "pruebas@laboratorio.test" in ua for ua in agentes))

    # ---------------------------------------------------------------- cosecha

    def test_cosecha_completa_e_incremental(self):
        p = portal("normal", self.base)
        r = cosechar.cosechar_portal(p, self.proyecto, self.almacen, self.estado)
        self.assertEqual(r["estado"], "ok")
        self.assertEqual(r["revistas"], 2)
        self.assertEqual(r["nuevos"], 13)  # 14 registros, uno borrado que nunca se tuvo
        self.assertEqual(r["total"], 13)
        self.assertIn("ultima_cosecha", self.estado["normal"])

        guardados = self.almacen.cargar("normal")
        self.assertEqual(len(guardados), 13)
        una = next(iter(guardados.values()))
        self.assertTrue(una["titulo"]["es"].startswith("[Prueba]"))
        self.assertIn(una["revista"], ("Revista de Prueba A", "Revista de Prueba B"))

        # Segunda vez: solo pide lo modificado desde la última cosecha (aquí, nada).
        r2 = cosechar.cosechar_portal(p, self.proyecto, self.almacen, self.estado)
        self.assertEqual((r2["nuevos"], r2["actualizados"], r2["total"]), (0, 0, 13))
        peticiones = [ruta for _, ruta in self.datos_servidor["peticiones"] if "ListRecords" in ruta]
        self.assertTrue(any("from=" in ruta for ruta in peticiones))

    def test_excluir_y_sets(self):
        r = cosechar.cosechar_portal(portal("normal", self.base, excluir=["rev-b"]),
                                     self.proyecto, self.almacen, self.estado)
        self.assertEqual((r["revistas"], r["total"]), (1, 6))

        almacen2 = Almacen(self.tmp / "datos2")
        r = cosechar.cosechar_portal(portal("normal", self.base, modo="sets", sets=["rev-a", "no-existe"]),
                                     self.proyecto, almacen2, {})
        self.assertEqual(r["total"], 6)
        self.assertTrue(any("no-existe" in a for a in r["avisos"]))

    def test_limite_no_avanza_la_fecha(self):
        r = cosechar.cosechar_portal(portal("normal", self.base), self.proyecto, self.almacen,
                                     self.estado, limite=3)
        self.assertEqual(r["total"], 3)
        self.assertNotIn("ultima_cosecha", self.estado["normal"])

    def test_reintenta_si_el_servidor_pide_esperar(self):
        r = cosechar.cosechar_portal(portal("inestable", self.base), self.proyecto, self.almacen, self.estado)
        self.assertEqual(r["estado"], "ok")
        self.assertEqual(r["total"], 3)

    def test_portales_bloqueados_no_se_cosechan(self):
        r = cosechar.cosechar_portal(portal("antibots", self.base), self.proyecto, self.almacen, self.estado)
        self.assertEqual(r["estado"], "no responde OAI (¿anti-bots?)")
        r = cosechar.cosechar_portal(portal("normal", self.base_bloqueada), self.proyecto, self.almacen, self.estado)
        self.assertEqual(r["estado"], "bloqueado por robots.txt")
        self.assertEqual(self.almacen.todos(), [])

    def test_no_arranca_con_datos_de_ejemplo(self):
        proyecto, _ = configuracion.leer()  # la configuración real, con valores de ejemplo
        if "ejemplo" in proyecto["proyecto"]["contacto"]:
            with self.assertRaises(configuracion.ConfiguracionIncompleta):
                configuracion.revisar_identificacion(proyecto)

    def test_conjuntos_que_no_son_revistas(self):
        conjuntos = {"rev-a": "A", "rev-a:ART": "Artículos", "driver": "Open Access DRIVERset"}
        rutas, _ = cosechar.revistas_del_portal(portal("x", self.base), conjuntos)
        self.assertEqual(rutas, ["rev-a"])

    def test_revista_sin_articulos(self):
        r = cosechar.cosechar_portal(portal("convacia", self.base), self.proyecto, self.almacen, self.estado)
        self.assertEqual(r["revistas"], 3)
        self.assertTrue(any("Revista Vacía [rev-vacia]" in a for a in r["avisos"]), r["avisos"])
        self.assertEqual(self.estado["convacia"]["revistas"]["rev-vacia"]["nombre"], "Revista Vacía")
        self.almacen.guardar_estado(self.estado)
        resumen = construir(self.tmp / "datos", self.tmp / "sitio")
        self.assertEqual(resumen["revistas_sin_registros"], ["convacia/rev-vacia (Revista Vacía)"])
        self.assertEqual(resumen["revistas_fuera_del_indice"], [])

    def test_fechas_en_hora_de_colombia(self):
        texto = cosechar.informe_cosecha([], "agente")
        self.assertIn("(hora de Colombia)", texto)
        self.assertEqual(configuracion.ahora().utcoffset().total_seconds(), -5 * 3600)

    # ---------------------------------------------------------------- índice

    def test_indice_y_tendencias(self):
        for nombre in ("normal", "copia"):
            cosechar.cosechar_portal(portal(nombre, self.base), self.proyecto, self.almacen, self.estado)
        sitio = self.tmp / "sitio"
        from pruebas import indexacion_simulada
        resumen = construir(self.tmp / "datos", sitio,
                            carpeta_indexacion=indexacion_simulada.escribir(self.tmp / "indexacion"))
        self.assertEqual(resumen["publicaciones"], 13)  # el artículo de «copia» repite un DOI
        self.assertTrue((sitio / "pagefind" / "pagefind.js").exists())
        self.assertTrue(any((sitio / "pagefind").glob("pagefind.*.pf_meta")))
        tendencias = json.loads((sitio / "datos" / "tendencias.json").read_text(encoding="utf-8"))
        self.assertEqual(sum(tendencias["por_anio"].values()), 13)
        self.assertIn("calidad del aire", dict(tendencias["palabras_clave_por_anio"]["2019"]))

        # Facetas para la búsqueda avanzada: una fila por registro del índice, con el id de Pagefind.
        facetas = json.loads((sitio / "datos" / "facetas.json").read_text(encoding="utf-8"))
        fragmentos = {p.name.removesuffix(".pf_fragment") for p in (sitio / "pagefind" / "fragment").glob("*.pf_fragment")}
        self.assertEqual(set(facetas["ids"]), fragmentos)
        self.assertEqual(len(facetas["ids"]), 13)
        self.assertEqual(sorted(facetas["valores"]["anio"]), sorted(tendencias["por_anio"]))
        self.assertTrue(all(len(facetas[c]) == 13 for c in ("fecha", "citas", "anio", "institucion", "procedencia")))
        self.assertIn(20190630, facetas["fecha"])
        self.assertEqual(set(facetas["citas"]), {-1})  # sin OpenAlex en esta prueba

        # Título y resumen en inglés, para la opción «Ver en: inglés».
        import gzip
        fragmento = next((sitio / "pagefind" / "fragment").glob("*.pf_fragment"))
        meta = json.loads(gzip.decompress(fragmento.read_bytes()).removeprefix(b"pagefind_dcd"))["meta"]
        self.assertTrue(meta["titulo_en"].startswith("[Test] "))
        self.assertTrue(meta["resumen_en"].startswith("Fictitious abstract"))

        # Indexación de la revista (listas de juguete: Publindex B; Scopus Q3 en 2015 y 2019-2025).
        self.assertEqual((meta["publindex"], meta["publindex_anio"]), ("B", "2026"))
        self.assertEqual((meta["scopus"], meta["scopus_edicion"], meta["scopus_cobertura"]), ("Q3", "2025", "2015, 2019–2025"))
        self.assertEqual(meta["scopus_al_publicarse"], "sí" if int(meta["anio"]) >= 2019 else "no")
        self.assertEqual((resumen["revistas_en_publindex"], resumen["revistas_en_scopus"]), (resumen["revistas"],) * 2)
        self.assertIn("convocatoria 999 de 2026", resumen["indexacion"]["publindex"])
        valores = facetas["valores"]["indexacion"]
        por_anio = {}
        for i, anio in enumerate(facetas["anio"]):
            por_anio.setdefault(facetas["valores"]["anio"][anio], set()).update(valores[k] for k in facetas["indexacion"][i])
        self.assertIn("Scopus cuando se publicó", por_anio["2019"])
        self.assertNotIn("Scopus cuando se publicó", por_anio["2017"])
        self.assertTrue(all({"Scopus (hoy)", "Scopus Q3", "Publindex (hoy)", "Publindex B"} <= v for v in por_anio.values()))
        revistas = json.loads((sitio / "datos" / "revistas.json").read_text(encoding="utf-8"))
        self.assertTrue(all(r["publindex"] == "B" and r["scopus"] == "Q3" for r in revistas))


if __name__ == "__main__":
    unittest.main()


class PruebaPortalMudo(unittest.TestCase):
    """Un servidor que acepta la conexión y nunca responde no debe detener el diagnóstico."""

    def setUp(self):
        import socket
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))
        self.socket.listen(50)  # nunca se llama a accept(): la conexión queda abierta y muda
        self.base = f"http://127.0.0.1:{self.socket.getsockname()[1]}"

    def tearDown(self):
        self.socket.close()

    def proyecto(self, tiempo=1.0):
        return {"proyecto": {"nombre": "pruebas", "version": "0.0.0",
                             "sitio": "https://laboratorio.test/", "contacto": "pruebas@laboratorio.test"},
                "cosecha": {"pausa_segundos": 0, "intentos": 3, "espera_reintento_segundos": 0.01,
                            "tiempo_espera_segundos": tiempo, "formato": "oai_dc"}}

    def test_diagnostico_termina_rapido_y_no_insiste_en_el_mismo_servidor(self):
        portal_mudo = {**portal("mudo", self.base),
                       "alternativas": [f"{self.base}/mudo/index/oai", f"{self.base}/otra/oai"]}
        pedidas = []
        inicio = time.monotonic()
        r = cosechar.diagnosticar(portal_mudo, self.proyecto(), limite_segundos=30, al_pedir=pedidas.append)
        self.assertLess(time.monotonic() - inicio, 15)
        self.assertEqual(r["estado"], "error")
        self.assertIn("no respondió", r["detalle"])
        # robots.txt (1 intento) + Identify (2 intentos en modo rápido); las alternativas del mismo
        # servidor ya no se intentan.
        self.assertEqual(len(pedidas), 3)
        self.assertTrue(all("/otra/" not in u and "/mudo/index/oai" not in u for u in pedidas))

    def test_tiempo_maximo_por_portal(self):
        inicio = time.monotonic()
        r = cosechar.diagnosticar(portal("mudo", self.base), self.proyecto(tiempo=30), limite_segundos=3)
        self.assertLess(time.monotonic() - inicio, 8)
        self.assertEqual(r["estado"], "error")

    def test_certificados_faltantes_se_explican(self):
        from unittest import mock
        import ssl
        import urllib.error
        cliente = cosechar.crear_cliente("https://portal.test/index.php/index/oai", self.proyecto())
        cliente.intentos = 1
        falla = urllib.error.URLError(ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED]"))
        with mock.patch("urllib.request.urlopen", side_effect=falla):
            with self.assertRaises(ErrorCosecha) as ctx:
                cliente.identify()
        self.assertIn("Install Certificates", str(ctx.exception))


class PruebaRobustez(unittest.TestCase):
    """Los defectos de la cosecha real de noviembre de 2026: XML inválido, páginas rotas o cortadas,
    páginas anti-bots pasajeras, revistas que fallan y DOI tomados de las referencias."""

    @classmethod
    def setUpClass(cls):
        cls.servidor, cls.base, cls.datos_servidor = servidor_simulado.iniciar()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        ruta = self.tmp / "proyecto.toml"
        ruta.write_text(PROYECTO.format(datos=self.tmp / "datos", sitio=self.tmp / "sitio"), encoding="utf-8")
        (self.tmp / "fuentes.toml").write_text("", encoding="utf-8")
        self.proyecto, _ = configuracion.leer(ruta, self.tmp / "fuentes.toml")
        self.almacen = Almacen(self.tmp / "datos")
        self.estado = {}

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def cosechar(self, nombre, **extra):
        return cosechar.cosechar_portal(portal(nombre, self.base, **extra), self.proyecto, self.almacen, self.estado)

    def pedidas(self, nombre, conjunto):
        """ListRecords que se le pidieron a un portal para una revista (sin las páginas siguientes)."""
        return [r for _, r in self.datos_servidor["peticiones"]
                if r.startswith(f"/{nombre}/") and "ListRecords" in r and f"set={conjunto}" in r]

    def test_repara_caracteres_que_xml_no_admite(self):
        r = self.cosechar("sucio")
        self.assertEqual((r["estado"], r["total"]), ("ok", 13))
        self.assertTrue(any("se repararon" in a for a in r["avisos"]))
        titulos = [f["titulo"]["es"] for f in self.almacen.cargar("sucio").values()]
        self.assertFalse(any("\x0b" in t for t in titulos))

    def test_rescata_los_registros_legibles_de_una_pagina_danada(self):
        r = self.cosechar("roto")
        self.assertEqual(r["estado"], "con errores")
        pendientes = [v for v in self.estado["roto"]["revistas"].values() if v["resultado"] == "error"]
        self.assertTrue(pendientes)
        self.assertTrue(all("ultima_cosecha" not in v for v in pendientes))
        self.assertEqual(r["total"], 12)  # 13 menos el registro con la etiqueta sin cerrar
        self.assertNotIn("oai:roto.prueba:article/6", self.almacen.cargar("roto"))
        self.assertIn("oai:roto.prueba:article/10", self.almacen.cargar("roto"))  # siguió con la página siguiente
        self.assertTrue(any("1 registro(s) ilegibles" in a for a in r["avisos"]))

    def test_pagina_cortada_deja_la_revista_pendiente(self):
        r = self.cosechar("cortado")
        self.assertEqual(r["estado"], "con errores")
        self.assertTrue(any(e.startswith("rev-b:") and "cortada" in e for e in r["errores"]))
        revistas = self.estado["cortado"]["revistas"]
        self.assertEqual(revistas["rev-a"]["resultado"], "ok")
        self.assertIn("ultima_cosecha", revistas["rev-a"])
        self.assertEqual(revistas["rev-b"]["resultado"], "error")
        self.assertNotIn("ultima_cosecha", revistas["rev-b"])
        self.assertGreater(r["total"], 7)  # rev-a completa y lo legible de rev-b
        self.assertNotIn("ultima_cosecha", self.estado["cortado"])

    def test_reintenta_una_pagina_antibots_pasajera(self):
        r = self.cosechar("pasajero")
        self.assertEqual((r["estado"], r["total"]), ("ok", 13))

    def test_cada_revista_lleva_su_fecha(self):
        r = self.cosechar("mitad")
        self.assertEqual(r["estado"], "con errores")
        self.assertEqual(r["total"], 6)  # solo rev-a
        self.assertTrue(any("antibots" in e or "DOCTYPE" in e for e in r["errores"]))
        self.assertTrue((self.tmp / "datos" / "diagnostico" / "mitad-rev-b.txt").exists())
        self.assertTrue(any("datos/diagnostico/mitad-rev-b.txt" in a for a in r["avisos"]))

        # Segunda cosecha: rev-a pide solo lo nuevo; rev-b, que falló, se pide completa.
        self.cosechar("mitad")
        rev_a, rev_b = self.pedidas("mitad", "rev-a"), self.pedidas("mitad", "rev-b")
        self.assertIn("from=", rev_a[-1])
        self.assertTrue(rev_b and all("from=" not in p for p in rev_b))

    def test_registros_de_una_version_anterior_se_vuelven_a_pedir_completos(self):
        self.cosechar("normal")
        registros = self.almacen.cargar("normal")
        for f in registros.values():
            if f.get("revista_ruta") == "rev-a":
                f.pop("normalizador", None)  # como si los hubiera leído la versión 0.4
        self.almacen.guardar("normal", registros)
        antes = len(self.datos_servidor["peticiones"])
        self.cosechar("normal")
        nuevas = [p for _, p in self.datos_servidor["peticiones"][antes:] if "ListRecords" in p and "set=" in p]
        self.assertTrue(any("set=rev-a" in p and "from=" not in p for p in nuevas))
        self.assertTrue(any("set=rev-b" in p and "from=" in p for p in nuevas))
        self.assertTrue(all(f["normalizador"] == 2 for f in self.almacen.cargar("normal").values()))

    def test_excluir_quita_lo_ya_guardado_de_esa_revista(self):
        self.cosechar("normal")
        r = self.cosechar("normal", excluir=["rev-b"])
        self.assertEqual(r["total"], 6)
        self.assertTrue(any("Se quitaron 7 registros" in a and "rev-b" in a for a in r["avisos"]))
        self.assertNotIn("rev-b", self.estado["normal"]["revistas"])

    def test_el_doi_de_una_referencia_no_es_el_del_articulo(self):
        self.cosechar("referencias")
        fichas = self.almacen.cargar("referencias").values()
        self.assertTrue(fichas)
        self.assertTrue(all(f.get("doi", "") == "" for f in fichas if not f.get("borrado")))


class PruebaReparacionXML(unittest.TestCase):
    def test_reparar_sin_cambiar_el_contenido(self):
        from cosechador.oai import reparar_xml
        sucio = ('<?xml version="1.0" encoding="UTF-8"?><a>uno\x0bdos &nbsp;tres &#11;cuatro AT&T &eacute; '
                 '&amp; &lt;p&gt; &desconocida;</a>').encode("utf-8") + b" \xff"
        limpio = reparar_xml(sucio).decode("utf-8")
        self.assertIn("unodos \xa0tres cuatro AT&amp;T é &amp; &lt;p&gt; &amp;desconocida;", limpio)
        self.assertIn("�", limpio)
        import xml.etree.ElementTree as ET
        ET.fromstring(reparar_xml(sucio.replace(b" \xff", b"")))  # ya es XML válido

    def test_avisos_de_php_antes_y_despues_del_xml(self):
        import xml.etree.ElementTree as ET
        from cosechador.oai import OAI, reparar_xml
        sucio = (b"<br />\n<b>Deprecated</b>: Creation of dynamic property in /var/www/ojs/x.php on line 12<br />\n"
                 b'<?xml version="1.0" encoding="UTF-8"?>\n<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/">'
                 b"<ListRecords/></OAI-PMH>\n<b>Warning</b>: fin inesperado")
        raiz = ET.fromstring(reparar_xml(sucio))
        self.assertEqual(raiz.tag, OAI + "OAI-PMH")

    def test_otra_codificacion_no_se_toca(self):
        from cosechador.oai import reparar_xml
        latino = '<?xml version="1.0" encoding="ISO-8859-1"?><a>\x0b</a>'.encode("latin-1")
        self.assertEqual(reparar_xml(latino), latino)


class PruebaExcluirPorNombre(unittest.TestCase):
    def test_excluir_por_ruta_o_por_nombre_sin_importar_tildes(self):
        conjuntos = {"fnsp": "Revista Facultad Nacional de Salud Pública", "tg": "Trabajos de Grado Contaduría UdeA",
                     "bio": "Fondo Editorial Biogénesis", "iatreia": "Iatreia", "iatreia:ART": "Artículos"}
        p = portal("udea", "https://x.test", excluir=["tg", "fondo editorial biogenesis", "no-existe"])
        rutas, avisos = cosechar.revistas_del_portal(p, conjuntos)
        self.assertEqual(rutas, ["fnsp", "iatreia"])
        self.assertEqual(len(avisos), 1)
        self.assertIn("no-existe", avisos[0])
