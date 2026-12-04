import unittest
from observatorio.conectado import Conectado

class ConectadoTest(unittest.TestCase):
    def test_historico(self):
        fichas=[{"portal":"p","id":"1","anio":2026,"titulo":{"es":"Ética educación"}},
                {"portal":"p","id":"2","anio":1912,"titulo":{"es":"Ética educación"}},
                {"portal":"p","id":"3","anio":2025,"titulo":{"es":"Mineralogía"}},
                {"portal":"p","id":"4","titulo":{"es":"Ética educación"}}]
        m=Conectado(fichas)
        r=m.relacionados("p/1")
        self.assertEqual({x["id"] for x in r},{"p/2","p/4"})
        self.assertEqual(m.relacionados("p/1",hasta=1950)[0]["id"],"p/2")
        self.assertAlmostEqual(r[0]["similitud"],1)
        self.assertEqual(set(r[0]["terminos_compartidos"]),{"ética","educación"})

    def test_limite_y_ausencia(self):
        fichas=[{"portal":"p","id":str(i),"titulo":{"es":"Ética educación"}} for i in range(22)]
        fichas.append({"portal":"p","id":"aislado","titulo":{"es":"Mineralogía ética"}})
        m=Conectado(fichas)
        self.assertEqual(len(m.relacionados("p/0",limite=100)),15)
        self.assertEqual(m.relacionados("p/aislado"),[])
        self.assertEqual(m.relacionados("p/0",limite=0),[])

    def test_vocabulario_bilingue(self):
        from observatorio.conectado import tokens
        self.assertEqual(tokens("that make use this ética education también hacer"),["ética","education"])
        self.assertEqual(tokens("no not justicia justice"),["not","justicia","justice"])
        m=Conectado([{"portal":"p","id":"1","titulo":{"en":"that make use mineralogy"}},{"portal":"p","id":"2","titulo":{"en":"that make use theology"}}])
        self.assertEqual(m.relacionados("p/1"),[])
