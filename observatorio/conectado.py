"""Similitud léxica TF-IDF; no representa citas ni similitud neuronal."""
import math
import re
import unicodedata
from collections import Counter, defaultdict
from heapq import nlargest

STOP=set("de la el los las un una unos unas en y o a por para con del al que se su sus es son como sobre entre the of and in to for with on is are a an by from as".split())

def tokens(texto):
    return [t for t in re.findall(r"[^\W\d_]+",unicodedata.normalize("NFC",texto).casefold()) if len(t)>2 and t not in STOP]

def vector(f):
    c=Counter()
    for campo,peso in (("titulo",3),("resumen",1),("palabras_clave",3)):
        for valor in (f.get(campo) or {}).values():
            for t in tokens(" ".join(valor) if isinstance(valor,list) else valor):
                c[t]+=peso
    return c

UMBRAL_PROVISIONAL = 0.20
MAX_CONEXIONES = 15

class Conectado:
    def __init__(self,fichas):
        self.fichas={f"{f.get('portal','')}/{f.get('id','')}":f for f in fichas}
        raw={k:vector(f) for k,f in self.fichas.items()}
        df=Counter(t for c in raw.values() for t in c)
        self.vectores={}
        self.postings=defaultdict(list)
        for k,c in raw.items():
            v={t:(1+math.log(n))*math.log(1+len(raw)/df[t]) for t,n in c.items()}
            norma=math.sqrt(sum(x*x for x in v.values()))
            v={t:x/norma for t,x in v.items()} if norma else {}
            self.vectores[k]=v
            for t,x in v.items(): self.postings[t].append((k,x))

    def relacionados(self,clave,desde=None,hasta=None,limite=MAX_CONEXIONES, umbral=UMBRAL_PROVISIONAL):
        if not 0 < umbral <= 1: raise ValueError('Umbral fuera de rango')
        limite=max(0,min(MAX_CONEXIONES,limite))
        if not limite: return []
        compartidos=defaultdict(int)
        scores=defaultdict(float)
        for t,x in self.vectores[clave].items():
            for k,y in self.postings[t]:
                scores[k]+=x*y
                compartidos[k]+=1
        def valido(k):
            a=self.fichas[k].get("anio")
            return (desde is None and hasta is None) or (isinstance(a,int) and (desde is None or a>=desde) and (hasta is None or a<=hasta))
        mejores=nlargest(limite,((k,s) for k,s in scores.items() if k!=clave and s>=umbral and compartidos[k]>=2 and valido(k)),key=lambda p:(p[1],p[0]))
        return [{"id":k,"similitud":round(min(1,s),6),"anio":self.fichas[k].get("anio"),
                 "terminos_compartidos":sorted(self.vectores[clave].keys() & self.vectores[k].keys(),key=lambda t:(-self.vectores[clave][t]*self.vectores[k][t],t))[:8]} for k,s in mejores]
