import unittest
from observatorio.conectado import Conectado
try:
    from observatorio.conectado_disperso import preparar,candidatos
except ImportError:
    preparar=None

@unittest.skipIf(preparar is None,"SciPy experimental no instalado")
class DispersoTest(unittest.TestCase):
    def test_candidatos_conservan_relaciones(self):
        fichas=[{"portal":"p","id":str(i),"titulo":{"es":t},"anio":a} for i,(t,a) in enumerate([
            ("ética educación universitaria",1912),("ética educación superior",2020),
            ("mineralogía cristalina",2021),("educación ética universitaria",2022),
            ("",None)])]
        motor=Conectado(fichas)
        claves,m=preparar(motor)
        for k,cs in candidatos(motor,claves,m,claves,lote=2):
            self.assertNotIn(k,cs)
            self.assertTrue({r["id"] for r in motor.relacionados(k,umbral=.15)}<=set(cs))
