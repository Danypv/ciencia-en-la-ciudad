import unittest
from datetime import date
from observatorio import cobertura

class TestCobertura(unittest.TestCase):
    def test_informe_antiguo_no_confunde_fallo_con_exito(self):
        p = [{"id":"udea","institucion":"UdeA","activo":True}]
        estado = {"udea":{"ultima_cosecha":"2026-11-30","ultimo_resultado":"ok","registros":33321}}
        informe = "# Actualización semanal — 2026-12-21 00:01 (hora de Colombia)\n| udea | error | 0 | 0 | 0 | 0 | 0 |"
        f, = cobertura.filas(p, estado, {"udea":33321}, informe, date(2026,12,21))
        self.assertEqual(f["estado_ultimo_intento"],"error")
        self.assertEqual(f["registros"],33321)
        self.assertEqual(f["dias_desde_exito"],21)
        self.assertEqual(f["ultima_cosecha_exitosa"],"2026-11-30")

    def test_fallo_inesperado_conserva_fecha_y_revistas(self):
        estado = {"a":{"ultima_cosecha":"2026-11-30","revistas":{"r":{"ultima_cosecha":"2026-11-30"}}}}
        cobertura.registrar_intento(estado,{"id":"a","estado":"error inesperado","total":5}, "2026-12-21T00:01:00-05:00")
        self.assertEqual(estado["a"]["ultima_cosecha"],"2026-11-30")
        self.assertEqual(estado["a"]["revistas"]["r"]["ultima_cosecha"],"2026-11-30")
        self.assertEqual(estado["a"]["estado_ultimo_intento"],"error inesperado")

    def test_fuente_nueva_no_inventa_fecha(self):
        f, = cobertura.filas([{"id":"a","institucion":"A","activo":True}],{}, {}, "",date(2026,12,21))
        self.assertIsNone(f["ultimo_intento"])
        self.assertIsNone(f["ultima_cosecha_exitosa"])
        self.assertEqual(f["registros"],0)
        self.assertIn("—",cobertura.markdown([f]))

    def test_diagnostico_no_es_cosecha(self):
        self.assertEqual(cobertura.ultimo_informe("# Diagnóstico de portales — 2026-12-21 00:01"),(None,{}))
