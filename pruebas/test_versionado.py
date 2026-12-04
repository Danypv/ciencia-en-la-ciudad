import unittest
from observatorio.versionado import versionar

class VersionadoTest(unittest.TestCase):
    def test_orden_y_cambios(self):
        a = {"id":"1","titulo":"Historia"}
        b = {"id":"2","titulo":"Ética"}
        v = versionar([a,b], {}, [], {})
        self.assertEqual(v, versionar([b,a], {}, [], {}))
        self.assertNotEqual(v, versionar([a,{**b,"titulo":"Otro"}], {}, [], {}))
        self.assertNotEqual(v, versionar([a,b], {"2":{"area":"Filosofía"}}, [], {}))
        self.assertNotEqual(v, versionar([a,b], {}, [], {"regla":True}))
        self.assertEqual(len(v["version_sha256"]),64)
