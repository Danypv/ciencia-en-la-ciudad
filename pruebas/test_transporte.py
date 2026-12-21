import gzip
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cosechador import cosechar
from cosechador.almacen import Almacen
from cosechador.oai import ClienteOAI, ErrorCosecha, _segundos


class Respuesta(io.BytesIO):
    headers = {"Content-Encoding": "gzip"}


class Transporte(unittest.TestCase):
    def test_gzip(self):
        cliente = ClienteOAI("https://example.org/oai", "bot", "bot", pausa=0)
        with patch("urllib.request.urlopen", return_value=Respuesta(gzip.compress(b"<xml/>"))):
            self.assertEqual(cliente._descargar(cliente.endpoint), b"<xml/>")

    def test_gzip_con_crlf_sin_cabecera(self):
        cliente = ClienteOAI("https://example.org/oai", "bot", "bot", pausa=0)
        respuesta = Respuesta(b"\r\n" + gzip.compress(b"<xml/>"))
        respuesta.headers = {}
        with patch("urllib.request.urlopen", return_value=respuesta):
            self.assertEqual(cliente._descargar(cliente.endpoint), b"<xml/>")

    def test_no_elimina_prefijo_arbitrario(self):
        cliente = ClienteOAI("https://example.org/oai", "bot", "bot", pausa=0)
        datos = b"error" + gzip.compress(b"<xml/>")
        respuesta = Respuesta(datos)
        respuesta.headers = {}
        with patch("urllib.request.urlopen", return_value=respuesta):
            self.assertEqual(cliente._descargar(cliente.endpoint), datos)

    def test_gzip_crlf_limite_descomprimido(self):
        cliente = ClienteOAI("https://example.org/oai", "bot", "bot", pausa=0)
        contenido = b"\r\n" + gzip.compress(b"x" * 5000)
        with patch("urllib.request.urlopen", return_value=Respuesta(contenido)), patch("cosechador.oai.TAMANO_MAXIMO", 200):
            with self.assertRaisesRegex(ErrorCosecha, "descomprimida demasiado grande"):
                cliente._descargar(cliente.endpoint)

    def test_gzip_invalido(self):
        cliente = ClienteOAI("https://example.org/oai", "bot", "bot", pausa=0)
        with patch("urllib.request.urlopen", return_value=Respuesta(b"no gzip")):
            with self.assertRaises(ErrorCosecha):
                cliente._descargar(cliente.endpoint)

    def test_robots_no_verificable(self):
        cliente = ClienteOAI("https://example.org/oai", "bot", "bot", pausa=0)
        with patch.object(cliente, "_descargar", side_effect=ErrorCosecha("HTTP 403")):
            with self.assertRaises(ErrorCosecha):
                cliente.robots_permite()

    def test_robots_html(self):
        cliente = ClienteOAI("https://example.org/oai", "bot", "bot", pausa=0)
        with patch.object(cliente, "_descargar", return_value=b"<html>Error</html>"):
            with self.assertRaises(ErrorCosecha):
                cliente.robots_permite()

    def test_fallo_conserva_historico(self):
        with tempfile.TemporaryDirectory() as d:
            almacen = Almacen(Path(d))
            almacen.guardar("p", {"1": {"id": "1"}, "2": {"id": "2", "borrado": True}})
            estado = {"p": {"ultima_cosecha": "2026-12-07"}}
            with patch("cosechador.cosechar.conectar", side_effect=ErrorCosecha("HTTP 403")):
                r = cosechar.cosechar_portal({"id": "p"}, {}, almacen, estado)
            self.assertEqual(r["total"], 1)
            self.assertEqual(estado["p"]["ultima_cosecha"], "2026-12-07")
            self.assertEqual(len(almacen.cargar("p")), 2)

    def test_retry_after_fecha(self):
        self.assertEqual(_segundos("Thu, 01 Jan 1970 00:00:00 GMT", 10), 0)
        self.assertEqual(_segundos("15", 10), 15)
