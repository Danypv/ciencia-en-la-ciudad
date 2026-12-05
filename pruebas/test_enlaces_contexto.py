import unittest
from cosechador.normalizar import enlace_contexto_ojs
from cosechador.construir_indice import enlace

class TestContextoOJS(unittest.TestCase):
    def test_upb(self):
        url="https://revistas.upb.edu.co/index.php/index/es/article/view/10576"
        esperado="https://revistas.upb.edu.co/index.php/ingenio/es/article/view/10576"
        self.assertEqual(enlace_contexto_ojs(url,"ingenio"),esperado)
        self.assertEqual(enlace({"url":url,"revista_ruta":"ingenio"}),esperado)
        self.assertEqual(enlace_contexto_ojs(esperado,"ingenio"),esperado)
    def test_no_inventar(self):
        url="https://example.org/index.php/index/article/view/123"
        self.assertEqual(enlace_contexto_ojs(url,""),url)
        self.assertEqual(enlace_contexto_ojs(url,"../otra"),url)
        self.assertEqual(enlace_contexto_ojs("https://example.org/login","revista"),"https://example.org/login")
