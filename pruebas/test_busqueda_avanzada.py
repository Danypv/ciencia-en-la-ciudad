"""Prueba la búsqueda avanzada (sitio/booleana.js) contra un índice real de Pagefind.

Construye la demo con datos ficticios, la sirve en un puerto libre y ejecuta
pruebas/busqueda_avanzada.mjs con Node. Si Node no está instalado, la prueba se omite.
"""

import functools
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

RAIZ = Path(__file__).resolve().parent.parent


class Silencioso(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which("node"), "Node no está instalado")
class PruebaBusquedaAvanzada(unittest.TestCase):
    def test_en_node_contra_el_indice_de_la_demo(self):
        from pruebas import ver_demo

        tmp = Path(tempfile.mkdtemp(prefix="ciencia-busqueda-"))
        try:
            sitio = ver_demo.preparar(tmp)
            http = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Silencioso, directory=str(sitio)))
            threading.Thread(target=http.serve_forever, daemon=True).start()
            try:
                base = f"http://127.0.0.1:{http.server_address[1]}/"
                r = subprocess.run(["node", str(RAIZ / "pruebas" / "busqueda_avanzada.mjs"), base],
                                   capture_output=True, text=True, timeout=120)
            finally:
                http.shutdown()
                http.server_close()
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
