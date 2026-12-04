import unittest
import tempfile
import json
import hashlib
from pathlib import Path
from observatorio.validar import validar

class ValidarTest(unittest.TestCase):
    def test_integridad(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            def escribir(n,d):
                (p/n).write_text(json.dumps(d),encoding="utf-8")
            escribir("facetas.json",{})
            v={"publicaciones":2,"facetas_sha256":hashlib.sha256((p/"facetas.json").read_bytes()).hexdigest()}
            escribir("resumen.json",{"publicaciones":2,"version_documental":v})
            o={"total":2,"version_documental":v,"instituciones_editoras":{"A":{"publicaciones":2,"por_anio":{"1912":1,"2026":1}}},"revistas":[{"publicaciones":2}],"campos":{"total":2,"clasificadas":1,"sin_area":1,"areas":{"Historia":{"total":1}}}}
            c={"total":2,"version_documental":v,"con_palabras_clave":1,"sin_palabras_clave":1,"nodos":[{"id":"a","publicaciones":1},{"id":"b","publicaciones":1}],"enlaces":[{"a":"a","b":"b","publicaciones":1}]}
            escribir("observatorio.json",o); escribir("conceptos.json",c)
            self.assertEqual(validar(p)["estado"],"validado")
            c["enlaces"][0]["publicaciones"]=2
            escribir("conceptos.json",c)
            with self.assertRaisesRegex(ValueError,"Conexión conceptual"): validar(p)
            c["enlaces"][0]["publicaciones"]=1
            c["version_documental"]={}
            escribir("conceptos.json",c)
            with self.assertRaisesRegex(ValueError,"versión diferente"): validar(p)
            c["version_documental"]=v
            escribir("conceptos.json",c)
            o["instituciones_editoras"]["A"]["por_anio"]={"1912":1}
            escribir("observatorio.json",o)
            with self.assertRaisesRegex(ValueError,"Serie institucional"): validar(p)
            o["instituciones_editoras"]["A"]["por_anio"]["2026"]=1
            escribir("observatorio.json",o)
            escribir("facetas.json",{"alterado":True})
            with self.assertRaisesRegex(ValueError,"Facetas modificadas"): validar(p)
