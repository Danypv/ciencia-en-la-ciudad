"""Controles descriptivos de metadatos; no modifican ni excluyen registros."""
import re
from collections import Counter
from urllib.parse import urlsplit

def issn_valido(valor):
    s = str(valor).upper().replace("-", "")
    if not re.fullmatch(r"[0-9]{7}[0-9X]", s):
        return False
    return sum((10 if c == "X" else int(c)) * (8-i) for i,c in enumerate(s)) % 11 == 0

def url_valida(valor):
    try:
        u = urlsplit(valor)
        return u.scheme in ("http", "https") and bool(u.hostname)
    except (ValueError, TypeError):
        return False

def incidencias(f):
    if f.get("issn") and any(not issn_valido(v) for v in f["issn"]):
        yield "issn_checksum_invalido"
    if f.get("doi") and not re.fullmatch(r"10\.\d{4,9}/\S+", f["doi"], re.I):
        yield "doi_formato_atipico"
    if f.get("url") and not url_valida(f["url"]):
        yield "url_formato_invalido"
    if f.get("fecha") and not f.get("anio"):
        yield "fecha_sin_anio_interpretable"
    if not f.get("id"):
        yield "identificador_oai_ausente"

def evaluar(fichas):
    conteos = Counter()
    ejemplos = {}
    afectados = 0
    for f in fichas:
        problemas = list(incidencias(f))
        afectados += bool(problemas)
        for p in problemas:
            conteos[p] += 1
            muestra = ejemplos.setdefault(p, [])
            if len(muestra) < 10:
                muestra.append({"portal": f.get("portal"), "id": f.get("id")})
    return {"publicaciones_evaluadas": len(fichas), "con_alertas": afectados,
            "alertas": dict(conteos), "muestras": ejemplos,
            "alcance": "Validación sintáctica; no verifica resolución ni calidad académica."}
