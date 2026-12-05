"""Recuentos documentales de firmas, no desambiguación de personas."""
from collections import Counter, defaultdict
import unicodedata

def firmas(f):
    return {" ".join(unicodedata.normalize("NFC",a).casefold().split())
            for a in f.get("autores",[]) if isinstance(a,str) and a.strip()}

def indicadores_autoria(fichas):
    totales=Counter()
    anios=defaultdict(Counter)
    for f in fichas:
        n=len(firmas(f))
        categoria="sin_dato" if n==0 else "una_firma" if n==1 else "varias_firmas"
        totales[categoria]+=1
        anios[str(f.get("anio") or "sin dato")][categoria]+=1
    def perfil(c):
        return {k:c[k] for k in ("sin_dato","una_firma","varias_firmas")}
    return {**perfil(totales),"por_anio":{a:perfil(c) for a,c in sorted(anios.items())}}
