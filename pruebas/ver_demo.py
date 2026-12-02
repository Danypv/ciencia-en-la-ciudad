"""
Muestra la página de búsqueda funcionando con datos ficticios, sin salir a internet.

    python -m pruebas.ver_demo

Arranca el servidor OAI simulado, cosecha sus registros en una carpeta temporal, los completa
con un OpenAlex simulado, construye el índice y sirve la página en http://127.0.0.1:8000.
Ctrl+C para terminar.
Nada de esto toca la carpeta «datos» ni la carpeta «sitio» del proyecto.
"""

import functools
import os
import shutil
import tempfile
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

from cosechador import configuracion, cosechar, openalex  # noqa: E402
from cosechador.almacen import Almacen  # noqa: E402
from cosechador.construir_indice import construir  # noqa: E402
from pruebas import indexacion_simulada, openalex_simulado, servidor_simulado  # noqa: E402

PROYECTO_DEMO = {
    "proyecto": {"nombre": "demo", "version": "0.0.0",
                 "sitio": "https://laboratorio.test/demo/", "contacto": "demo@laboratorio.test"},
    "cosecha": {"pausa_segundos": 0, "intentos": 2, "espera_reintento_segundos": 0.01,
                "tiempo_espera_segundos": 5, "formato": "oai_dc"},
}


def preparar(destino: Path) -> Path:
    """Cosecha el servidor simulado y deja una copia de la página con su índice en `destino`."""
    servidor, base, _ = servidor_simulado.iniciar()
    almacen = Almacen(destino / "datos")
    for nombre, institucion in (("normal", "Universidad de Prueba"), ("copia", "Institución Universitaria de Prueba")):
        portal = {"id": nombre, "institucion": institucion, "municipio": "Medellín",
                  "oai": f"{base}/{nombre}/index.php/index/oai", "alternativas": [], "activo": True,
                  "modo": "todo", "sets": [], "excluir": [], "nota": ""}
        cosechar.cosechar_portal(portal, PROYECTO_DEMO, almacen, {})
    servidor.shutdown()
    servidor.server_close()

    servidor, base, _ = openalex_simulado.iniciar()
    agente, _ = configuracion.agente(PROYECTO_DEMO)
    openalex.enriquecer(destino / "datos", openalex.ClienteOpenAlex(openalex_simulado.CLAVE, agente, base, pausa=0))
    servidor.shutdown()
    servidor.server_close()

    sitio = destino / "sitio"
    shutil.copytree(configuracion.RAIZ / "sitio", sitio, ignore=shutil.ignore_patterns("pagefind", "datos"))
    construir(destino / "datos", sitio, {"proyecto": {**PROYECTO_DEMO["proyecto"], "nombre": "La ciencia en la ciudad",
                                                      "responsable": "Grupo de prueba"}},
              carpeta_indexacion=indexacion_simulada.escribir(destino / "indexacion"))
    return sitio


def main():
    sitio = preparar(Path(tempfile.mkdtemp(prefix="ciencia-demo-")))
    manejador = functools.partial(SimpleHTTPRequestHandler, directory=str(sitio))
    with ThreadingHTTPServer(("127.0.0.1", 8000), manejador) as http:
        print("Demo con datos ficticios en http://127.0.0.1:8000  (Ctrl+C para terminar)")
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
