import json
import unittest
from unittest.mock import Mock
from cosechador import recuperacion
from pruebas.test_doi import F, OBRA, DOI


class Recuperacion(unittest.TestCase):
    def test_catalogo_y_candidatos(self):
        ficha = F | {"revista_ruta": "psicologia"}
        self.assertTrue(recuperacion.issn_valido("2011-3080"))
        self.assertFalse(recuperacion.issn_valido("2011-3081"))
        cliente = Mock(contacto="test@example.org", suspendidos=set())
        nuevo = OBRA | {"DOI": "10.21615/nuevo", "title": ["Investigación sobre otro tema académico"]}
        cliente.descargar.return_value = json.dumps({"message": {"items": [OBRA, nuevo,
            nuevo | {"DOI": "10.21615/ajeno", "ISSN": ["1234-5678"]}]}})
        r = recuperacion.explorar([ficha], {"ces"}, cliente, "2026-09-01")
        self.assertEqual([c["doi"] for c in r["candidatos"]], ["10.21615/nuevo"])
        self.assertEqual(ficha["doi"], "")
        self.assertFalse(list(recuperacion.catalogo([ficha, ficha | {"portal": "otro"}], {"ces"})))
