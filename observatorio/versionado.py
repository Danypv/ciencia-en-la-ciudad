"""Huellas reproducibles; no equivalen a un archivo histórico recuperable."""
import hashlib
import json

def huella(valor):
    return hashlib.sha256(json.dumps(valor, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False, default=str).encode("utf-8")).hexdigest()

def versionar(fichas, oa, portales, reglas):
    registros = sorted(huella(f) for f in fichas)
    contexto = {"corpus_sha256": huella(registros),
                "openalex_sha256": huella(sorted((str(k), huella(v)) for k,v in oa.items())),
                "portales_sha256": huella(portales), "reglas_sha256": huella(reglas),
                "esquema": 1}
    return {**contexto, "version_sha256": huella(contexto), "publicaciones": len(registros)}
