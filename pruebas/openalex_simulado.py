"""
Servidor OpenAlex simulado, para probar el enriquecimiento sin salir a internet.

Responde como la API real en lo que usa el proyecto:

    /works?filter=doi:https://doi.org/A|https://doi.org/B&select=…&per_page=50
    /works/doi:10.x/y
    /institutions?filter=id:I1|I2&select=…

Pide la clave «clave-de-prueba» (sin ella responde 401) y puede simular que se agotó el cupo
del día (429 después de cierto número de consultas). Como la API real con ciertos DOI mal
escritos, responde 400 a todo el lote si uno de sus DOI contiene «rompe».

Los datos corresponden a los DOI ficticios del servidor OAI simulado (10.99999/prueba.N).
Instituciones, autores y ORCID son inventados: los ORCID están en un rango que ORCID no asigna.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

from pruebas.servidor_simulado import TEMAS as TEMAS_OAI

CLAVE = "clave-de-prueba"

INSTITUCIONES = {
    "https://openalex.org/I9000000001": {"display_name": "Universidad Ficticia de Medellín", "country_code": "CO",
                                         "geo": {"city": "Medellín", "country_code": "CO"}, "type": "education"},
    "https://openalex.org/I9000000002": {"display_name": "Instituto Inventado de Envigado", "country_code": "CO",
                                         "geo": {"city": "Envigado", "country_code": "CO"}, "type": "education"},
    "https://openalex.org/I9000000003": {"display_name": "Universidad Ficticia del Pacífico", "country_code": "CO",
                                         "geo": {"city": "Cali", "country_code": "CO"}, "type": "education"},
    "https://openalex.org/I9000000004": {"display_name": "Universidade Inventada de Lisboa", "country_code": "PT",
                                         "geo": {"city": "Lisbon", "country_code": "PT"}, "type": "education"},
    "https://openalex.org/I9000000005": {"display_name": "Centro Ficticio sin ciudad", "country_code": "CO",
                                         "geo": {"city": None, "country_code": "CO"}, "type": "facility"},
}

# Tema principal de cada artículo ficticio (n → campo, dominio, subcampo, tema), con la taxonomía real de OpenAlex.
TEMAS = {
    1: ("Environmental Science", "Physical Sciences", "Health, Toxicology and Mutagenesis", "Air Quality and Health Impacts"),
    2: ("Social Sciences", "Social Sciences", "Transportation", "Urban Transport and Accessibility"),
    3: ("Environmental Science", "Physical Sciences", "Global and Planetary Change", "Flood Risk Assessment and Management"),
    4: ("Psychology", "Social Sciences", "Clinical Psychology", "Mental Health of University Students"),
    5: ("Arts and Humanities", "Social Sciences", "Visual Arts and Performing Arts", "Street Art and Urban Memory"),
    6: ("Environmental Science", "Physical Sciences", "Global and Planetary Change", "Urban Heat Island Mitigation"),
    7: ("Economics, Econometrics and Finance", "Social Sciences", "Economics and Econometrics", "Informal Sector Employment"),
    8: ("Environmental Science", "Physical Sciences", "Water Science and Technology", "Water Quality Monitoring"),
    9: ("Computer Science", "Physical Sciences", "Artificial Intelligence", "Ethics and Social Impacts of AI"),
    10: ("Agricultural and Biological Sciences", "Life Sciences", "Food Science", "Urban Agriculture and Food Security"),
    11: ("Medicine", "Health Sciences", "Public Health, Environmental and Occupational Health", "Noise Effects and Management"),
}

# Instituciones de los autores de cada artículo (una lista por autor).
AFILIACIONES = {
    1: [["I9000000001"], ["I9000000004"]],   # local + exterior
    2: [["I9000000001"], ["I9000000002"]],   # solo local
    3: [["I9000000003"], []],                # otra región + autor sin afiliación
    4: [["I9000000001"], ["I9000000001"]],   # retractado
    5: [["I9000000005"], ["I9000000002"]],   # Colombia sin ciudad + local
    6: [["I9000000004"], ["I9000000004"]],   # solo exterior
    7: [[], []],                             # sin instituciones, pero con país (MX)
    8: [["I9000000002"], ["I9000000003"]],
    9: [["I9000000001"], ["I9000000003"]],
    10: [[], []],                            # sin ningún dato de afiliación
    11: [["I9000000001"], ["I9000000004"]],
}
NOMBRES = ["Ana María Ficticia Restrepo", "Luis Fernando Inventado Gómez"]
NO_ENCONTRADOS = {12, 13}  # DOI que OpenAlex no tiene


def obra(n: int) -> dict:
    campo, dominio, subcampo, tema = TEMAS[n]
    autorias = []
    for i, ids in enumerate(AFILIACIONES[n]):
        insts = [{"id": f"https://openalex.org/{x}", "display_name": INSTITUCIONES[f"https://openalex.org/{x}"]["display_name"],
                  "ror": "", "country_code": INSTITUCIONES[f"https://openalex.org/{x}"]["country_code"]} for x in ids]
        autorias.append({
            "author": {"id": f"https://openalex.org/A90000{n:02d}{i}", "display_name": NOMBRES[i],
                       "orcid": f"https://orcid.org/0000-0000-0000-{n:02d}{i}{(n + i) % 10}" if i == 0 else None},
            "institutions": insts,
            "countries": ["MX"] if n == 7 else sorted({x["country_code"] for x in insts}),
        })
    return {
        "id": f"https://openalex.org/W90000000{n:02d}",
        "doi": f"https://doi.org/10.99999/prueba.{n}",
        "title": f"[Prueba] {TEMAS_OAI[n - 1][0]}",
        "primary_location": {"source": {"display_name": "Revista de Prueba", "issn_l": "1234-5679",
                                        "issn": ["1234-5679"]}},
        "primary_topic": {"id": f"https://openalex.org/T9{n:04d}", "display_name": tema,
                          "subfield": {"display_name": subcampo}, "field": {"display_name": campo},
                          "domain": {"display_name": dominio}},
        "authorships": autorias,
        "cited_by_count": (n * 7) % 23,
        "is_retracted": n == 4,
        "open_access": {"is_oa": True, "oa_status": "diamond"},
        "language": "es",
        "referenced_works_count": 20 + n,
    }


def _numero(doi: str) -> int | None:
    doi = doi.lower().removeprefix("https://doi.org/").removeprefix("doi:")
    if doi.startswith("10.99999/prueba."):
        try:
            return int(doi.rsplit(".", 1)[1])
        except ValueError:
            return None
    return None


def _recortar(datos: dict, select: str) -> dict:
    campos = [c for c in select.split(",") if c]
    return {k: v for k, v in datos.items() if not campos or k in campos}


class _Manejador(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _json(self, codigo: int, contenido: dict, cabeceras: dict | None = None):
        datos = json.dumps(contenido).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(datos)))
        for k, v in (cabeceras or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(datos)

    def do_GET(self):
        d = self.server.datos
        partes = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(partes.query).items()}
        d["peticiones"].append({"ruta": partes.path, "q": q, "agente": self.headers.get("User-Agent")})
        if q.get("api_key") != CLAVE:
            return self._json(401, {"error": "API key required"})
        if d["cupo"] is not None and len(d["peticiones"]) > d["cupo"]:
            return self._json(429, {"error": "Daily budget exceeded"}, {"Retry-After": "0"})

        select = q.get("select", "")
        if partes.path == "/rate-limit":
            return self._json(200, {"api_key": "…", "daily_budget_usd": 1, "daily_used_usd": 0})
        if partes.path == "/works":
            filtro = q.get("filter", "")
            if not filtro.startswith("doi:"):
                return self._json(400, {"error": "filtro no simulado"})
            valores = filtro[4:].split("|")
            if len(valores) > 50:
                return self._json(400, {"error": "Max 50 values per filter"})
            if any("rompe" in v for v in valores):
                return self._json(400, {"error": "Invalid query parameters"})
            resultados = [_recortar(obra(n), select) for v in valores
                          if (n := _numero(v)) in TEMAS and n not in NO_ENCONTRADOS]
            return self._json(200, {"meta": {"count": len(resultados)}, "results": resultados})
        if partes.path.startswith("/works/doi:"):
            n = _numero(unquote(partes.path[len("/works/"):]))
            if n in TEMAS and n not in NO_ENCONTRADOS:
                return self._json(200, _recortar(obra(n), select))
            return self._json(404, {"error": "not found"})
        if partes.path == "/institutions":
            ids = [f"https://openalex.org/{x}" for x in q.get("filter", "").removeprefix("id:").split("|")]
            resultados = [_recortar({"id": i, "ror": "", **INSTITUCIONES[i]}, select) for i in ids if i in INSTITUCIONES]
            return self._json(200, {"meta": {"count": len(resultados)}, "results": resultados})
        return self._json(404, {"error": "not found"})


def iniciar(cupo: int | None = None):
    """Arranca el servidor en un hilo. Devuelve (servidor, dirección base, datos compartidos)."""
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), _Manejador)
    servidor.datos = {"peticiones": [], "cupo": cupo}
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor, f"http://127.0.0.1:{servidor.server_address[1]}", servidor.datos
